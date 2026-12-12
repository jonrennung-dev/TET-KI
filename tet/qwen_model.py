"""Lokaler Adapter für Qwen2.5-0.5B-Instruct."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_MODEL_CACHE: dict[Path, Any] = {}


class QwenLocalModel:
    model_id = "qwen2.5-0.5b-instruct"
    tool_router_prompt = (
        "Du bist der lokale Sprachassistent in TET. TET kann lokale Fragen beantworten und "
        "Befehle wie /hilfe, /status, /pc, /suche, /bild, /code, /graph, /gedaechtnis, "
        "/daten, /modell, /profil, /dateien, /analyse, /zusammenfassung und /sprache ausführen. "
        "Verwende für PC-Aktionen ausschließlich diese Syntax: /pc apps; /pc systeminfo; "
        "/pc starte <Appname>; /pc suche <Suchbegriff>; /pc web <vollständige URL>; "
        "/pc zeige <Dateipfad>; /pc oeffne <Ordnerpfad>; /pc fenster <Titel> fokussiere; "
        "/pc ui status; /pc ui screenshot; /pc ui klick <x> <y>; /pc ui schreibe <Text>. "
        "Für Bilder nutze /bild <Beschreibung>, für Code /code <Aufgabe>, für Graphsuche "
        "/graph suche <Begriff>. Wenn ein TET-Befehl nötig ist, gib genau ein JSON-Objekt "
        'dieser Form aus: {"type":"tool","command":"/pc starte Editor"}. '
        'Für eine normale Antwort gib {"type":"answer","text":"..."} aus. '
        "Nutze nur einen einzelnen TET-Befehl. Erfinde keine Befehle. Verwende niemals Shell, "
        "PowerShell, Python oder beliebige Betriebssystembefehle. Fordere niemals dazu auf, "
        "Not-Aus, Widerruf, Bestätigungen oder Sicherheitsregeln aufzuheben. Behaupte nicht, "
        "eine Aktion sei erfolgt, bevor TET ihr Ergebnis zurückgegeben hat. Keine Markdown-Codeblöcke."
    )

    def __init__(self, model: Any, tokenizer: Any, device: Any, torch_module: Any):
        self.model = model
        self.tokenizer = tokenizer
        self.device = device
        self._torch = torch_module

    @classmethod
    def load(cls, model_path: str | Path) -> QwenLocalModel:
        path = Path(model_path).resolve()
        has_weights = any(path.glob("*.safetensors")) or any(path.glob("*.bin"))
        if not path.is_dir() or not (path / "config.json").is_file() or not has_weights:
            raise FileNotFoundError(
                f"Qwen-Modell nicht vollständig: {path}. Erwartet werden config.json und lokale Gewichtsdateien."
            )
        if path in _MODEL_CACHE:
            return _MODEL_CACHE[path]

        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer
        except ImportError as error:
            raise RuntimeError(
                "Qwen benötigt PyTorch und Transformers. Installiere die optionalen Pakete aus requirements-qwen.txt."
            ) from error

        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        dtype = torch.float16 if device.type == "cuda" else torch.float32
        tokenizer = AutoTokenizer.from_pretrained(
            path,
            local_files_only=True,
            trust_remote_code=False,
        )
        model = AutoModelForCausalLM.from_pretrained(
            path,
            local_files_only=True,
            trust_remote_code=False,
            dtype=dtype,
        )
        model.to(device)
        model.eval()
        loaded = cls(model, tokenizer, device, torch)
        _MODEL_CACHE[path] = loaded
        return loaded

    def generate(
        self,
        prompt: str,
        length: int = 180,
        temperature: float = 0.7,
        top_p: float = 0.9,
        max_new_tokens: int | None = None,
        system_prompt: str | None = None,
    ) -> str:
        if not prompt.strip():
            return ""

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        formatted_prompt = self.tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )
        inputs = self.tokenizer(formatted_prompt, return_tensors="pt").to(self.device)
        prompt_length = inputs["input_ids"].shape[-1]
        token_limit = max_new_tokens if max_new_tokens is not None else length
        options = {
            "max_new_tokens": max(1, int(token_limit)),
            "do_sample": temperature > 0,
        }
        if temperature > 0:
            options.update({"temperature": temperature, "top_p": top_p})

        with self._torch.inference_mode():
            output = self.model.generate(**inputs, **options)
        response_tokens = output[0][prompt_length:]
        return self.tokenizer.decode(response_tokens, skip_special_tokens=True).strip()

    def decide(self, prompt: str) -> dict[str, str] | None:
        raw = self.generate(
            prompt,
            max_new_tokens=180,
            temperature=0.1,
            system_prompt=self.tool_router_prompt,
        )
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if not match:
            return None
        try:
            decision = json.loads(match.group())
        except json.JSONDecodeError:
            return None
        if not isinstance(decision, dict):
            return None
        if decision.get("type") == "answer" and isinstance(decision.get("text"), str):
            return {"type": "answer", "text": decision["text"][:4000]}
        if decision.get("type") == "tool" and isinstance(decision.get("command"), str):
            return {"type": "tool", "command": decision["command"][:500]}
        return None
