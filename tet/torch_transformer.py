"""Großes PyTorch-Sprachmodell für TET.

Ersetzt sprach_transformer.py als primäre Sprachengine.
Architektur: Decoder-only Transformer (GPT-Stil) mit:
  - Pre-Layer-Norm
  - RoPE Positional Embeddings
  - Causal Self-Attention
  - SwiGLU FFN
  - Tied Embeddings (Input = Output Gewichte)
  - AdamW + Cosine Warmup Scheduler
  - KV-Cache Inferenz
  - Top-p Sampling

Modellgrößen (konfigurierbar):
  nano  : 2M  Parameter –  d=128, L=4,  H=4   (schnell, CPU)
  small : 10M Parameter –  d=256, L=6,  H=4   (gut, CPU)
  medium: 35M Parameter –  d=512, L=8,  H=8   (besser, CPU/GPU)
  large : 85M Parameter –  d=768, L=12, H=12  (stark, GPU empfohlen)
"""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Iterator

import torch
import torch.nn as nn
from torch import Tensor

from ki_engine_torch import (
    CausalSelfAttention,
    CosineWarmupScheduler,
    TransformerBlock,
    build_adamw_optimizer,
    count_parameters,
    format_parameter_count,
    get_device,
    sample_top_p,
)
from tokenizer import BPETokenizer

# ---------------------------------------------------------------------------
# Modellkonfigurationen
# ---------------------------------------------------------------------------

MODEL_CONFIGS = {
    "nano": {
        "d_model": 128, "n_heads": 4, "n_layers": 4,
        "ffn_dim": 512, "context_len": 256, "dropout": 0.1,
    },
    "small": {
        "d_model": 256, "n_heads": 4, "n_layers": 6,
        "ffn_dim": 1024, "context_len": 512, "dropout": 0.1,
    },
    "medium": {
        "d_model": 512, "n_heads": 8, "n_layers": 8,
        "ffn_dim": 2048, "context_len": 512, "dropout": 0.1,
    },
    "large": {
        "d_model": 768, "n_heads": 12, "n_layers": 12,
        "ffn_dim": 3072, "context_len": 1024, "dropout": 0.1,
    },
}

FORMAT = "tet-torch-transformer-v1"


# ---------------------------------------------------------------------------
# Hauptmodell
# ---------------------------------------------------------------------------

