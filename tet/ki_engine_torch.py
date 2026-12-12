"""PyTorch-Lernkern: Moderne Transformer-Bausteine für TET.

Implementiert alle Konzepte aus dem theoretischen Text:
  - LayerNorm (Pre-LN Architektur)
  - GELU-Aktivierung (x * Φ(x))
  - RoPE (Rotary Positional Embeddings)
  - Scaled Dot-Product Attention mit Causal Mask
  - Multi-Head Attention
  - SwiGLU FFN (wie LLaMA)
  - AdamW mit Warmup + Cosine Decay
  - KV-Cache für schnelle Inferenz
  - Top-p (Nucleus) Sampling
"""

import math
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch import Tensor


# ---------------------------------------------------------------------------
# Rotary Positional Embeddings (RoPE)
# ---------------------------------------------------------------------------

def _build_rope_cache(seq_len: int, head_dim: int, device: torch.device, base: int = 10000) -> tuple[Tensor, Tensor]:
    """Berechnet die Kosinus- und Sinuswerte für RoPE."""
    theta = 1.0 / (base ** (torch.arange(0, head_dim, 2, device=device).float() / head_dim))
    positions = torch.arange(seq_len, device=device).float()
    freqs = torch.outer(positions, theta)          # (seq_len, head_dim/2)
    cos = torch.cat([freqs.cos(), freqs.cos()], dim=-1)   # (seq_len, head_dim)
    sin = torch.cat([freqs.sin(), freqs.sin()], dim=-1)
    return cos, sin


def _rotate_half(x: Tensor) -> Tensor:
    """Rotiert die zweite Hälfte der Vektoren (für RoPE)."""
    half = x.shape[-1] // 2
    x1, x2 = x[..., :half], x[..., half:]
    return torch.cat([-x2, x1], dim=-1)


def apply_rope(q: Tensor, k: Tensor, cos: Tensor, sin: Tensor) -> tuple[Tensor, Tensor]:
    """Wendet RoPE auf Query- und Key-Tensoren an.
    
    q, k: (batch, heads, seq_len, head_dim)
    cos, sin: (seq_len, head_dim)
    """
    cos = cos.unsqueeze(0).unsqueeze(0)   # (1, 1, seq_len, head_dim)
    sin = sin.unsqueeze(0).unsqueeze(0)
    q_rot = q * cos + _rotate_half(q) * sin
    k_rot = k * cos + _rotate_half(k) * sin
    return q_rot, k_rot


# ---------------------------------------------------------------------------
# Multi-Head Causal Self-Attention mit RoPE und optionalem KV-Cache
# ---------------------------------------------------------------------------

class CausalSelfAttention(nn.Module):
    """Scaled Dot-Product Attention mit Causal Mask und RoPE.
    
    Implementiert: Attention(Q,K,V) = softmax(QK^T / sqrt(d_k) + M) * V
    """

    def __init__(self, d_model: int, n_heads: int, dropout: float = 0.0):
        super().__init__()
        assert d_model % n_heads == 0, "d_model muss durch n_heads teilbar sein"
        self.n_heads = n_heads
        self.head_dim = d_model // n_heads
        self.scale = math.sqrt(self.head_dim)

        # Q, K, V in einer Matrix (effizienter)
        self.qkv = nn.Linear(d_model, 3 * d_model, bias=False)
        self.out_proj = nn.Linear(d_model, d_model, bias=False)
        self.dropout = nn.Dropout(dropout)

        # RoPE-Cache (wird lazy befüllt)
        self._rope_cos: Tensor | None = None
        self._rope_sin: Tensor | None = None
        self._rope_len: int = 0

    def _get_rope(self, seq_len: int, device: torch.device) -> tuple[Tensor, Tensor]:
        if seq_len > self._rope_len:
            self._rope_cos, self._rope_sin = _build_rope_cache(seq_len, self.head_dim, device)
            self._rope_len = seq_len
        return self._rope_cos[:seq_len], self._rope_sin[:seq_len]

    def forward(
        self,
        x: Tensor,
        kv_cache: dict | None = None,
        start_pos: int = 0,
    ) -> Tensor:
        """
        x: (batch, seq_len, d_model)
        kv_cache: optionales dict mit 'k' und 'v' für KV-Caching bei Inferenz
        start_pos: Position für KV-Cache (wie viele Tokens schon generiert)
        """
        B, T, C = x.shape
        qkv = self.qkv(x)                                          # (B, T, 3*C)
        q, k, v = qkv.split(C, dim=-1)                            # je (B, T, C)

        # Reshape für Multi-Head: (B, heads, T, head_dim)
        q = q.view(B, T, self.n_heads, self.head_dim).transpose(1, 2)
        k = k.view(B, T, self.n_heads, self.head_dim).transpose(1, 2)
        v = v.view(B, T, self.n_heads, self.head_dim).transpose(1, 2)

        # RoPE anwenden
        cos, sin = self._get_rope(start_pos + T, x.device)
        cos_pos = cos[start_pos:start_pos + T]
        sin_pos = sin[start_pos:start_pos + T]
        q, k = apply_rope(q, k, cos_pos, sin_pos)

        # KV-Cache: Neuen K,V anhängen
        if kv_cache is not None:
            if "k" in kv_cache:
                k = torch.cat([kv_cache["k"], k], dim=2)
                v = torch.cat([kv_cache["v"], v], dim=2)
            kv_cache["k"] = k
            kv_cache["v"] = v

        # Scaled Dot-Product Attention (PyTorch 2.0+, FLASH-Attention-kompatibel)
        # Bei KV-Cache mit einem Prompt-Chunk > 1 muss man eine manuelle Causal Mask
        # anwenden, damit spätere Tokens im aktuellen Chunk nicht frühere Tokens sehen.
        attn_mask = None
        use_causal = kv_cache is None
        if kv_cache is not None and T > 1:
            total_len = k.size(-2)
            causal = torch.tril(
                torch.ones(T, total_len, device=x.device, dtype=torch.bool),
                diagonal=total_len - T,
            )
            attn_mask = causal.unsqueeze(0).unsqueeze(0)
            use_causal = False

        out = F.scaled_dot_product_attention(
            q, k, v,
            attn_mask=attn_mask,
            dropout_p=self.dropout.p if self.training else 0.0,
            is_causal=use_causal,
        )
        # (B, heads, T, head_dim) → (B, T, C)
        out = out.transpose(1, 2).contiguous().view(B, T, C)
        return self.out_proj(out)


