"""Kompakter reiner-Python-Sprachtransformer ohne PyTorch oder andere KI-Backends.

Nutzt die selbstgebaute Autograd-Engine aus ki_engine.py (Tensor, Linear,
TransformerBlock, Adam): next_token_loss() bewertet nur (reiner Vorwärtspass),
train() aktualisiert die Gewichte tatsächlich per Backpropagation + Adam.
"""

import json
import math
import random
import time
from pathlib import Path

from ki_engine import Adam, Linear, Tensor, TransformerBlock, row_softmax, stack_rows
from tokenizer import BPETokenizer


class PureLanguageTransformer:
    FORMAT = "pure-language-transformer-v3"

    def __init__(self, tokenizer, width=128, depth=2, block_size=96, hidden_width=None, seed=7):
        self.tokenizer = tokenizer
        self.width = width
        self.depth = depth
        self.block_size = block_size
        self.hidden_width = hidden_width or (width * 2)
        self.seed = seed
        self.epoch = 0
        self.learning_rate = 0.003
        vocab_size = len(self.tokenizer.vocab)
        self.embedding = Tensor.random((vocab_size, width), scale=0.08, seed=seed, requires_grad=True)
        self.blocks = [
            TransformerBlock(width, hidden_width=self.hidden_width, seed=seed + 10 * (layer + 1), causal=True)
            for layer in range(depth)
        ]
        self.head = Linear(width, vocab_size, seed=seed + 999)
        self.optimizer = Adam(self.parameters(), learning_rate=self.learning_rate)

    def _reduce_learning_rate(self, reason):
        new_rate = max(self.learning_rate * 0.5, 1e-4)
        if new_rate < self.learning_rate:
            self.learning_rate = new_rate
            self.optimizer.learning_rate = new_rate
            print(f"{reason} Lernrate reduziert auf {self.learning_rate:.6f}.")
        elif self.learning_rate > 1e-4:
            self.learning_rate = new_rate
            self.optimizer.learning_rate = new_rate
            print(f"{reason} Lernrate reduziert auf {self.learning_rate:.6f}.")
        else:
            print(f"{reason} Lernrate bleibt bei {self.learning_rate:.6f}.")

    def parameters(self):
        parameters = [self.embedding]
        for block in self.blocks:
            parameters.extend(block.parameters())
        parameters.extend(self.head.parameters())
        return parameters

    @classmethod
    def from_text(cls, text, width=128, depth=2, block_size=96, hidden_width=None, seed=7):
        if len(text) < 2:
            raise ValueError("Der Trainingskorpus braucht mindestens zwei Zeichen.")
        tokenizer = BPETokenizer()
        tokenizer.train(text, num_merges=min(400, max(32, len(set(text)) * 2)))
        return cls(tokenizer, width, depth, block_size, hidden_width=hidden_width, seed=seed)

    def _forward(self, tokens):
        """Token-IDs -> Logits-Tensor der Form (Länge, Vokabulargröße)."""
        sequence = stack_rows([self.embedding.row(token) for token in tokens])
        for block in self.blocks:
            sequence = block(sequence)
        return self.head(sequence)

    def _loss_tensor(self, tokens):
        logits = self._forward(tokens[:-1])
        targets = tokens[1:]
        probabilities = row_softmax(logits)
        target_probabilities = probabilities.gather(targets)
        return (target_probabilities.log() * -1.0).mean()

    def next_token_loss(self, text):
        """Reiner Vorwärtspass zur Bewertung - verändert keine Gewichte."""
        tokens = self.tokenizer.encode(text)
        if len(tokens) < 2:
            raise ValueError("Der Text braucht mindestens zwei Zeichen.")
        return self._loss_tensor(tokens).data[0]

    def _clip_gradients(self, max_norm=1.0):
        gradient_norm = math.sqrt(
            sum(value * value for parameter in self.parameters() for value in parameter.grad)
        )
        if gradient_norm <= max_norm or gradient_norm == 0.0:
            return gradient_norm
        scale = max_norm / gradient_norm
        for parameter in self.parameters():
            parameter.grad = [value * scale for value in parameter.grad]
        return gradient_norm

    def train(self, text, epochs=20, block_size=None, target_loss=None, validation_fraction=0.1, max_gradient_norm=1.0, batch_size=4, stop_event=None, epoch_callback=None):
        """Echtes Training: Vorwärtspass, Backpropagation, Adam-Schritt - pro Block."""
        block_size = block_size or self.block_size
        tokens = self.tokenizer.encode(text)
        if len(tokens) < block_size + 1:
            block_size = len(tokens) - 1
        if block_size < 1:
            raise ValueError("Der Trainingstext braucht mindestens zwei Zeichen.")
        rng = random.Random(self.seed)
        all_starts = list(range(0, len(tokens) - block_size, block_size)) or [0]
        rng.shuffle(all_starts)
        validation_count = 0
        if len(all_starts) > 1 and validation_fraction > 0:
            validation_count = max(1, round(len(all_starts) * validation_fraction))
            validation_count = min(validation_count, len(all_starts) - 1)
        validation_starts = all_starts[:validation_count]
        starts = all_starts[validation_count:] or all_starts
        average = float("inf")
        best_validation_loss = float("inf")
        best_parameters = None
        plateau_epochs = 0
        for epoch in range(epochs):
            if stop_event is not None and stop_event.is_set():
                break
            rng.shuffle(starts)
            total_loss = 0.0
            for batch_start in range(0, len(starts), max(1, batch_size)):
                if stop_event is not None and stop_event.is_set():
                    break
                batch_starts = starts[batch_start:batch_start + max(1, batch_size)]
                self.optimizer.zero_grad()
                batch_loss = 0.0
                for start in batch_starts:
                    block = tokens[start:start + block_size + 1]
                    loss = self._loss_tensor(block)
                    loss_value = loss.data[0]
                    if not math.isfinite(loss_value):
                        self._reduce_learning_rate("Der Verlust ist NaN oder unendlich.")
                        break
                    loss.backward()
                    batch_loss += loss_value
                for parameter in self.parameters():
                    parameter.grad = [value / len(batch_starts) for value in parameter.grad]
                self._clip_gradients(max_gradient_norm)
                self.optimizer.step()
                total_loss += batch_loss
                time.sleep(0)  # GIL kurz an andere Threads (z. B. die GUI) abgeben
            self.epoch += 1
            average = total_loss / len(starts)
            if not math.isfinite(average):
                self._reduce_learning_rate("Der Durchschnittsverlust ist NaN oder unendlich.")
                continue
            validation_blocks = validation_starts or starts[:1]
            validation_losses = [
                self._loss_tensor(tokens[start:start + block_size + 1]).data[0]
                for start in validation_blocks
            ]
            validation_loss = sum(validation_losses) / len(validation_losses)
            validation_perplexity = math.exp(min(validation_loss, 20.0))
            validation_accuracy = sum(
                self._token_accuracy(tokens[start:start + block_size + 1])
                for start in validation_blocks
            ) / len(validation_blocks)
            if epoch == 0 or (epoch + 1) % 5 == 0 or epoch == epochs - 1:
                print(
                    f"Epoche {epoch + 1:>3}/{epochs} | Verlust: {average:.4f} | "
                    f"Validierung: {validation_loss:.4f} | PPL: {validation_perplexity:.2f} | "
                    f"Treffer: {validation_accuracy:.1%} | Lernrate: {self.learning_rate:.6f}"
                )
            if validation_loss < best_validation_loss - 1e-4:
                best_validation_loss = validation_loss
                best_parameters = [parameter.data[:] for parameter in self.parameters()]
                plateau_epochs = 0
            else:
                plateau_epochs += 1
                if plateau_epochs >= 4:
                    self._reduce_learning_rate("Der Validierungsverlust stagniert seit 4 Epochen.")
                    plateau_epochs = 0
            if target_loss is not None and average <= target_loss:
                print(f"Zielverlust erreicht: {average:.4f} <= {target_loss}.")
                break
            if epoch_callback is not None:
                try:
                    epoch_callback(epoch + 1, epochs, average, validation_loss, validation_accuracy)
                except Exception:
                    pass
        if best_parameters is not None:
            for parameter, best_data in zip(self.parameters(), best_parameters):
                parameter.data = best_data
        return average

    def _token_accuracy(self, tokens):
        if len(tokens) < 2:
            return 0.0
        logits = self._forward(tokens[:-1])
        columns = logits.shape[1]
        correct = sum(
            max(range(columns), key=lambda index: logits.data[row * columns + index]) == target
            for row, target in enumerate(tokens[1:])
        )
        return correct / max(len(tokens) - 1, 1)

    @staticmethod
    def _softmax(logits):
        peak = max(logits)
        values = [math.exp(value - peak) for value in logits]
        total = sum(values)
        return [value / total for value in values]

    def generate(self, prompt, length=100, temperature=0.8, seed=None, repetition_penalty=1.12):
        tokens = self.tokenizer.encode(prompt)
        generator = random.Random(seed)
        for _ in range(length):
            window = tokens[-self.block_size:]
            logits = self._forward(window).row(len(window) - 1).data
            recent_tokens = set(tokens[-min(len(tokens), 16):])
            adjusted_logits = []
            for index, value in enumerate(logits):
                if index in recent_tokens:
                    value = value / repetition_penalty if value >= 0 else value * repetition_penalty
                adjusted_logits.append(value)
            probabilities = self._softmax([value / max(temperature, 0.05) for value in adjusted_logits])
            tokens.append(generator.choices(range(len(probabilities)), weights=probabilities, k=1)[0])
        return self.tokenizer.decode(tokens)

    def save(self, path, epoch=None):
        target_path = Path(path)
        if target_path.exists():
            raise FileExistsError(f"Transformer-Checkpoint existiert bereits und wird nicht überschrieben: {target_path}")
        if epoch is not None:
            self.epoch = epoch
        payload = {
            "format": self.FORMAT,
            "epoch": self.epoch,
            "width": self.width,
            "depth": self.depth,
            "block_size": self.block_size,
            "hidden_width": self.hidden_width,
            "seed": self.seed,
            "tokenizer": {
                "vocab": self.tokenizer.vocab,
                "merges": self.tokenizer.merges,
            },
            "parameters": [{"shape": parameter.shape, "data": parameter.data} for parameter in self.parameters()],
            "optimizer": self.optimizer.state_dict(),
        }
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(json.dumps(payload), encoding="utf-8")

    @classmethod
    def load(cls, path):
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        if payload.get("format") != cls.FORMAT:
            raise ValueError(
                "Checkpoint verwendet das alte Zeichen-Tokenizer-Format; "
                "bitte mit python ki.py sprach-train ein neues Modell starten."
            )
        tokenizer_data = payload.get("tokenizer")
        if not tokenizer_data:
            raise ValueError("Checkpoint enthält kein Subword-Tokenizer-Vokabular.")
        tokenizer = BPETokenizer()
        tokenizer.vocab = {str(key): int(value) for key, value in tokenizer_data["vocab"].items()}
        tokenizer.inv_vocab = {value: key for key, value in tokenizer.vocab.items()}
        tokenizer.merges = [tuple(pair) for pair in tokenizer_data.get("merges", [])]
        model = cls(
            tokenizer,
            width=payload["width"],
            depth=payload.get("depth", 1),
            block_size=payload.get("block_size", 64),
            hidden_width=payload.get("hidden_width", payload["width"] * 2),
            seed=payload.get("seed", 7),
        )
        saved_parameters = payload["parameters"]
        parameters = model.parameters()
        if len(saved_parameters) != len(parameters):
            raise ValueError("Checkpoint passt nicht zur Modellstruktur.")
        for saved, parameter in zip(saved_parameters, parameters):
            if tuple(saved["shape"]) != parameter.shape:
                raise ValueError("Checkpoint-Tensor hat eine falsche Form.")
            parameter.data = saved["data"]
        if "optimizer" in payload:
            try:
                model.optimizer.load_state_dict(payload["optimizer"])
            except (KeyError, ValueError):
                print("Hinweis: Optimizer-Status passt nicht zum Checkpoint, starte mit frischem Optimizer.")
        model.learning_rate = getattr(model.optimizer, "learning_rate", model.learning_rate)
        model.epoch = payload.get("epoch", 0)
        return model


if __name__ == "__main__":
    text = "hallo welt hallo welt hallo welt hallo welt"
    model = PureLanguageTransformer.from_text(text, width=128, block_size=8)
    print("Verlust vor dem Training:  ", model.next_token_loss("hallo welt"))
    model.train(text, epochs=30, block_size=8)
    print("Verlust nach dem Training: ", model.next_token_loss("hallo welt"))