class TETLanguageModel(nn.Module):
    """Decoder-only Transformer Sprachmodell.

    Verarbeitet eine Sequenz von Token-IDs und gibt für jede Position
    eine Wahrscheinlichkeitsverteilung über das Vokabular aus.
    Das ist die Grundlage für Next-Token-Prediction / Autoregressive Generierung.
    """

    def __init__(
        self,
        vocab_size: int,
        d_model: int = 256,
        n_heads: int = 4,
        n_layers: int = 6,
        ffn_dim: int | None = None,
        context_len: int = 512,
        dropout: float = 0.1,
    ):
        super().__init__()
        self.vocab_size  = vocab_size
        self.d_model     = d_model
        self.n_heads     = n_heads
        self.n_layers    = n_layers
        self.context_len = context_len

        # Token-Embedding (keine Positional Embedding nötig – RoPE übernimmt das)
        self.embedding = nn.Embedding(vocab_size, d_model)

        # Transformer-Blöcke (N Stück)
        self.blocks = nn.ModuleList([
            TransformerBlock(d_model, n_heads, ffn_dim, dropout)
            for _ in range(n_layers)
        ])

        # Finale Layer Norm
        self.norm = nn.LayerNorm(d_model, eps=1e-5)

        # Ausgabe-Projektion: d_model -> vocab_size
        # Tied Embeddings: dieselben Gewichte wie das Eingabe-Embedding
        self.head = nn.Linear(d_model, vocab_size, bias=False)
        self.head.weight = self.embedding.weight  # Weight Tying

        # Gewichts-Initialisierung
        self._init_weights()

    def _init_weights(self):
        """GPT-2-Stil Gewichtsinitialisierung."""
        for module in self.modules():
            if isinstance(module, nn.Linear):
                nn.init.normal_(module.weight, mean=0.0, std=0.02)
                if module.bias is not None:
                    nn.init.zeros_(module.bias)
            elif isinstance(module, nn.Embedding):
                nn.init.normal_(module.weight, mean=0.0, std=0.02)

    def forward(self, token_ids: Tensor, kv_caches: list[dict] | None = None, start_pos: int = 0) -> Tensor:
        """Vorwärtspass: Token-IDs -> Logits.

        Args:
            token_ids: (batch, seq_len) – Token-IDs
            kv_caches: Liste von KV-Cache-Dicts pro Block (für Inferenz)
            start_pos: Start-Position für KV-Cache

        Returns:
            logits: (batch, seq_len, vocab_size)
        """
        x = self.embedding(token_ids)              # (B, T, d_model)

        for i, block in enumerate(self.blocks):
            cache = kv_caches[i] if kv_caches else None
            x = block(x, kv_cache=cache, start_pos=start_pos)

        x = self.norm(x)                           # Finale Layer Norm
        return self.head(x)                        # (B, T, vocab_size)

    def compute_loss(self, token_ids: Tensor) -> Tensor:
        """Cross-Entropy Loss für Next-Token-Prediction.

        Implementiert: L_CE = -Σ_t log P(x_t | x_{<t}; θ)
        """
        inputs  = token_ids[:, :-1]   # Alle außer letztem Token
        targets = token_ids[:, 1:]    # Alle außer erstem Token (= "nächste Token")

        logits = self.forward(inputs)                        # (B, T-1, V)
        B, T, V = logits.shape

        # Cross-Entropy erwartet (N, C) und (N,)
        loss = nn.functional.cross_entropy(
            logits.reshape(B * T, V),
            targets.reshape(B * T),
            ignore_index=-1,  # Padding-Token ignorieren falls vorhanden
        )
        return loss

    @torch.no_grad()
    def generate(
        self,
        prompt_ids: list[int],
        max_new_tokens: int = 200,
        temperature: float = 0.8,
        top_p: float = 0.9,
        device: torch.device | None = None,
        repetition_penalty: float = 1.15,
        repetition_window: int = 64,
    ) -> list[int]:
        """Autoregressives Sampling: erzeugt Token für Token.

        KV-Cache wird genutzt, um vorherige Berechnungen nicht zu wiederholen.
        """
        if device is None:
            device = next(self.parameters()).device

        self.eval()
        tokens = list(prompt_ids)

        # KV-Cache initialisieren (ein Dict pro Block)
        kv_caches = [{} for _ in self.blocks]

        # Ersten Prompt durch alle Blöcke schicken (füllt KV-Cache)
        ids = torch.tensor([tokens], dtype=torch.long, device=device)
        _ = self.forward(ids, kv_caches=kv_caches, start_pos=0)
        start_pos = max(len(tokens) - 1, 0)

        # Token für Token generieren
        for _ in range(max_new_tokens):
            # Nur das letzte Token als Eingabe (KV-Cache enthält den Rest)
            last_token = torch.tensor([[tokens[-1]]], dtype=torch.long, device=device)
            logits = self.forward(last_token, kv_caches=kv_caches, start_pos=start_pos)
            next_logits = logits[0, -1, :]    # (vocab_size,)

            next_id = sample_top_p(
                next_logits,
                temperature=temperature,
                top_p=top_p,
                recent_tokens=tokens[-repetition_window:],
                repetition_penalty=repetition_penalty,
            )
            tokens.append(next_id)
            start_pos += 1

            # EOS-Token stoppen (ID 3 im BPE-Tokenizer = <eos>)
            if next_id == 3:
                break

        return tokens

    @torch.no_grad()
    def stream_generate(
        self,
        prompt_ids: list[int],
        tokenizer,
        max_new_tokens: int = 200,
        temperature: float = 0.8,
        top_p: float = 0.9,
        device: torch.device | None = None,
    ):
        """Generator: erzeugt Token für Token und yieldet den decodierten String."""
        if device is None:
            device = next(self.parameters()).device

        self.eval()
        tokens = list(prompt_ids)
        kv_caches = [{} for _ in self.blocks]

        ids = torch.tensor([tokens], dtype=torch.long, device=device)
        _ = self.forward(ids, kv_caches=kv_caches, start_pos=0)
        start_pos = max(len(tokens) - 1, 0)

        for _ in range(max_new_tokens):
            last_token = torch.tensor([[tokens[-1]]], dtype=torch.long, device=device)
            logits = self.forward(last_token, kv_caches=kv_caches, start_pos=start_pos)
            next_logits = logits[0, -1, :]

            next_id = sample_top_p(next_logits, temperature=temperature, top_p=top_p)
            tokens.append(next_id)
            start_pos += 1

            if next_id == 3:  # <eos>
                break

            yield tokenizer.decode([next_id])