# ---------------------------------------------------------------------------
# SwiGLU Feed-Forward Network (wie LLaMA / Gemma)
# ---------------------------------------------------------------------------

class SwiGLU(nn.Module):
    """SwiGLU FFN: output = (W1*x * SiLU(W2*x)) * W3
    
    Effizienter und leistungsfähiger als standard ReLU-FFN.
    hidden_dim wird typischerweise auf 8/3 * d_model gesetzt und dann
    auf nächstes Vielfaches von 64 gerundet.
    """

    def __init__(self, d_model: int, hidden_dim: int | None = None, dropout: float = 0.0):
        super().__init__()
        if hidden_dim is None:
            # LLaMA-Formel: 2/3 * 4 * d_model, auf 64 gerundet
            hidden_dim = int(2 / 3 * 4 * d_model)
            hidden_dim = ((hidden_dim + 63) // 64) * 64
        self.gate = nn.Linear(d_model, hidden_dim, bias=False)
        self.up   = nn.Linear(d_model, hidden_dim, bias=False)
        self.down = nn.Linear(hidden_dim, d_model, bias=False)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x: Tensor) -> Tensor:
        # SiLU(gate) * up → SwiGLU-Aktivierung
        return self.down(self.dropout(F.silu(self.gate(x)) * self.up(x)))


# ---------------------------------------------------------------------------
# Transformer Block (Pre-LN)
# ---------------------------------------------------------------------------

class TransformerBlock(nn.Module):
    """Moderner Transformer-Block mit Pre-Layer-Norm.
    
    Pre-LN (Layer Norm VOR Attention) ist stabiler beim Training als Post-LN.
    Residual-Verbindungen: x = x + Attention(LN(x))
                           x = x + FFN(LN(x))
    """

    def __init__(self, d_model: int, n_heads: int, ffn_dim: int | None = None, dropout: float = 0.0):
        super().__init__()
        self.norm1 = nn.LayerNorm(d_model, eps=1e-5)
        self.attn  = CausalSelfAttention(d_model, n_heads, dropout)
        self.norm2 = nn.LayerNorm(d_model, eps=1e-5)
        self.ffn   = SwiGLU(d_model, ffn_dim, dropout)

    def forward(self, x: Tensor, kv_cache: dict | None = None, start_pos: int = 0) -> Tensor:
        # Pre-LN + Residual
        x = x + self.attn(self.norm1(x), kv_cache=kv_cache, start_pos=start_pos)
        x = x + self.ffn(self.norm2(x))
        return x


# ---------------------------------------------------------------------------
# AdamW mit Warmup + Cosine Decay Lernraten-Scheduler
# ---------------------------------------------------------------------------

def build_adamw_optimizer(
    model: nn.Module,
    learning_rate: float = 3e-4,
    weight_decay: float = 0.1,
    betas: tuple[float, float] = (0.9, 0.95),
    eps: float = 1e-8,
) -> torch.optim.AdamW:
    """Erstellt AdamW mit getrennten Parametergruppen (Weight Decay nur für Gewichte, nicht Biases/LayerNorm).
    
    Diese Trennung ist entscheidend für AdamW wie im theoretischen Text beschrieben:
    θ_t = θ_{t-1} - η_t * (m̂_t / (√v̂_t + ε) + λ * θ_{t-1})
    """
    decay_params = []
    no_decay_params = []
    for name, param in model.named_parameters():
        if not param.requires_grad:
            continue
        # Biases und LayerNorm-Parameter bekommen kein Weight Decay
        if param.ndim <= 1 or name.endswith(".bias"):
            no_decay_params.append(param)
        else:
            decay_params.append(param)

    param_groups = [
        {"params": decay_params,    "weight_decay": weight_decay},
        {"params": no_decay_params, "weight_decay": 0.0},
    ]
    return torch.optim.AdamW(param_groups, lr=learning_rate, betas=betas, eps=eps)


