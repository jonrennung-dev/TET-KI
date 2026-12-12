"""Reiner Python Byte-Pair-Encoding (BPE) Subword-Tokenizer.

Lernt häufige Silben, Wörter und Code-Muster kompakt (wie bei modernen LLMs),
sodass ein Satz nicht mehr 100 Zeichen-Schritte braucht, sondern in 20-30
bedeutungstragenden Tokens verarbeitet wird. Komplett ohne Drittbibliotheken.
"""

import json
import os
import tempfile
from collections import Counter
from pathlib import Path
from runtime_paths import user_data_path

BPE_VOCAB_FILE = Path("bpe_vocab.json")


class BPETokenizer:
    def __init__(self):
        self.vocab = {}          # token_str -> token_id
        self.inv_vocab = {}      # token_id -> token_str
        self.merges = []         # list of (token_str_a, token_str_b)
        self.special_tokens = ["<pad>", "<unk>", "<bos>", "<eos>"]

    def _init_base_vocab(self, initial_chars: set[str]):
        """Initialisiert die Grundzeichen und Spezial-Tokens."""
        self.vocab.clear()
        self.inv_vocab.clear()
        for idx, token in enumerate(self.special_tokens):
            self.vocab[token] = idx
            self.inv_vocab[idx] = token

        sorted_chars = sorted(initial_chars)
        for char in sorted_chars:
            if char not in self.vocab:
                idx = len(self.vocab)
                self.vocab[char] = idx
                self.inv_vocab[idx] = char

    def train(self, text: str, num_merges: int = 150):
        """Trainiert das BPE-Vokabular durch schrittweises Zusammenführen der häufigsten Zeichenpaare."""
        if len(text) < 2:
            return

        chars = set(text)
        self._init_base_vocab(chars)
        self.merges = []

        # Zerlege Wörter in Zeichen-Listen mit End-Symbol
        words = text.split()
        word_freqs = Counter(words)

        # word -> tuple of symbols
        split_words = {
            w: tuple(list(w[:-1]) + [w[-1] + "</w>"])
            for w in word_freqs
            if len(w) > 0
        }

        # Basiszeichen inklusive </w> ins Vokabular
        for sw in split_words.values():
            for symbol in sw:
                if symbol not in self.vocab:
                    idx = len(self.vocab)
                    self.vocab[symbol] = idx
                    self.inv_vocab[idx] = symbol

        for step in range(num_merges):
            pair_counts = Counter()
            for w, symbols in split_words.items():
                freq = word_freqs[w]
                for i in range(len(symbols) - 1):
                    pair_counts[(symbols[i], symbols[i + 1])] += freq

            if not pair_counts:
                break

            best_pair, best_count = pair_counts.most_common(1)[0]
            if best_count < 2:
                break

            self.merges.append(best_pair)
            merged_token = best_pair[0] + best_pair[1]
            if merged_token not in self.vocab:
                idx = len(self.vocab)
                self.vocab[merged_token] = idx
                self.inv_vocab[idx] = merged_token

            # Ersetze das Paar in allen geteilten Wörtern
            new_split_words = {}
            for w, symbols in split_words.items():
                new_symbols = []
                i = 0
                while i < len(symbols):
                    if i < len(symbols) - 1 and (symbols[i], symbols[i + 1]) == best_pair:
                        new_symbols.append(merged_token)
                        i += 2
                    else:
                        new_symbols.append(symbols[i])
                        i += 1
                new_split_words[w] = tuple(new_symbols)
            split_words = new_split_words

    def _tokenize_word(self, word: str) -> list[str]:
        """Wendet gelernte BPE-Merges auf ein einzelnes Wort an."""
        if not word:
            return []
        symbols = list(word[:-1]) + [word[-1] + "</w>"]

        for pair in self.merges:
            if len(symbols) < 2:
                break
            new_symbols = []
            i = 0
            while i < len(symbols):
                if i < len(symbols) - 1 and (symbols[i], symbols[i + 1]) == pair:
                    new_symbols.append(pair[0] + pair[1])
                    i += 2
                else:
                    new_symbols.append(symbols[i])
                    i += 1
            symbols = new_symbols
        return symbols

    def encode(self, text: str) -> list[int]:
        """Wandelt Text in eine Liste von BPE-Token-IDs um."""
        tokens = []
        # Whitespace is part of the input stream.  Keeping it as ordinary
        # character tokens makes encode/decode lossless for known text and
        # avoids the old ``split()`` behaviour that silently dropped spaces.
        import re
        for piece in re.findall(r"\s+|\S+", text):
            if piece.isspace():
                for character in piece:
                    tokens.append(self.vocab.get(character, self.vocab["<unk>"]))
                continue
            for token in self._tokenize_word(piece):
                tokens.append(self.vocab.get(token, self.vocab["<unk>"]))
        return tokens

    def decode(self, token_ids: list[int]) -> str:
        """Wandelt eine Liste von Token-IDs wieder in lesbaren Text um."""
        pieces = []
        for tid in token_ids:
            raw = self.inv_vocab.get(tid, "")
            if raw == "<unk>":
                pieces.append("<unk>")
                continue
            if raw in self.special_tokens:
                continue
            if raw.endswith("</w>"):
                pieces.append(raw[:-4])
            else:
                pieces.append(raw)
        return "".join(pieces)

    def save(self, path=BPE_VOCAB_FILE):
        """Speichert Vokabular und Merges als JSON."""
        target = Path(path)
        data = {
            "vocab": self.vocab,
            "merges": self.merges,
        }
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=target.parent,
                prefix=f".{target.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                json.dump(data, temporary_file, ensure_ascii=False, indent=2)
                temporary_path = Path(temporary_file.name)
            os.replace(temporary_path, target)
            temporary_path = None
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    @classmethod
    def load(cls, path=BPE_VOCAB_FILE):
        """Lädt einen trainierten Tokenizer."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        tokenizer = cls()
        tokenizer.vocab = data["vocab"]
        tokenizer.inv_vocab = {int(v) if isinstance(v, int) or v.isdigit() else v: k for k, v in data["vocab"].items()}
        # Ensure integer keys in inv_vocab
        tokenizer.inv_vocab = {int(v): k for k, v in data["vocab"].items()}
        tokenizer.merges = [tuple(pair) for pair in data["merges"]]
        return tokenizer


def _collect_tokenizer_corpus() -> str:
    """Sammelt alle relevanten Texte für das Sprachmodell: Wissensbasis, Dialoge und Code."""
    sources = []
    for path in [
        user_data_path("wissen.txt"),
        user_data_path("gelernt.txt"),
        user_data_path("gespraeche.txt"),
        Path("README.md"),
    ]:
        if path.is_file():
            try:
                sources.append(path.read_text(encoding="utf-8"))
            except Exception:
                pass

    for base_dir in [user_data_path("code_daten"), user_data_path("unterhaltungen")]:
        if not base_dir.is_dir():
            continue
        for path in sorted(base_dir.rglob("*")):
            if not path.is_file():
                continue
            if path.suffix.lower() not in {".txt", ".md", ".json", ".py", ".js", ".ts", ".java", ".cs", ".cpp", ".h", ".rs", ".go", ".php", ".sql", ".css", ".html", ".rb", ".kt", ".swift", ".ps1", ".yml", ".yaml"}:
                continue
            try:
                sources.append(path.read_text(encoding="utf-8"))
            except Exception:
                pass

    text = "\n\n".join(source for source in sources if source and source.strip())
    if not text.strip():
        return "Hallo Welt. Dies ist ein Test für den BPE Tokenizer."
    return text


def train_or_load_tokenizer() -> BPETokenizer:
    """Lädt den vorhandenen Tokenizer oder trainiert ihn auf dem gesamten Lokal-Korpus neu."""
    if BPE_VOCAB_FILE.is_file():
        try:
            tokenizer = BPETokenizer.load(BPE_VOCAB_FILE)
            if len(tokenizer.vocab) >= 128 and tokenizer.merges:
                return tokenizer
        except Exception:
            pass

    tokenizer = BPETokenizer()
    text = _collect_tokenizer_corpus()
    tokenizer.train(text, num_merges=max(200, min(800, len(set(text)) * 2)))
    tokenizer.save(BPE_VOCAB_FILE)
    return tokenizer


if __name__ == "__main__":
    tok = train_or_load_tokenizer()
    sample = "Python ist eine beliebte Programmiersprache für neuronale Netze."
    encoded = tok.encode(sample)
    decoded = tok.decode(encoded)
    print(f"Original: {sample} ({len(sample)} Zeichen)")
    print(f"Encoded:  {encoded} ({len(encoded)} Tokens - Faktor {len(sample)/len(encoded):.1f}x kompakter)")
    print(f"Decoded:  {decoded}")
    assert decoded.replace(" ", "") == sample.replace(" ", ""), "Roundtrip fehlgeschlagen!"
    print("BPE Tokenizer Test erfolgreich!")