# ---------------------------------------------------------------------------
# Wrapper mit Tokenizer, Training, Speichern/Laden
# ---------------------------------------------------------------------------

class TETTransformer:
    """Vollständiger TET-Transformer: Modell + Tokenizer + Training + Inferenz."""

    def __init__(
        self,
        tokenizer: BPETokenizer,
        size: str = "small",
        device: torch.device | None = None,
    ):
        self.tokenizer = tokenizer
        self.device = device or get_device()
        self.size = size

        config = MODEL_CONFIGS[size]
        self.model = TETLanguageModel(
            vocab_size=len(tokenizer.vocab),
            **config,
        ).to(self.device)

        self.context_len = config["context_len"]
        self.epoch = 0

        n = count_parameters(self.model)
        print(f"TET-Transformer '{size}' initialisiert: {format_parameter_count(n)} Parameter auf {self.device}")

    # ------------------------------------------------------------------
    # Training
    # ------------------------------------------------------------------

    def train(
        self,
        text: str,
        epochs: int = 10,
        batch_size: int = 4,
        learning_rate: float = 3e-4,
        weight_decay: float = 0.1,
        warmup_ratio: float = 0.05,
        grad_clip: float = 1.0,
        target_loss: float | None = None,
        stop_event=None,
        epoch_callback=None,
    ) -> float:
        """Trainiert das Modell auf einem Textkorpus.

        Implementiert:
          - Next-Token-Prediction (Self-Supervised)
          - AdamW mit entkoppeltem Weight Decay
          - Cosine Warmup Scheduler
          - Gradient Clipping
          - Gradient Accumulation (effektiv)
        """
        # Text tokenisieren
        print("Tokenisiere Trainingstext...")
        token_ids = self.tokenizer.encode(text)
        print(f"  {len(text):,} Zeichen -> {len(token_ids):,} Tokens")

        if len(token_ids) < self.context_len + 1:
            print(f"  Warnung: Text zu kurz für Kontextlänge {self.context_len}, verwende {len(token_ids) - 1}")
            block_size = len(token_ids) - 1
        else:
            block_size = self.context_len

        # Token-Chunks erstellen
        chunks = []
        for start in range(0, len(token_ids) - block_size, block_size // 2):
            chunk = token_ids[start:start + block_size + 1]
            if len(chunk) == block_size + 1:
                chunks.append(chunk)

        if not chunks:
            print("  Fehler: Nicht genug Daten für Training.")
            return float("inf")

        print(f"  {len(chunks)} Trainings-Chunks à {block_size} Tokens")

        # Optimizer + Scheduler
        optimizer = build_adamw_optimizer(self.model, learning_rate, weight_decay)
        total_steps = epochs * math.ceil(len(chunks) / batch_size)
        warmup_steps = max(1, int(total_steps * warmup_ratio))
        scheduler = CosineWarmupScheduler(optimizer, warmup_steps, total_steps)

        self.model.train()
        best_loss = float("inf")
        last_loss = float("inf")
        use_amp = self.device.type == "cuda"
        scaler = torch.amp.GradScaler("cuda", enabled=use_amp)
        if use_amp:
            print("  Mixed Precision (AMP FP16/BF16) aktiviert.")

        for epoch in range(epochs):
            if stop_event and stop_event.is_set():
                break

            # Chunks zufällig mischen
            import random
            random.shuffle(chunks)

            epoch_loss = 0.0
            n_batches = 0
            epoch_start = time.time()

            for batch_start in range(0, len(chunks), batch_size):
                if stop_event and stop_event.is_set():
                    break

                batch_chunks = chunks[batch_start:batch_start + batch_size]

                # Alle Chunks auf gleiche Länge padden (einfachste Methode)
                max_len = max(len(c) for c in batch_chunks)
                padded = [c + [-1] * (max_len - len(c)) for c in batch_chunks]

                ids = torch.tensor(padded, dtype=torch.long, device=self.device)
                # -1 Padding wird in compute_loss ignoriert
                ids[ids == -1] = 0  # Dummy-Wert, aber Loss wird ignoriert via ignore_index

                optimizer.zero_grad()
                with torch.amp.autocast(device_type=self.device.type, enabled=use_amp):
                    loss = self.model.compute_loss(ids)

                if not loss.isfinite():
                    print(f"  Warnung: NaN/Inf Loss in Epoche {epoch + 1}, Schritt übersprungen")
                    continue

                scaler.scale(loss).backward()
                scaler.unscale_(optimizer)
                nn.utils.clip_grad_norm_(self.model.parameters(), grad_clip)
                scaler.step(optimizer)
                scaler.update()
                scheduler.step()

                epoch_loss += loss.item()
                n_batches += 1

            if n_batches == 0:
                continue

            avg_loss = epoch_loss / n_batches
            perplexity = math.exp(min(avg_loss, 20.0))
            elapsed = time.time() - epoch_start
            self.epoch += 1
            last_loss = avg_loss

            print(
                f"Epoche {epoch + 1:>3}/{epochs} | "
                f"Loss: {avg_loss:.4f} | "
                f"PPL: {perplexity:.1f} | "
                f"LR: {scheduler.get_lr():.2e} | "
                f"Zeit: {elapsed:.1f}s"
            )

            if avg_loss < best_loss:
                best_loss = avg_loss

            if epoch_callback:
                try:
                    epoch_callback(epoch + 1, epochs, avg_loss, perplexity)
                except Exception:
                    pass

            if target_loss and avg_loss <= target_loss:
                print(f"Zielverlust {target_loss} erreicht.")
                break

        return last_loss

    # ------------------------------------------------------------------
    # Inferenz
    # ------------------------------------------------------------------

    def generate(
        self,
        prompt: str,
        max_new_tokens: int = 200,
        temperature: float = 0.8,
        top_p: float = 0.9,
    ) -> str:
        """Generiert Text ausgehend von einem Prompt."""
        prompt_ids = self.tokenizer.encode(prompt)
        if not prompt_ids:
            return prompt

        # Auf Kontextlänge begrenzen
        if len(prompt_ids) > self.context_len:
            prompt_ids = prompt_ids[-self.context_len:]

        generated_ids = self.model.generate(
            prompt_ids,
            max_new_tokens=max_new_tokens,
            temperature=temperature,
            top_p=top_p,
            device=self.device,
        )
        return self.tokenizer.decode(generated_ids)

    def compile(self) -> bool:
        """Kompiliert das Modell via torch.compile (PyTorch 2.0+) für schnellere Inferenz."""
        try:
            self.model = torch.compile(self.model)
            print("  Modell erfolgreich mit torch.compile optimiert.")
            return True
        except Exception as error:
            print(f"  torch.compile übersprungen / nicht verfügbar: {error}")
            return False

    def stream_generate(
        self,
        prompt: str,
        max_new_tokens: int = 200,
        temperature: float = 0.8,
        top_p: float = 0.9,
    ):
        """Generator: liefert jedes generierte Token einzeln (Live-Streaming)."""
        prompt_ids = self.tokenizer.encode(prompt)
        if not prompt_ids:
            return
        if len(prompt_ids) > self.context_len:
            prompt_ids = prompt_ids[-self.context_len:]

        yield from self.model.stream_generate(
            prompt_ids,
            tokenizer=self.tokenizer,
            max_new_tokens=max_new_tokens,
            temperature=temperature,
            top_p=top_p,
            device=self.device,
        )


    def next_token_loss(self, text: str) -> float:
        """Berechnet den Loss ohne Training (reine Bewertung)."""
        self.model.eval()
        ids = self.tokenizer.encode(text)
        if len(ids) < 2:
            return float("inf")
        with torch.no_grad():
            t = torch.tensor([ids], dtype=torch.long, device=self.device)
            return self.model.compute_loss(t).item()

    # ------------------------------------------------------------------
    # Speichern / Laden
    # ------------------------------------------------------------------

    def save(self, path: str | Path):
        """Speichert Modell, Tokenizer und Konfiguration."""
        path = Path(path)
        if path.exists():
            raise FileExistsError(f"Modellcheckpoint existiert bereits und wird nicht überschrieben: {path}")
        path.parent.mkdir(parents=True, exist_ok=True)

        payload = {
            "format": FORMAT,
            "size": self.size,
            "epoch": self.epoch,
            "config": MODEL_CONFIGS[self.size],
            "vocab_size": len(self.tokenizer.vocab),
            "tokenizer": {
                "vocab": self.tokenizer.vocab,
                "merges": self.tokenizer.merges,
            },
            "model_state": {
                k: v.cpu().tolist()
                for k, v in self.model.state_dict().items()
            },
        }
        # JSON ist groß aber transparent (kein Pickle)
        path.write_text(json.dumps(payload), encoding="utf-8")
        n = count_parameters(self.model)
        print(f"Modell gespeichert: {path} ({format_parameter_count(n)} Parameter)")

    def save_pt(self, path: str | Path):
        """Speichert als effizientes PyTorch-Checkpoint (.pt)."""
        path = Path(path)
        if path.exists():
            raise FileExistsError(f"Modellcheckpoint existiert bereits und wird nicht überschrieben: {path}")
        path.parent.mkdir(parents=True, exist_ok=True)
        torch.save({
            "format": FORMAT,
            "size": self.size,
            "epoch": self.epoch,
            "config": MODEL_CONFIGS[self.size],
            "vocab_size": len(self.tokenizer.vocab),
            "tokenizer": {
                "vocab": self.tokenizer.vocab,
                "merges": self.tokenizer.merges,
            },
            "model_state": self.model.state_dict(),
        }, path)
        n = count_parameters(self.model)
        print(f"Modell gespeichert: {path} ({format_parameter_count(n)} Parameter, .pt Format)")

    @classmethod
    def load(cls, path: str | Path, device: torch.device | None = None) -> "TETTransformer":
        """Lädt ein gespeichertes Modell."""
        path = Path(path)
        device = device or get_device()

        if path.suffix == ".pt":
            payload = torch.load(path, map_location=device, weights_only=False)
        else:
            payload = json.loads(path.read_text(encoding="utf-8"))

        if payload.get("format") != FORMAT:
            raise ValueError(f"Unbekanntes Modellformat: {payload.get('format')}")

        tokenizer = BPETokenizer()
        tok_data = payload["tokenizer"]
        tokenizer.vocab = {str(k): int(v) for k, v in tok_data["vocab"].items()}
        tokenizer.inv_vocab = {int(v): k for k, v in tok_data["vocab"].items()}
        tokenizer.merges = [tuple(p) for p in tok_data.get("merges", [])]

        wrapper = cls(tokenizer, size=payload["size"], device=device)
        wrapper.epoch = payload.get("epoch", 0)

        state = payload["model_state"]
        if isinstance(next(iter(state.values())), list):
            # JSON-Format: Listen -> Tensoren
            state = {k: torch.tensor(v, dtype=torch.float32) for k, v in state.items()}

        wrapper.model.load_state_dict(state, strict=True)
        n = count_parameters(wrapper.model)
        print(f"Modell geladen: {path} ({format_parameter_count(n)} Parameter, Epoche {wrapper.epoch})")
        return wrapper

    @classmethod
    def from_text(
        cls,
        text: str,
        size: str = "small",
        num_merges: int = 400,
        device: torch.device | None = None,
    ) -> "TETTransformer":
        """Erstellt einen neuen Transformer inklusive BPE-Training auf dem Text."""
        tokenizer = BPETokenizer()
        print(f"Trainiere BPE-Tokenizer mit {num_merges} Merges...")
        tokenizer.train(text, num_merges=num_merges)
        print(f"Vokabular: {len(tokenizer.vocab)} Tokens")
        return cls(tokenizer, size=size, device=device)


# ---------------------------------------------------------------------------
# Standalone-Test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    sample_text = """
    Künstliche Intelligenz ist ein Teilgebiet der Informatik.
    Neuronale Netze lernen aus Daten durch Optimierung.
    Der Transformer revolutionierte die Sprachverarbeitung.
    TET ist eine lokale KI ohne Cloud-Abhängigkeit.
    """ * 50  # Genug Daten für einen kleinen Test

    print("=== TET Torch Transformer Test ===")
    model = TETTransformer.from_text(sample_text, size="nano")
    print(f"\nVerlust vor Training: {model.next_token_loss(sample_text[:200]):.4f}")

    model.train(sample_text, epochs=5, batch_size=2)

    generated = model.generate("Künstliche Intelligenz", max_new_tokens=50)
    print(f"\nGeneriert: {generated}")

    model.save_pt("engine_modelle/test_nano.pt")
    loaded = TETTransformer.load("engine_modelle/test_nano.pt")
    print(f"Geladen und bereit: {loaded.generate('Neuronale Netze', max_new_tokens=30)}")