class CosineWarmupScheduler:
    """Warmup + Cosine Decay Lernraten-Scheduler.
    
    - Warmup: lineare Erhöhung von 0 → lr über warmup_steps
    - Danach: Cosine Decay von lr → min_lr über die restlichen Schritte
    """

    def __init__(
        self,
        optimizer: torch.optim.Optimizer,
        warmup_steps: int,
        total_steps: int,
        min_lr_ratio: float = 0.1,
    ):
        self.optimizer = optimizer
        self.warmup_steps = warmup_steps
        self.total_steps = total_steps
        self.min_lr_ratio = min_lr_ratio
        self.base_lrs = [g["lr"] for g in optimizer.param_groups]
        self.step_count = 0

    def step(self):
        self.step_count += 1
        t = self.step_count
        for base_lr, group in zip(self.base_lrs, self.optimizer.param_groups):
            if t <= self.warmup_steps:
                lr = base_lr * t / max(1, self.warmup_steps)
            else:
                progress = (t - self.warmup_steps) / max(1, self.total_steps - self.warmup_steps)
                cosine_factor = 0.5 * (1.0 + math.cos(math.pi * progress))
                lr = base_lr * (self.min_lr_ratio + (1 - self.min_lr_ratio) * cosine_factor)
            group["lr"] = lr

    def get_lr(self) -> float:
        return self.optimizer.param_groups[0]["lr"]


# ---------------------------------------------------------------------------
# Top-p (Nucleus) Sampling
# ---------------------------------------------------------------------------

def sample_top_p(
    logits: Tensor,
    temperature: float = 1.0,
    top_p: float = 0.9,
    recent_tokens: list[int] | None = None,
    repetition_penalty: float = 1.15,
) -> int:
    """Sampelt das nächste Token mit Temperatur + Top-p Nucleus Sampling.
    
    Implementiert wie im theoretischen Text beschrieben:
    - Temperatur T: z_i ← z_i / T  (T→0: deterministisch, hohes T: diverser)
    - Top-p: Wählt nur aus der kleinsten Menge, deren kum. P ≥ p
    
    Args:
        logits: (vocab_size,) – rohe Modellausgaben
        temperature: Kreativitäts-Parameter (0.1–2.0)
        top_p: Nucleus-Grenze (0.8–0.99)
    Returns:
        Token-ID als int
    """
    if recent_tokens and repetition_penalty and repetition_penalty != 1.0:
        logits = logits.clone()
        for token_id in set(recent_tokens):
            if 0 <= token_id < logits.shape[-1]:
                value = logits[token_id]
                # Bei positiven Logits teilen, bei negativen multiplizieren,
                # damit der Effekt in beide Richtungen dämpfend wirkt.
                logits[token_id] = value / repetition_penalty if value > 0 else value * repetition_penalty

    if temperature <= 0.01:
        return int(logits.argmax().item())

    # Temperatur-Skalierung der Logits
    scaled = logits / temperature

    # Softmax → Wahrscheinlichkeiten
    probs = F.softmax(scaled, dim=-1)

    # Top-p: Tokens nach Wahrscheinlichkeit sortieren
    sorted_probs, sorted_indices = torch.sort(probs, descending=True)
    cumulative = torch.cumsum(sorted_probs, dim=-1)

    # Tokens entfernen, die über die Nucleus-Grenze hinausgehen
    # Shift um 1 nach rechts, damit das Token, das p überschreitet, noch dabei ist
    mask = cumulative - sorted_probs > top_p
    sorted_probs[mask] = 0.0
    sorted_probs /= sorted_probs.sum()  # Re-normalisieren

    # Sampeln
    chosen_idx = torch.multinomial(sorted_probs, num_samples=1).item()
    return int(sorted_indices[chosen_idx].item())


# ---------------------------------------------------------------------------
# Hilfsfunktionen
# ---------------------------------------------------------------------------

def count_parameters(model: nn.Module) -> int:
    """Zählt die trainierbaren Parameter des Modells."""
    return sum(p.numel() for p in model.parameters() if p.requires_grad)


def format_parameter_count(n: int) -> str:
    """Formatiert Parameterzahl lesbar (z.B. '12.5M')."""
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.1f}B"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def get_device() -> torch.device:
    """Gibt das beste verfügbare Gerät zurück (CUDA > MPS > CPU)."""
    if torch.cuda.is_available():
        return torch.device("cuda")
    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")
