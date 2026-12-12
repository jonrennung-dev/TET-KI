from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import ki
from qwen_model import QwenLocalModel


class _InputIds:
    shape = (1, 2)


class _EncodedInputs(dict):
    def to(self, device):
        return self


def test_qwen_load_is_local_and_generates_instruct_response(tmp_path):
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    (tmp_path / "model.safetensors").write_bytes(b"weights")

    tokenizer = Mock()
    tokenizer.apply_chat_template.return_value = "formatted prompt"
    tokenizer.return_value = _EncodedInputs(input_ids=_InputIds())
    tokenizer.decode.return_value = "  Lokale Antwort  "
    model = Mock()
    model.generate.return_value = [[10, 11, 12, 13]]
    model_factory = Mock()
    model_factory.from_pretrained.return_value = model
    tokenizer_factory = Mock()
    tokenizer_factory.from_pretrained.return_value = tokenizer
    transformers = SimpleNamespace(
        AutoModelForCausalLM=model_factory,
        AutoTokenizer=tokenizer_factory,
    )
    torch = SimpleNamespace(
        float16="float16",
        float32="float32",
        cuda=SimpleNamespace(is_available=lambda: False),
        device=lambda name: SimpleNamespace(type=name),
        inference_mode=nullcontext,
    )

    with patch.dict("sys.modules", {"torch": torch, "transformers": transformers}):
        loaded = QwenLocalModel.load(tmp_path)
        response = loaded.generate("Was ist TET?", max_new_tokens=12)
        cached = QwenLocalModel.load(tmp_path)

    assert response == "Lokale Antwort"
    assert cached is loaded
    tokenizer_factory.from_pretrained.assert_called_once_with(
        tmp_path, local_files_only=True, trust_remote_code=False
    )
    model_factory.from_pretrained.assert_called_once_with(
        tmp_path,
        local_files_only=True,
        trust_remote_code=False,
        dtype="float32",
    )
    assert model.generate.call_args.kwargs["max_new_tokens"] == 12
    assert model.generate.call_args.kwargs["do_sample"] is True
    assert tokenizer.decode.call_args.args[0] == [12, 13]


def test_qwen_loader_rejects_missing_local_weights(tmp_path):
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")

    try:
        QwenLocalModel.load(tmp_path)
    except FileNotFoundError as error:
        assert "Gewichtsdateien" in str(error)
    else:
        raise AssertionError("Der Loader muss unvollständige lokale Modelle ablehnen.")


def test_generate_text_returns_qwen_response_without_prompt_slicing(monkeypatch):
    model = SimpleNamespace(
        model_id="qwen2.5-0.5b-instruct",
        generate=Mock(return_value="Eine direkte Qwen-Antwort."),
    )
    monkeypatch.setattr(ki, "load_primary_model", lambda fallback_to_legacy=True: model)

    response = ki.generate_text("Erkläre einen lokalen Modellwechsel.")

    assert response == "Eine direkte Qwen-Antwort."


def test_qwen_decide_parses_only_supported_json_shapes():
    model = QwenLocalModel(model=None, tokenizer=None, device=None, torch_module=None)
    with patch.object(
        model,
        "generate",
        return_value='{"type":"tool","command":"/pc apps"}',
    ) as generate:
        decision = model.decide("Welche Apps kann ich starten?")

    assert decision == {"type": "tool", "command": "/pc apps"}
    assert generate.call_args.kwargs["temperature"] == 0.1
    assert "niemals Shell" in generate.call_args.kwargs["system_prompt"]

    with patch.object(model, "generate", return_value='{"type":"tool","command":"python"}'):
        assert model.decide("Tu etwas") == {"type": "tool", "command": "python"}
    with patch.object(model, "generate", return_value="kein JSON"):
        assert model.decide("Tu etwas") is None
