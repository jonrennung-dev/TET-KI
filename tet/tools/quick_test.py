#!/usr/bin/env python3
"""Quick test: train a small model on minimal data."""
import torch
from pathlib import Path

# Create minimal training data
corpus = "Hallo Welt. Dies ist ein Test für das TET Training. KI lernt gerne."

# Create a small model - use get_device() for proper torch.device object
from torch_transformer import TETTransformer
from ki_engine_torch import get_device

device = get_device()
print(f"Using device: {device}")

print("Erstelle nano Modell...")
model = TETTransformer.from_text(corpus, size="nano", num_merges=100, device=device)

print("Starte Training für 1 Epoche...")
model.train(
    corpus,
    epochs=1,
    batch_size=4,
    learning_rate=0.001,
)

print("Speichere Modell...")
model.save_pt(Path("test_model.pt"))

print("Generierungstest...")
result = model.generate("Hallo", max_new_tokens=20, temperature=0.7)
print(f"  'Hallo' -> {result[:100]}")

print("OK - Schnelltest erfolgreich!")