"""TET Web API: REST-Endpunkte für das webbasierte Chat-Interface."""

from __future__ import annotations

import json
import logging
import math
import shlex
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from flask import Blueprint, jsonify, request, send_file
from flask_cors import CORS

from core.tet_core import (
    CommandResult,
    UI_SETTING_KEYS,
    _mask_memory_text,
    handle_command,
    load_settings,
    save_ui_settings,
)
from core.task_manager import GLOBAL_TASK_MANAGER, TaskStatus
from ki import (
    CONVERSATIONS_DIR,
    load_conversation as ki_load_conversation,
    save_conversation as ki_save_conversation,
)
from core.graph_storage import (
    GRAPH_STATE_FILE,
    list_backups,
    load_graph_state,
    restore_from_backup,
    save_graph_state,
)
from core.graph_model import (
    Card,
    Cluster,
    GraphSettings,
    GraphState,
    Link,
    MAX_CLUSTERS,
    new_id,
    now_ts,
)
from runtime_paths import user_data_path

logger = logging.getLogger("tet.web.api")

api_bp = Blueprint("api", __name__)
CORS(api_bp, resources={r"/api/*": {"origins": "*"}})

_conversations: dict[str, list[dict[str, Any]]] = {}
_graph_cache: dict[str, Any] | None = None


def _read_svg_if_image(is_image: bool, image_path: str | None) -> str | None:
    if not is_image or not image_path:
        return None
    try:
        from bilder import IMAGE_DIR

        target = Path(image_path).resolve()
        target.relative_to(IMAGE_DIR.resolve())
        if target.suffix.casefold() == ".svg" and target.is_file() and target.stat().st_size <= 1_048_576:
            return target.read_text(encoding="utf-8")
    except Exception:
        pass
    return None


def _result_to_dict(result: CommandResult) -> dict[str, Any]:
    svg = _read_svg_if_image(result.is_image, result.image_path)
    return {
        "text": result.text,
        "sender": result.sender,
        "tag": result.tag,
        "is_image": result.is_image,
        "image_path": result.image_path,
        "svg": svg,
        "report": result.report,
        "thoughts": result.thoughts,
        "metadata": result.metadata,
    }


def _new_chat_id() -> str:
    return datetime.now().strftime("Chat_%Y%m%d_%H%M%S_%f")


@api_bp.route("/status", methods=["GET"])
def status() -> Any:
    try:
        from start_tet import __version__

        res = handle_command("/status", context={"source": "web"})
        meta = dict(res.metadata or {})
        meta.update({
            "ok": True,
            "status": "ok",
            "service": "TET Web",
            "version": __version__,
        })
        return jsonify(meta)
    except Exception as error:
        logger.exception("Fehler im Status-Endpunkt")
        return jsonify({"ok": True, "status": "ok", "service": "TET Web", "version": "1.0.0", "warning": str(error)})


@api_bp.route("/settings", methods=["GET"])
def get_settings() -> Any:
    try:
        settings = load_settings()
        voices = []
        try:
            from sprach_ausgabe import ermittle_verfuegbare_stimmen

            voices = ermittle_verfuegbare_stimmen()
        except Exception:
            voices = []
        sec_res = handle_command("/pc sicherheit status", context={"source": "web"})
        emergency_blocked = "Not-Aus=an" in sec_res.text or "Widerruf=an" in sec_res.text
        return jsonify({
            "ok": True,
            "settings": settings,
            "tts_voices": voices,
            "security": {
                "text": sec_res.text,
                "blocked": emergency_blocked,
            },
        })
    except Exception as error:
        logger.exception("Fehler beim Laden der Einstellungen")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/settings", methods=["POST"])
def post_settings() -> Any:
    try:
        data = request.get_json(silent=True) or {}
        updates = data.get("updates", {})
        if not isinstance(updates, dict):
            return jsonify({"ok": False, "error": "Ungültiges Format."}), 400
        filtered = {k: v for k, v in updates.items() if k in UI_SETTING_KEYS}
        save_ui_settings(filtered)
        return jsonify({"ok": True, "settings": load_settings()})
    except ValueError as error:
        return jsonify({"ok": False, "error": str(error)}), 400
    except Exception as error:
        logger.exception("Fehler beim Speichern der Einstellungen")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/security/status", methods=["GET"])
def security_status() -> Any:
    try:
        res = handle_command("/pc sicherheit status", context={"source": "web"})
        blocked = "Not-Aus=an" in res.text or "Widerruf=an" in res.text
        return jsonify({"ok": True, "text": res.text, "blocked": blocked})
    except Exception as error:
        logger.exception("Fehler beim Sicherheitsstatus")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/security/toggle", methods=["POST"])
def security_toggle() -> Any:
    try:
        cur = handle_command("/pc sicherheit status", context={"source": "web"})
        blocked = "Not-Aus=an" in cur.text or "Widerruf=an" in cur.text
        cmd = "/pc sicherheit freigeben" if blocked else "/pc sicherheit aktivieren"
        handle_command(cmd, context={"source": "web"})
        refreshed = handle_command("/pc sicherheit status", context={"source": "web"})
        new_blocked = "Not-Aus=an" in refreshed.text or "Widerruf=an" in refreshed.text
        return jsonify({"ok": True, "text": refreshed.text, "blocked": new_blocked})
    except Exception as error:
        logger.exception("Fehler beim Umschalten des Not-Aus")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/chat", methods=["POST"])
def chat() -> Any:
    try:
        data = request.get_json(silent=True) or {}
        message = data.get("message", "").strip()
        conversation_id = data.get("conversation_id")
        settings = data.get("settings", {})
        project = data.get("project")
        confirm = data.get("confirm", None)

        if not message:
            return jsonify({"ok": False, "error": "Nachricht darf nicht leer sein."}), 400

        if not conversation_id:
            conversation_id = _new_chat_id()

        if conversation_id in _conversations:
            stored_messages = _conversations[conversation_id]
        else:
            stored_messages = ki_load_conversation(conversation_id) or []
            _conversations[conversation_id] = stored_messages

        user_msg = {"rolle": "du", "text": message, "zeit": time.time()}
        conversation_with_user = list(stored_messages) + [user_msg]

        context: dict[str, Any] = {
            "messages": conversation_with_user,
            "settings": settings,
            "source": "web",
            "project": project,
        }

        pending_confirm: dict[str, str] | None = None

        def confirm_callback(action: str, command: str) -> bool:
            nonlocal pending_confirm
            if confirm is not None:
                return bool(confirm)
            pending_confirm = {"action": action, "command": command}
            return False

        result: CommandResult = handle_command(
            prompt=message,
            context=context,
            on_thought=lambda step: logger.debug("Gedanke: %s", step),
            confirm_callback=confirm_callback,
        )

        if pending_confirm is not None:
            return jsonify({
                "ok": True,
                "conversation_id": conversation_id,
                "needs_confirm": True,
                "pending_action": pending_confirm["action"],
                "pending_command": pending_confirm["command"],
                "pending_prompt": message,
                "messages": stored_messages,
            })

        stored_messages.append(user_msg)
        svg = _read_svg_if_image(result.is_image, result.image_path)

        ai_msg: dict[str, Any] = {
            "rolle": result.sender.casefold(),
            "text": result.text,
            "zeit": time.time(),
            "tag": result.tag,
            "report": result.report,
            "thoughts": result.thoughts,
            "sender": result.sender,
            "is_image": result.is_image,
            "image_path": result.image_path,
            "svg": svg,
        }
        stored_messages.append(ai_msg)
        _conversations[conversation_id] = stored_messages

        try:
            ki_save_conversation(conversation_id, stored_messages)
        except Exception:
            logger.debug("Konversation konnte nicht persistiert werden (optional)")

        res_dict = _result_to_dict(result)
        return jsonify({
            "ok": True,
            "conversation_id": conversation_id,
            "result": res_dict,
            "messages": stored_messages,
            "needs_confirm": False,
            "task_id": result.metadata.get("task_id") if result.metadata else None,
        })

    except Exception as error:
        logger.exception("Fehler im Chat-Endpunkt")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/chat/confirm", methods=["POST"])
def chat_confirm() -> Any:
    try:
        data = request.get_json(silent=True) or {}
        conversation_id = data.get("conversation_id")
        approved = bool(data.get("approved", False))
        pending_prompt = (data.get("pending_prompt") or "").strip()
        settings = data.get("settings", {})
        project = data.get("project")

        if not conversation_id:
            return jsonify({"ok": False, "error": "Keine Konversations-ID."}), 400

        if conversation_id in _conversations:
            stored_messages = _conversations[conversation_id]
        else:
            stored_messages = ki_load_conversation(conversation_id) or list(data.get("messages", []))
            _conversations[conversation_id] = stored_messages

        if pending_prompt:
            stored_messages.append({"rolle": "du", "text": pending_prompt, "zeit": time.time()})

        if approved and pending_prompt:
            context: dict[str, Any] = {
                "messages": stored_messages,
                "settings": settings,
                "source": "web",
                "project": project,
            }
            result: CommandResult = handle_command(
                prompt=pending_prompt,
                context=context,
                on_thought=None,
                confirm_callback=lambda action, command: True,
            )
            svg = _read_svg_if_image(result.is_image, result.image_path)
            ai_msg = {
                "rolle": result.sender.casefold(),
                "text": result.text,
                "zeit": time.time(),
                "tag": result.tag,
                "report": result.report,
                "thoughts": result.thoughts,
                "sender": result.sender,
                "is_image": result.is_image,
                "image_path": result.image_path,
                "svg": svg,
            }
            stored_messages.append(ai_msg)
            res_dict = _result_to_dict(result)
        else:
            result = CommandResult(text="Aktion wurde nicht bestätigt.", sender="System", tag="system")
            stored_messages.append({
                "rolle": "system",
                "text": result.text,
                "zeit": time.time(),
                "tag": "system",
                "sender": "System",
            })
            res_dict = _result_to_dict(result)

        _conversations[conversation_id] = stored_messages
        try:
            ki_save_conversation(conversation_id, stored_messages)
        except Exception:
            pass

        return jsonify({
            "ok": True,
            "conversation_id": conversation_id,
            "result": res_dict,
            "messages": stored_messages,
        })

    except Exception as error:
        logger.exception("Fehler beim Bestätigen der PC-Aktion")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/tasks/<task_id>", methods=["GET"])
def get_task_status(task_id: str) -> Any:
    try:
        info = GLOBAL_TASK_MANAGER.get_info(task_id)
        if info is None:
            return jsonify({"ok": False, "error": "Task nicht gefunden."}), 404
        task_result = info.progress.get("task_result")
        svg = None
        image_path = None
        if isinstance(task_result, str) and task_result.startswith("erstellt: "):
            image_path = task_result.split("erstellt: ", 1)[1].strip()
            svg = _read_svg_if_image(True, image_path)
        return jsonify({
            "ok": True,
            "id": info.id,
            "name": info.name,
            "status": info.status.value,
            "progress": info.progress,
            "error": info.error,
            "image_path": image_path,
            "svg": svg,
        })
    except Exception as error:
        logger.exception("Fehler beim Abrufen des Task-Status")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/conversations", methods=["GET"])
def get_conversations() -> Any:
    try:
        result = handle_command("/unterhaltungen", context={"source": "ui"})
        names = result.metadata.get("conversation_names", [])
        metadata = result.metadata.get("conversation_metadata", {})

        conv_dir = CONVERSATIONS_DIR
        enriched = []
        for name in names:
            meta = metadata.get(name, {})
            c_file = conv_dir / f"{name}.json"
            mtime = 0.0
            size = 0
            preview = ""
            if c_file.is_file():
                try:
                    stat = c_file.stat()
                    mtime = stat.st_mtime
                    size = stat.st_size
                    raw = json.loads(c_file.read_text(encoding="utf-8"))
                    msgs = raw if isinstance(raw, list) else raw.get("messages", [])
                    for m in msgs:
                        if m.get("rolle") in ("du", "nutzer"):
                            preview = m.get("text", "")[:45]
                            break
                except Exception:
                    pass
            enriched.append({
                "id": name,
                "name": name,
                "title": name,
                "preview": preview,
                "pinned": bool(meta.get("pinned", False)),
                "group": meta.get("projekt") or meta.get("ordner") or "",
                "projekt": meta.get("projekt") or "",
                "ordner": meta.get("ordner") or "",
                "mtime": mtime,
                "size": size,
            })

        enriched.sort(key=lambda c: (1 if c["pinned"] else 0, c["mtime"]), reverse=True)
        return jsonify({"ok": True, "conversations": enriched})
    except Exception as error:
        logger.exception("Fehler beim Auflisten der Konversationen")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/conversations/search", methods=["GET"])
def search_conversations() -> Any:
    try:
        query = (request.args.get("q") or "").strip()
        if not query:
            return get_conversations()
        result = handle_command(f"/chat suche {query}", context={"source": "web"})
        matches = result.metadata.get("search_results", [])
        return jsonify({"ok": True, "matches": matches, "text": result.text})
    except Exception as error:
        logger.exception("Fehler bei der Chat-Suche")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/conversations/undo", methods=["POST"])
def undo_conversation_change() -> Any:
    try:
        result = handle_command("/chat undo", context={"source": "web"})
        return jsonify({"ok": True, "message": result.text})
    except Exception as error:
        logger.exception("Fehler beim Chat-Undo")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/conversations/<conversation_id>/rename", methods=["POST"])
def rename_conversation(conversation_id: str) -> Any:
    try:
        data = request.get_json(silent=True) or {}
        new_name = (data.get("new_name") or "").strip()
        if not new_name:
            return jsonify({"ok": False, "error": "Neuer Name darf nicht leer sein."}), 400
        result = handle_command(
            f"/chat umbenennen {shlex.quote(conversation_id)} {shlex.quote(new_name)}",
            context={"source": "web"},
            confirm_callback=lambda a, c: True,
        )
        if not result.text.startswith("Unterhaltung umbenannt:"):
            return jsonify({"ok": False, "error": result.text}), 400
        resolved_new = result.text.split("->", 1)[1].strip()
        if conversation_id in _conversations:
            _conversations[resolved_new] = _conversations.pop(conversation_id)
        return jsonify({"ok": True, "message": result.text, "new_id": resolved_new})
    except Exception as error:
        logger.exception("Fehler beim Umbenennen der Konversation")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/conversations/<conversation_id>/pin", methods=["POST"])
def toggle_pin_conversation(conversation_id: str) -> Any:
    try:
        result = handle_command(
            f"/chat pin {shlex.quote(conversation_id)}",
            context={"source": "web"},
        )
        return jsonify({"ok": True, "message": result.text})
    except Exception as error:
        logger.exception("Fehler beim Pinnen der Konversation")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/conversations/<conversation_id>/group", methods=["POST"])
def assign_group_conversation(conversation_id: str) -> Any:
    try:
        data = request.get_json(silent=True) or {}
        group_type = data.get("type", "projekt")
        if group_type not in {"projekt", "ordner"}:
            group_type = "projekt"
        group_name = (data.get("name") or "").strip()
        if not group_name:
            return jsonify({"ok": False, "error": "Gruppenname darf nicht leer sein."}), 400
        result = handle_command(
            f"/chat {group_type} {shlex.quote(conversation_id)} {shlex.quote(group_name)}",
            context={"source": "web"},
        )
        return jsonify({"ok": True, "message": result.text})
    except Exception as error:
        logger.exception("Fehler beim Zuweisen der Gruppe")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/conversations/<conversation_id>", methods=["GET"])
def get_conversation(conversation_id: str) -> Any:
    try:
        result = handle_command(f"/laden {conversation_id}", context={"source": "web"})
        loaded = result.metadata.get("loaded_messages")
        if loaded is not None:
            _conversations[conversation_id] = list(loaded)
            msgs = _conversations[conversation_id]
            meta = result.metadata.get("chat_metadata", {})
        else:
            msgs = _conversations.get(conversation_id) or ki_load_conversation(conversation_id) or []
            _conversations[conversation_id] = msgs
            meta = {}
        return jsonify({
            "ok": True,
            "conversation_id": conversation_id,
            "messages": msgs,
            "metadata": meta,
        })
    except Exception as error:
        logger.exception("Fehler beim Laden der Konversation")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/conversations/<conversation_id>", methods=["DELETE"])
def delete_conversation(conversation_id: str) -> Any:
    try:
        _conversations.pop(conversation_id, None)
        res = handle_command(
            f"/chat löschen {conversation_id}",
            context={"source": "web"},
            confirm_callback=lambda a, c: True,
        )
        if not res.text.startswith("Unterhaltung gelöscht:"):
            conv_file = CONVERSATIONS_DIR / f"{conversation_id}.json"
            if conv_file.is_file():
                conv_file.unlink()
        return jsonify({"ok": True, "message": res.text})
    except Exception as error:
        logger.exception("Fehler beim Löschen der Konversation")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/conversations/<conversation_id>/export", methods=["GET"])
def export_conversation_web(conversation_id: str) -> Any:
    try:
        pfad = Path(CONVERSATIONS_DIR) / f"{conversation_id}.json"
        if not pfad.is_file():
            msgs = _conversations.get(conversation_id) or ki_load_conversation(conversation_id) or []
            if not msgs:
                return jsonify({"ok": False, "error": "Konversation nicht gefunden."}), 404
            CONVERSATIONS_DIR.mkdir(parents=True, exist_ok=True)
            ki_save_conversation(conversation_id, msgs)
        return send_file(str(pfad), as_attachment=True, download_name=f"tet_chat_{conversation_id}.json")
    except Exception as error:
        logger.exception("Fehler beim Exportieren der Konversation")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/conversations/import", methods=["POST"])
def import_conversation_web() -> Any:
    try:
        if "file" not in request.files:
            return jsonify({"ok": False, "error": "Keine Datei hochgeladen."}), 400
        file = request.files["file"]
        if not file.filename:
            return jsonify({"ok": False, "error": "Keine Datei ausgewählt."}), 400

        data = json.loads(file.read().decode("utf-8"))
        if not isinstance(data, list):
            return jsonify({"ok": False, "error": "Ungültiges Format: Erwartet eine Liste von Nachrichten."}), 400

        custom_name = (request.form.get("name") or "").strip()
        conversation_id = custom_name or Path(file.filename).stem or _new_chat_id()
        ki_save_conversation(conversation_id, data)
        _conversations[conversation_id] = data

        return jsonify({
            "ok": True,
            "conversation_id": conversation_id,
            "message_count": len(data),
            "messages": data,
        })
    except Exception as error:
        logger.exception("Fehler beim Importieren der Konversation")
        return jsonify({"ok": False, "error": str(error)}), 500


# ===== Dateien & Offenbarung =====

@api_bp.route("/offenbarung/summary", methods=["GET"])
def offenbarung_summary() -> Any:
    try:
        from ki import MODEL_STORAGE

        rnn_path = MODEL_STORAGE / "ki_modell.json"
        legacy_rnn = user_data_path("modell.json")
        if rnn_path.is_file() or legacy_rnn.is_file():
            rnn_state = "Basis-RNN bereit (512 Neuronen)"
        else:
            rnn_state = "Basis-RNN: Nicht trainiert"

        tf_path = MODEL_STORAGE / "sprach_transformer.json"
        tf_state = "Sprachtransformer: Nicht trainiert"
        if tf_path.is_file():
            try:
                tf_meta = json.loads(tf_path.read_text(encoding="utf-8"))
                w = tf_meta.get("width", 128)
                ep = tf_meta.get("epoch", 0)
                tf_state = f"Trainiert (Breite {w}, Epoche {ep})"
            except Exception:
                tf_state = "Modell vorhanden, Metadaten unvollständig"

        roots_def = [
            ("wissen.txt", user_data_path("wissen.txt")),
            ("gelernt.txt", user_data_path("gelernt.txt")),
            ("gespraeche.txt", user_data_path("gespraeche.txt")),
            ("gedaechtnis.json", user_data_path("gedaechtnis.json")),
            ("einstellungen.json", user_data_path("einstellungen.json")),
            ("unterhaltungen", user_data_path("unterhaltungen")),
            ("code_daten", user_data_path("code_daten")),
            ("bilder", user_data_path("bilder")),
            ("engine_modelle", user_data_path("engine_modelle")),
            ("daten/gesammelt", user_data_path("daten", "gesammelt")),
        ]

        def _count(p: Path):
            if not p.exists():
                return 0, 0
            if p.is_file():
                return 1, p.stat().st_size
            count, size = 0, 0
            for item in p.rglob("*"):
                if item.is_file():
                    count += 1
                    try:
                        size += item.stat().st_size
                    except OSError:
                        pass
            return count, size

        items = []
        total_files = 0
        total_bytes = 0
        seen = set()
        for label, candidate in roots_def:
            p = candidate if candidate.exists() else Path(label)
            if p.exists() and str(p.resolve()) not in seen:
                seen.add(str(p.resolve()))
                fc, bc = _count(p)
                total_files += fc
                total_bytes += bc
                items.append({
                    "name": label,
                    "path": str(p),
                    "file_count": fc,
                    "byte_count": bc,
                    "is_dir": p.is_dir(),
                })

        return jsonify({
            "ok": True,
            "rnn_state": rnn_state,
            "transformer_state": tf_state,
            "items": items,
            "total_files": total_files,
            "total_bytes": total_bytes,
        })
    except Exception as error:
        logger.exception("Fehler bei Offenbarung-Zusammenfassung")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/offenbarung/files", methods=["GET"])
def offenbarung_files() -> Any:
    try:
        res = handle_command("/dateien liste", context={"source": "ui"})
        files = res.metadata.get("files", [])
        return jsonify({"ok": True, "files": files, "text": res.text})
    except Exception as error:
        logger.exception("Fehler beim Laden der freigegebenen Dateien")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/files", methods=["GET"])
def list_files() -> Any:
    try:
        root = request.args.get("root") or request.args.get("path") or ""
        base = Path(root) if root else user_data_path()
        if not base.exists():
            base = Path.cwd() / root if root else Path.cwd()
        if not base.exists():
            return jsonify({"ok": False, "error": "Pfad nicht gefunden."}), 404
        items = []
        for entry in sorted(base.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
            if entry.name.startswith((".", "__pycache__")):
                continue
            items.append({
                "name": entry.name,
                "path": str(entry),
                "is_dir": entry.is_dir(),
                "size": entry.stat().st_size if entry.is_file() else None,
            })
        return jsonify({"ok": True, "items": items, "current": str(base)})
    except Exception as error:
        logger.exception("Fehler beim Auflisten der Dateien")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/files/read", methods=["POST"])
def read_file() -> Any:
    try:
        data = request.get_json(silent=True) or {}
        path_str = data.get("path", "")
        offset = int(data.get("offset", 0) or 0)
        if not path_str:
            return jsonify({"ok": False, "error": "Kein Pfad angegeben."}), 400
        p = Path(path_str)
        if not p.is_absolute():
            rel_res = handle_command(f"/dateien lesen {path_str}" + (f" {offset}" if offset else ""), context={"source": "ui"})
            if "content" in (rel_res.metadata or {}):
                return jsonify({
                    "ok": True,
                    "path": rel_res.metadata["path"],
                    "content": rel_res.metadata["content"],
                    "offset": rel_res.metadata.get("offset", 0),
                    "next_offset": rel_res.metadata.get("next_offset"),
                    "total_chars": rel_res.metadata.get("total_chars", len(rel_res.metadata["content"])),
                })
            p = Path.cwd() / path_str
        if not p.is_file():
            return jsonify({"ok": False, "error": "Datei nicht gefunden."}), 404
        if p.stat().st_size > 2 * 1024 * 1024:
            return jsonify({"ok": False, "error": "Datei ist zu groß (Limit: 2 MiB)."}), 400
        content = _mask_memory_text(p.read_text(encoding="utf-8", errors="replace"))
        return jsonify({
            "ok": True,
            "path": str(p),
            "content": content,
            "offset": 0,
            "next_offset": None,
            "total_chars": len(content),
        })
    except Exception as error:
        logger.exception("Fehler beim Lesen der Datei")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/files/save", methods=["POST"])
def save_file() -> Any:
    try:
        data = request.get_json(silent=True) or {}
        path_str = (data.get("path") or "").strip()
        content = data.get("content", "")
        if not path_str:
            return jsonify({"ok": False, "error": "Kein Dateipfad angegeben."}), 400
        target = Path(path_str)
        if not target.is_absolute():
            candidate_cwd = (Path.cwd() / target).resolve()
            candidate_data = (user_data_path() / target).resolve()
            target = candidate_cwd if candidate_cwd.exists() else candidate_data
        user_root = user_data_path().resolve()
        proj_root = Path.cwd().resolve()
        resolved = target.resolve()
        if not (resolved.is_relative_to(user_root) or resolved.is_relative_to(proj_root)):
            return jsonify({"ok": False, "error": "Zugriff verweigert."}), 403
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return jsonify({"ok": True, "path": str(target), "size": len(content.encode("utf-8"))})
    except Exception as error:
        logger.exception("Fehler beim Speichern der Datei")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/files/import", methods=["POST"])
def import_files() -> Any:
    try:
        if "file" in request.files:
            uploaded = request.files["file"]
            if not uploaded.filename:
                return jsonify({"ok": False, "error": "Keine Datei ausgewählt."}), 400
            dest_dir = user_data_path("code_daten")
            dest_dir.mkdir(parents=True, exist_ok=True)
            safe_name = Path(uploaded.filename).name
            dest = dest_dir / safe_name
            uploaded.save(str(dest))
            return jsonify({"ok": True, "name": safe_name, "pfad": str(dest)})

        data = request.get_json(silent=True) or {}
        folder_path = data.get("folder_path", "")
        file_path = data.get("file_path", "")

        if folder_path:
            root = Path(folder_path)
            if not root.is_dir():
                return jsonify({"ok": False, "error": "Ordner nicht gefunden."}), 400
            files = []
            for p in root.rglob("*"):
                if p.is_file() and p.suffix.lower() in {".txt", ".md", ".json", ".py", ".js", ".ts", ".html", ".css"}:
                    try:
                        content = p.read_text(encoding="utf-8")
                    except Exception:
                        content = ""
                    files.append({
                        "pfad": str(p),
                        "name": p.name,
                        "inhalt": content[:5000],
                        "groesse": p.stat().st_size,
                    })
            return jsonify({"ok": True, "quelle": "ordner", "pfad": str(root), "dateien": files, "anzahl": len(files)})

        if file_path:
            p = Path(file_path)
            if not p.is_file():
                return jsonify({"ok": False, "error": "Datei nicht gefunden."}), 400
            try:
                content = p.read_text(encoding="utf-8")
            except Exception:
                content = ""
            return jsonify({
                "ok": True,
                "quelle": "datei",
                "pfad": str(p),
                "name": p.name,
                "inhalt": content[:5000],
                "groesse": p.stat().st_size,
            })

        return jsonify({"ok": False, "error": "Kein Ordner- oder Dateipfad angegeben."}), 400
    except Exception as error:
        logger.exception("Fehler beim Datei-Import")
        return jsonify({"ok": False, "error": str(error)}), 500


# ===== Bild-Endpunkte =====

@api_bp.route("/image/generate", methods=["POST"])
def image_generate() -> Any:
    try:
        data = request.get_json(silent=True) or {}
        description = data.get("description", "").strip()
        conversation_id = data.get("conversation_id")
        messages = data.get("messages", [])
        settings = data.get("settings", {})
        if not description:
            return jsonify({"ok": False, "error": "Keine Bildbeschreibung angegeben."}), 400
        context: dict[str, Any] = {
            "messages": messages,
            "settings": settings,
            "source": "web",
        }
        result: CommandResult = handle_command(
            prompt=f"/bild {description}",
            context=context,
            on_thought=None,
            confirm_callback=None,
        )
        svg = _read_svg_if_image(result.is_image, result.image_path)
        ai_msg = {
            "rolle": "ki",
            "text": result.text,
            "zeit": time.time(),
            "tag": result.tag,
            "report": result.report,
            "thoughts": result.thoughts,
            "sender": result.sender,
            "is_image": result.is_image,
            "image_path": result.image_path,
            "svg": svg,
        }
        messages.append(ai_msg)
        if conversation_id:
            _conversations[conversation_id] = messages
            try:
                ki_save_conversation(conversation_id, messages)
            except Exception:
                pass
        return jsonify({
            "ok": True,
            "conversation_id": conversation_id,
            "result": _result_to_dict(result),
            "messages": messages,
        })
    except Exception as error:
        logger.exception("Fehler bei der Bilderzeugung")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/image/last", methods=["GET"])
def image_last() -> Any:
    try:
        from bilder import IMAGE_DIR

        if IMAGE_DIR.is_dir():
            files = sorted(IMAGE_DIR.glob("*.svg"), key=lambda p: p.stat().st_mtime, reverse=True)
            if files:
                p = files[0]
                svg_content = p.read_text(encoding="utf-8")
                return jsonify({"ok": True, "image_path": str(p), "name": p.name, "svg": svg_content})
        from ki import LAST_IMAGE_FILE

        p = Path(LAST_IMAGE_FILE)
        if p.is_file():
            svg_content = p.read_text(encoding="utf-8") if p.suffix.lower() == ".svg" else ""
            return jsonify({"ok": True, "image_path": str(p), "name": p.name, "svg": svg_content})
        return jsonify({"ok": False, "error": "Kein Bild vorhanden."}), 404
    except Exception as error:
        logger.exception("Fehler beim Abrufen des letzten Bildes")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/image/open", methods=["POST"])
def image_open() -> Any:
    try:
        data = request.get_json(silent=True) or {}
        image_path = data.get("image_path")
        from bilder import IMAGE_DIR, open_image

        if not image_path and IMAGE_DIR.is_dir():
            files = sorted(IMAGE_DIR.glob("*.svg"), key=lambda p: p.stat().st_mtime, reverse=True)
            if files:
                image_path = str(files[0])
        if image_path:
            open_image(image_path)
            return jsonify({"ok": True, "message": f"Bild geöffnet: {image_path}"})
        return jsonify({"ok": False, "error": "Kein Bild gefunden."}), 404
    except Exception as error:
        logger.exception("Fehler beim Öffnen des Bildes")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/images", methods=["GET"])
def images_list() -> Any:
    try:
        from bilder import IMAGE_DIR

        imgs = []
        if IMAGE_DIR.is_dir():
            files = sorted(IMAGE_DIR.glob("*.svg"), key=lambda p: p.stat().st_mtime, reverse=True)
            for f in files[:40]:
                try:
                    svg_txt = f.read_text(encoding="utf-8")
                except Exception:
                    svg_txt = ""
                imgs.append({
                    "name": f.name,
                    "path": str(f),
                    "svg": svg_txt,
                    "mtime": f.stat().st_mtime,
                })
        return jsonify({"ok": True, "images": imgs})
    except Exception as error:
        logger.exception("Fehler beim Abrufen der Bilderliste")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/images/<filename>", methods=["DELETE"])
def delete_image(filename: str) -> Any:
    try:
        from bilder import IMAGE_DIR

        target = (IMAGE_DIR / filename).resolve()
        if not target.is_relative_to(IMAGE_DIR.resolve()):
            return jsonify({"ok": False, "error": "Ungültiger Dateiname."}), 403
        if target.is_file():
            target.unlink()
            return jsonify({"ok": True})
        return jsonify({"ok": False, "error": "Bild nicht gefunden."}), 404
    except Exception as error:
        logger.exception("Fehler beim Löschen des Bildes")
        return jsonify({"ok": False, "error": str(error)}), 500


# ===== TTS-Endpunkte =====

@api_bp.route("/tts/status", methods=["GET"])
def tts_status() -> Any:
    try:
        from sprach_ausgabe import ist_sprachausgabe_aktiv

        return jsonify({"ok": True, "active": bool(ist_sprachausgabe_aktiv())})
    except Exception:
        return jsonify({"ok": True, "active": False})


@api_bp.route("/tts/voices", methods=["GET"])
def tts_voices() -> Any:
    try:
        from sprach_ausgabe import ermittle_verfuegbare_stimmen

        return jsonify({"ok": True, "voices": ermittle_verfuegbare_stimmen()})
    except Exception as error:
        return jsonify({"ok": True, "voices": [], "warning": str(error)})


@api_bp.route("/tts/speak", methods=["POST"])
def tts_speak() -> Any:
    try:
        data = request.get_json(silent=True) or {}
        text = data.get("text", "")
        if not text:
            return jsonify({"ok": False, "error": "Kein Text angegeben."}), 400
        cfg = load_settings()
        voice = data.get("voice", cfg.get("tts_voice"))
        rate = int(data.get("rate", cfg.get("tts_rate", 0)) or 0)
        from sprach_ausgabe import vorlesen

        if voice or rate:
            vorlesen(text, asynchron=True, stimme=voice, rate=rate)
        else:
            vorlesen(text, asynchron=True)
        return jsonify({"ok": True})
    except Exception as error:
        logger.exception("Fehler beim Vorlesen")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/tts/stop", methods=["POST"])
def tts_stop() -> Any:
    try:
        from sprach_ausgabe import stoppe_sprache

        stoppe_sprache()
        return jsonify({"ok": True})
    except Exception as error:
        logger.exception("Fehler beim Stoppen der Sprachausgabe")
        return jsonify({"ok": False, "error": str(error)}), 500


# ===== Gedächtnis/Profil Endpunkte =====

@api_bp.route("/memory/profile", methods=["GET"])
def memory_profile() -> Any:
    try:
        from gedaechtnis import lade_gedaechtnis

        data = lade_gedaechtnis()
        masked_facts = []
        for idx, item in enumerate(data.get("fakten", [])):
            if isinstance(item, dict):
                masked_facts.append({
                    "index": idx,
                    "kategorie": str(item.get("kategorie", "allg")),
                    "fakt": _mask_memory_text(item.get("fakt", item.get("text", ""))),
                    "zeit": str(item.get("zeit", "")),
                })
            else:
                masked_facts.append({"index": idx, "kategorie": "allg", "fakt": _mask_memory_text(item), "zeit": ""})
        masked_notes = []
        for idx, item in enumerate(data.get("notizen", [])):
            if isinstance(item, dict):
                masked_notes.append({
                    "index": idx,
                    "text": _mask_memory_text(item.get("text", "")),
                    "zeit": str(item.get("zeit", "")),
                })
            else:
                masked_notes.append({"index": idx, "text": _mask_memory_text(item), "zeit": ""})
        prof = data.get("profil", {})
        return jsonify({
            "ok": True,
            "data": {
                "profil": prof,
                "fakten": masked_facts,
                "notizen": masked_notes,
            },
        })
    except Exception as error:
        logger.exception("Fehler beim Laden des Gedächtnisses")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/memory/profile", methods=["POST"])
def save_memory_profile() -> Any:
    try:
        from gedaechtnis import lade_gedaechtnis, speichere_gedaechtnis

        data = request.get_json(silent=True) or {}
        current = lade_gedaechtnis()
        profil = current.setdefault("profil", {})
        if "name" in data:
            profil["name"] = str(data["name"]).strip()
        if "wohnort" in data:
            profil["wohnort"] = str(data["wohnort"]).strip() or None
        if "interessen" in data and isinstance(data["interessen"], list):
            profil["interessen"] = [str(x).strip() for x in data["interessen"] if str(x).strip()]
        if "eigenschaften" in data and isinstance(data["eigenschaften"], list):
            profil["eigenschaften"] = [str(x).strip() for x in data["eigenschaften"] if str(x).strip()]
        if "fakten" in data and isinstance(data["fakten"], list):
            current["fakten"] = data["fakten"]
        if "notizen" in data and isinstance(data["notizen"], list):
            current["notizen"] = data["notizen"]
        speichere_gedaechtnis(current)
        return jsonify({"ok": True, "data": current})
    except Exception as error:
        logger.exception("Fehler beim Speichern des Profils")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/memory/entry", methods=["POST"])
def add_or_edit_memory_entry() -> Any:
    try:
        from gedaechtnis import lade_gedaechtnis, speichere_gedaechtnis

        data = request.get_json(silent=True) or {}
        action = data.get("action", "add")
        kind = data.get("kind", "fakt")
        index = data.get("index")
        text = (data.get("text") or "").strip()
        kategorie = (data.get("kategorie") or "allg").strip() or "allg"

        if action == "edit" and index is not None:
            res = handle_command(
                f"/gedaechtnis {kind} bearbeiten {int(index)} {text}",
                context={"source": "ui"},
                confirm_callback=lambda a, c: True,
            )
            return jsonify({"ok": True, "message": res.text})

        if action == "delete" and index is not None:
            res = handle_command(
                f"/gedaechtnis {kind} löschen {int(index)}",
                context={"source": "ui"},
                confirm_callback=lambda a, c: True,
            )
            return jsonify({"ok": True, "message": res.text})

        if not text:
            return jsonify({"ok": False, "error": "Text darf nicht leer sein."}), 400
        current = lade_gedaechtnis()
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        if kind == "notiz":
            current.setdefault("notizen", []).append({"text": text, "zeit": now_str})
        else:
            current.setdefault("fakten", []).append({"kategorie": kategorie, "fakt": text, "zeit": now_str})
        speichere_gedaechtnis(current)
        return jsonify({"ok": True, "message": "Eintrag gespeichert."})
    except Exception as error:
        logger.exception("Fehler beim Bearbeiten des Gedächtniseintrags")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/memory/undo", methods=["POST"])
def memory_undo() -> Any:
    try:
        res = handle_command("/gedaechtnis undo", context={"source": "ui"})
        return jsonify({"ok": True, "message": res.text})
    except Exception as error:
        logger.exception("Fehler beim Gedächtnis-Undo")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/memory/reset", methods=["POST"])
def memory_reset() -> Any:
    try:
        res = handle_command(
            "/gedaechtnis zurücksetzen",
            context={"source": "ui"},
            confirm_callback=lambda a, c: True,
        )
        return jsonify({"ok": True, "message": res.text})
    except Exception as error:
        logger.exception("Fehler beim Zurücksetzen des Gedächtnisses")
        return jsonify({"ok": False, "error": str(error)}), 500


# ===== Training-Status & Steuerung =====

_training_state: dict[str, Any] = {
    "is_active": False,
    "mode": "transformer",
    "model_type": "transformer",
    "task_id": None,
    "candidate_path": "",
    "epoch": 0,
    "total_epochs": 20,
    "loss": 0.0,
    "val_loss": 0.0,
    "perplexity": 0.0,
    "accuracy": 0.0,
    "progress": 0.0,
    "log": ["System bereit für Training."],
    "status": "Bereit",
}
_training_stop_event = threading.Event()


@api_bp.route("/training/status", methods=["GET"])
def training_status() -> Any:
    try:
        state = dict(_training_state)
        task_id = state.get("task_id")
        if task_id:
            info = GLOBAL_TASK_MANAGER.get_info(task_id)
            if info is not None:
                p = info.progress or {}
                epoch = int(p.get("epoch", 0) or 0)
                total = int(p.get("epochs", state.get("total_epochs", 5)) or 0)
                state["epoch"] = epoch
                state["total_epochs"] = total
                state["progress"] = round((epoch / total) * 100, 1) if total else 0.0
                if "loss" in p:
                    state["loss"] = round(float(p["loss"]), 4)
                if "perplexity" in p:
                    state["perplexity"] = round(float(p["perplexity"]), 2)
                if p.get("candidate"):
                    state["candidate_path"] = str(p["candidate"])
                if p.get("log_tail"):
                    state["log"] = list(p["log_tail"])
                running = info.status in {TaskStatus.RUNNING, TaskStatus.STOPPING, TaskStatus.IDLE}
                state["is_active"] = running
                if info.status == TaskStatus.COMPLETED:
                    state["status"] = "Kandidat gespeichert"
                    state["progress"] = 100.0
                elif info.status == TaskStatus.FAILED:
                    state["status"] = f"Fehler: {info.error or 'unbekannt'}"
                elif info.status == TaskStatus.STOPPED:
                    state["status"] = "Gestoppt"
                else:
                    state["status"] = f"Trainiere Torch-Kandidat ({epoch}/{total})..."
        return jsonify({"ok": True, "state": state})
    except Exception as error:
        logger.exception("Fehler beim Training-Status")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/training/start", methods=["POST"])
def training_start() -> Any:
    try:
        global _training_state, _training_stop_event
        if _training_state.get("is_active"):
            return jsonify({"ok": False, "error": "Training läuft bereits."}), 400
        if _training_state.get("task_id"):
            info = GLOBAL_TASK_MANAGER.get_info(_training_state["task_id"])
            if info and info.status in {TaskStatus.RUNNING, TaskStatus.STOPPING}:
                return jsonify({"ok": False, "error": "Kandidatentraining läuft bereits."}), 400

        data = request.get_json(silent=True) or {}
        model_type = data.get("model_type", "transformer")
        epochs = int(data.get("epochs", 10))
        torch_size = data.get("torch_size", "nano")

        if model_type == "torch":
            res = handle_command(
                f"/training starten {torch_size} {epochs}",
                context={"source": "ui"},
            )
            task_id = res.metadata.get("task_id") if res.metadata else None
            if not task_id:
                return jsonify({"ok": False, "error": res.text}), 400
            _training_state.update({
                "is_active": True,
                "mode": "torch",
                "model_type": f"torch_{torch_size}",
                "task_id": task_id,
                "candidate_path": str(res.metadata.get("candidate_path", "")),
                "epoch": 0,
                "total_epochs": epochs,
                "loss": 0.0,
                "val_loss": 0.0,
                "perplexity": 0.0,
                "accuracy": 0.0,
                "progress": 0.0,
                "status": res.text,
                "log": [f"=== {res.text} ==="],
            })
            return jsonify({"ok": True, "state": _training_state})

        _training_stop_event.clear()
        _training_state.update({
            "is_active": True,
            "mode": model_type,
            "model_type": model_type,
            "task_id": None,
            "candidate_path": "",
            "epoch": 0,
            "total_epochs": epochs,
            "loss": 0.0,
            "val_loss": 0.0,
            "perplexity": 0.0,
            "accuracy": 0.0,
            "progress": 0.0,
            "status": f"Trainiere {model_type.capitalize()}...",
            "log": [f"=== Training gestartet: {model_type.upper()} ({epochs} Epochen) ==="],
        })

        def _train_worker():
            try:
                if model_type == "transformer":
                    from ki import build_sprach_model

                    def _epoch_cb(epoch, total, train_loss, val_loss, acc):
                        _training_state["epoch"] = epoch
                        _training_state["total_epochs"] = total
                        _training_state["loss"] = round(train_loss, 4)
                        _training_state["val_loss"] = round(val_loss, 4)
                        _training_state["accuracy"] = round(acc * 100, 1)
                        _training_state["progress"] = round((epoch / total) * 100, 1) if total else 0
                        _training_state["log"].append(
                            f"Ep {epoch:>3}/{total} | Verlust {train_loss:.4f} | Val {val_loss:.4f} | Treffer {acc:.1%}"
                        )
                        if len(_training_state["log"]) > 100:
                            _training_state["log"] = _training_state["log"][-100:]

                    build_sprach_model(
                        epochs=epochs,
                        stop_event=_training_stop_event,
                        epoch_callback=_epoch_cb,
                    )
                    _training_state["log"].append("✓ Transformer-Kandidat erfolgreich gespeichert.")
                else:
                    from ki import build_model

                    build_model(epochs=epochs, stop_event=_training_stop_event)
                    _training_state["progress"] = 100.0
                    _training_state["log"].append("✓ Basis-RNN Training abgeschlossen.")

                _training_state["status"] = "Abgeschlossen"
            except Exception as err:
                logger.exception("Fehler während des Trainings")
                _training_state["status"] = f"Fehler: {err}"
                _training_state["log"].append(f"❌ Trainingsfehler: {err}")
            finally:
                _training_state["is_active"] = False

        threading.Thread(target=_train_worker, daemon=True).start()
        return jsonify({"ok": True, "state": _training_state})
    except Exception as error:
        logger.exception("Fehler beim Starten des Trainings")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/training/stop", methods=["POST"])
def training_stop() -> Any:
    try:
        global _training_stop_event
        task_id = _training_state.get("task_id")
        if task_id:
            res = handle_command(
                f"/training stoppen {task_id}",
                context={"source": "ui"},
                confirm_callback=lambda a, c: True,
            )
            _training_state["status"] = res.text
            _training_state["is_active"] = False
            return jsonify({"ok": True, "message": res.text})

        _training_stop_event.set()
        _training_state["status"] = "Wird gestoppt..."
        _training_state["log"].append("■ Abbruchsignal gesendet.")
        return jsonify({"ok": True})
    except Exception as error:
        logger.exception("Fehler beim Stoppen des Trainings")
        return jsonify({"ok": False, "error": str(error)}), 500


# ===== Graph Endpunkte =====

@api_bp.route("/graph/state", methods=["GET"])
def graph_state() -> Any:
    try:
        global _graph_cache
        state = load_graph_state()
        if state is None:
            state = GraphState()
        _graph_cache = _graph_state_to_dict(state)
        return jsonify({"ok": True, "state": _graph_cache})
    except Exception as error:
        logger.exception("Fehler beim Laden des Graph-Zustands")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/graph/state", methods=["POST"])
def graph_state_save() -> Any:
    try:
        data = request.get_json(silent=True) or {}
        state_dict = data.get("state", {})
        state = _dict_to_graph_state(state_dict)
        save_graph_state(state)
        global _graph_cache
        _graph_cache = _graph_state_to_dict(state)
        return jsonify({"ok": True, "state": _graph_cache})
    except Exception as error:
        logger.exception("Fehler beim Speichern des Graph-Zustands")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/graph/backups", methods=["GET"])
def graph_backups() -> Any:
    try:
        backups = list_backups()
        return jsonify({"ok": True, "backups": [b.name if hasattr(b, "name") else str(b) for b in backups]})
    except Exception as error:
        logger.exception("Fehler beim Auflisten der Graph-Backups")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/graph/backup/restore", methods=["POST"])
def graph_backup_restore() -> Any:
    try:
        data = request.get_json(silent=True) or {}
        backup_name = data.get("backup_name", "")
        if not backup_name:
            return jsonify({"ok": False, "error": "Kein Backup-Name angegeben."}), 400
        backups = list_backups()
        target = next((b for b in backups if (b.name if hasattr(b, "name") else str(b)) == backup_name), None)
        if target is None:
            return jsonify({"ok": False, "error": "Backup nicht gefunden."}), 404
        state = restore_from_backup(target, GRAPH_STATE_FILE)
        global _graph_cache
        _graph_cache = _graph_state_to_dict(state)
        return jsonify({"ok": True, "state": _graph_cache})
    except Exception as error:
        logger.exception("Fehler beim Wiederherstellen des Graph-Backups")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/graph/card", methods=["POST"])
def graph_add_card() -> Any:
    try:
        data = request.get_json(silent=True) or {}
        state = _dict_to_graph_state(data["state"]) if "state" in data else (load_graph_state() or GraphState())
        card_data = data.get("card", {})
        card = Card(
            id=card_data.get("id", new_id()),
            title=card_data.get("title", "Neue Notiz"),
            body=card_data.get("body", ""),
            cluster_id=card_data.get("cluster_id") or None,
            x=float(card_data.get("x", 0.0)),
            y=float(card_data.get("y", 0.0)),
            color=card_data.get("color") or "#38bdf8",
            tags=list(card_data.get("tags", [])),
            favorite=bool(card_data.get("favorite", False)),
            label=card_data.get("label", ""),
            size=card_data.get("size", "normal"),
            source_path=card_data.get("source_path", ""),
            created_at=float(card_data.get("created_at", now_ts())),
            modified_at=float(card_data.get("modified_at", now_ts())),
        )
        state.cards[card.id] = card
        save_graph_state(state)
        global _graph_cache
        _graph_cache = _graph_state_to_dict(state)
        return jsonify({"ok": True, "state": _graph_cache, "card": _card_to_dict(card)})
    except Exception as error:
        logger.exception("Fehler beim Hinzufügen der Graph-Karte")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/graph/card/<card_id>", methods=["POST"])
def graph_update_card(card_id: str) -> Any:
    try:
        data = request.get_json(silent=True) or {}
        card_data = data.get("card", {})
        state = load_graph_state() or GraphState()
        if card_id not in state.cards:
            return jsonify({"ok": False, "error": "Karte nicht gefunden."}), 404
        c = state.cards[card_id]
        if "title" in card_data:
            c.title = str(card_data["title"]).strip() or "Ohne Titel"
        if "body" in card_data:
            c.body = str(card_data["body"])
        if "tags" in card_data and isinstance(card_data["tags"], list):
            c.tags = [str(t).strip() for t in card_data["tags"] if str(t).strip()]
        if "favorite" in card_data:
            c.favorite = bool(card_data["favorite"])
        if "cluster_id" in card_data:
            c.cluster_id = card_data["cluster_id"] or None
        if "color" in card_data and card_data["color"]:
            c.color = str(card_data["color"])
        if "x" in card_data:
            c.x = float(card_data["x"])
        if "y" in card_data:
            c.y = float(card_data["y"])
        c.modified_at = now_ts()
        save_graph_state(state)
        global _graph_cache
        _graph_cache = _graph_state_to_dict(state)
        return jsonify({"ok": True, "state": _graph_cache, "card": _card_to_dict(c)})
    except Exception as error:
        logger.exception("Fehler beim Aktualisieren der Karte")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/graph/card/<card_id>", methods=["DELETE"])
def graph_delete_card(card_id: str) -> Any:
    try:
        data = request.get_json(silent=True) or {}
        state = _dict_to_graph_state(data["state"]) if "state" in data else (load_graph_state() or GraphState())
        state.cards.pop(card_id, None)
        state.links = {k: v for k, v in state.links.items() if v.source_id != card_id and v.target_id != card_id}
        save_graph_state(state)
        global _graph_cache
        _graph_cache = _graph_state_to_dict(state)
        return jsonify({"ok": True, "state": _graph_cache})
    except Exception as error:
        logger.exception("Fehler beim Löschen der Graph-Karte")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/graph/link", methods=["POST"])
def graph_add_link() -> Any:
    try:
        data = request.get_json(silent=True) or {}
        state = _dict_to_graph_state(data["state"]) if "state" in data else (load_graph_state() or GraphState())
        link_data = data.get("link", {})
        link = Link(
            id=link_data.get("id", new_id()),
            source_id=link_data.get("source_id", ""),
            target_id=link_data.get("target_id", ""),
            relation_type=link_data.get("relation_type") or link_data.get("link_type", "verweist_auf"),
        )
        state.links[link.id] = link
        save_graph_state(state)
        global _graph_cache
        _graph_cache = _graph_state_to_dict(state)
        return jsonify({"ok": True, "state": _graph_cache, "link": _link_to_dict(link)})
    except Exception as error:
        logger.exception("Fehler beim Hinzufügen der Graph-Verbindung")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/graph/link/delete", methods=["POST"])
def graph_delete_link() -> Any:
    try:
        data = request.get_json(silent=True) or {}
        link_id = data.get("link_id")
        source_id = data.get("source_id")
        target_id = data.get("target_id")
        state = load_graph_state() or GraphState()
        if link_id:
            state.links.pop(link_id, None)
        elif source_id and target_id:
            state.links = {k: v for k, v in state.links.items() if not (v.source_id == source_id and v.target_id == target_id)}
        save_graph_state(state)
        global _graph_cache
        _graph_cache = _graph_state_to_dict(state)
        return jsonify({"ok": True, "state": _graph_cache})
    except Exception as error:
        logger.exception("Fehler beim Löschen des Links")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/graph/cluster", methods=["POST"])
def graph_add_cluster() -> Any:
    try:
        data = request.get_json(silent=True) or {}
        state = _dict_to_graph_state(data["state"]) if "state" in data else (load_graph_state() or GraphState())
        if not state.can_add_cluster():
            return jsonify({"ok": False, "error": f"Maximal {MAX_CLUSTERS} Cluster erlaubt."}), 400
        cluster_data = data.get("cluster", {})
        cluster = Cluster(
            id=cluster_data.get("id", new_id()),
            name=(cluster_data.get("name") or cluster_data.get("title", "")).strip() or "Neuer Cluster",
            color=cluster_data.get("color", "#a78bfa"),
            x=float(cluster_data.get("x", 0.0)),
            y=float(cluster_data.get("y", 0.0)),
            radius=float(cluster_data.get("radius", 220.0)),
            visible=bool(cluster_data.get("visible", True)),
            importance=int(cluster_data.get("importance", 0)),
        )
        state.clusters[cluster.id] = cluster
        save_graph_state(state)
        global _graph_cache
        _graph_cache = _graph_state_to_dict(state)
        return jsonify({"ok": True, "state": _graph_cache, "cluster": _cluster_to_dict(cluster)})
    except Exception as error:
        logger.exception("Fehler beim Hinzufügen des Graph-Clusters")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/graph/cluster/<cluster_id>", methods=["POST"])
def graph_update_cluster(cluster_id: str) -> Any:
    try:
        data = request.get_json(silent=True) or {}
        cluster_data = data.get("cluster", data)
        state = load_graph_state() or GraphState()
        if cluster_id not in state.clusters:
            return jsonify({"ok": False, "error": "Cluster nicht gefunden."}), 404
        cl = state.clusters[cluster_id]
        if "name" in cluster_data and str(cluster_data["name"]).strip():
            cl.name = str(cluster_data["name"]).strip()
        if "color" in cluster_data and cluster_data["color"]:
            cl.color = str(cluster_data["color"])
        if "visible" in cluster_data:
            cl.visible = bool(cluster_data["visible"])
        if "x" in cluster_data:
            cl.x = float(cluster_data["x"])
        if "y" in cluster_data:
            cl.y = float(cluster_data["y"])
        save_graph_state(state)
        global _graph_cache
        _graph_cache = _graph_state_to_dict(state)
        return jsonify({"ok": True, "state": _graph_cache, "cluster": _cluster_to_dict(cl)})
    except Exception as error:
        logger.exception("Fehler beim Aktualisieren des Clusters")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/graph/cluster/<cluster_id>", methods=["DELETE"])
def graph_delete_cluster(cluster_id: str) -> Any:
    try:
        state = load_graph_state() or GraphState()
        state.clusters.pop(cluster_id, None)
        for card in state.cards.values():
            if card.cluster_id == cluster_id:
                card.cluster_id = None
        save_graph_state(state)
        global _graph_cache
        _graph_cache = _graph_state_to_dict(state)
        return jsonify({"ok": True, "state": _graph_cache})
    except Exception as error:
        logger.exception("Fehler beim Löschen des Clusters")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/graph/auto-layout", methods=["POST"])
def graph_auto_layout() -> Any:
    try:
        state = load_graph_state() or GraphState()
        clusters = [c for c in state.clusters.values() if c.visible]
        if clusters:
            radius = 700.0
            n = len(clusters)
            for i, cluster in enumerate(clusters):
                if cluster.locked:
                    continue
                angle = 2 * math.pi * i / max(n, 1)
                cluster.x = math.cos(angle) * radius
                cluster.y = math.sin(angle) * radius
                cards = state.cards_in_cluster(cluster.id)
                card_n = len(cards)
                if card_n > 0:
                    card_radius = min(120.0, 40.0 + card_n * 10.0)
                    for j, card in enumerate(cards):
                        if card.position_locked:
                            continue
                        c_angle = 2 * math.pi * j / max(card_n, 1)
                        card.x = cluster.x + math.cos(c_angle) * card_radius
                        card.y = cluster.y + math.sin(c_angle) * card_radius
        save_graph_state(state)
        global _graph_cache
        _graph_cache = _graph_state_to_dict(state)
        return jsonify({"ok": True, "state": _graph_cache})
    except Exception as error:
        logger.exception("Fehler bei Graph Auto-Layout")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/graph/statistics", methods=["GET"])
def graph_statistics() -> Any:
    try:
        state = load_graph_state() or GraphState()
        total_cards = len(state.cards)
        total_links = len(state.links)
        total_clusters = len(state.clusters)

        linked_ids = set()
        for link in state.links.values():
            linked_ids.add(link.source_id)
            linked_ids.add(link.target_id)
        orphans = [c.id for c in state.cards.values() if c.id not in linked_ids]

        density = (2 * total_links / (total_cards * (total_cards - 1))) if total_cards > 1 else 0.0

        tags_count: dict[str, int] = {}
        for c in state.cards.values():
            for t in c.tags:
                tags_count[t] = tags_count.get(t, 0) + 1

        return jsonify({
            "ok": True,
            "total_cards": total_cards,
            "total_links": total_links,
            "total_clusters": total_clusters,
            "orphan_cards": len(orphans),
            "density": round(density, 4),
            "tags": dict(sorted(tags_count.items(), key=lambda x: x[1], reverse=True)[:10]),
        })
    except Exception as error:
        logger.exception("Fehler bei Graph-Statistiken")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/graph/orphans", methods=["GET"])
def graph_orphans() -> Any:
    try:
        state = load_graph_state() or GraphState()
        linked_ids = set()
        for link in state.links.values():
            linked_ids.add(link.source_id)
            linked_ids.add(link.target_id)
        orphans = [_card_to_dict(c) for c in state.cards.values() if c.id not in linked_ids]
        return jsonify({"ok": True, "orphans": orphans})
    except Exception as error:
        logger.exception("Fehler beim Abrufen verwaister Notizen")
        return jsonify({"ok": False, "error": str(error)}), 500


# ===== Deck Endpunkte =====

@api_bp.route("/deck/state", methods=["GET"])
def get_deck_state() -> Any:
    try:
        from core.graph_storage import DECK_STATE_FILE

        if DECK_STATE_FILE.is_file():
            data = json.loads(DECK_STATE_FILE.read_text(encoding="utf-8"))
        else:
            data = {"cards": [], "orbs": [], "strokes": []}
        return jsonify({"ok": True, "state": data})
    except Exception as error:
        logger.exception("Fehler beim Laden des Deck-Status")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/deck/state", methods=["POST"])
def save_deck_state() -> Any:
    try:
        from core.graph_storage import DECK_STATE_FILE

        data = request.get_json(silent=True) or {}
        DECK_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        DECK_STATE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return jsonify({"ok": True})
    except Exception as error:
        logger.exception("Fehler beim Speichern des Deck-Status")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/system/info", methods=["GET"])
def system_info() -> Any:
    try:
        import platform
        from runtime_paths import display_user_data_directory
        from start_tet import __version__

        return jsonify({
            "ok": True,
            "version": __version__,
            "app_name": "TET AI WORKSPACE",
            "user_data_path": display_user_data_directory(),
            "platform": platform.platform(),
            "python_version": platform.python_version(),
        })
    except Exception as error:
        logger.exception("Fehler beim Abrufen der Systeminfo")
        return jsonify({"ok": False, "error": str(error)}), 500


# ===== Hilfsfunktionen für Graph =====

def _graph_state_to_dict(state: GraphState) -> dict[str, Any]:
    return {
        "cards": [_card_to_dict(c) for c in state.cards.values()],
        "links": [_link_to_dict(l) for l in state.links.values()],
        "clusters": [_cluster_to_dict(c) for c in state.clusters.values()],
        "settings": _settings_to_dict(state.settings),
    }


def _card_to_dict(card: Card) -> dict[str, Any]:
    return {
        "id": card.id,
        "title": card.title,
        "body": card.body,
        "cluster_id": card.cluster_id,
        "x": card.x,
        "y": card.y,
        "color": card.color,
        "tags": list(card.tags),
        "favorite": card.favorite,
        "label": card.label,
        "size": card.size,
        "source_path": card.source_path,
        "locked": card.locked,
        "position_locked": card.position_locked,
        "attachments": list(card.attachments),
        "created_at": card.created_at,
        "modified_at": card.modified_at,
    }


def _link_to_dict(link: Link) -> dict[str, Any]:
    return {
        "id": link.id,
        "source_id": link.source_id,
        "target_id": link.target_id,
        "relation_type": link.relation_type,
        "link_type": link.relation_type,
        "created_at": link.created_at,
    }


def _cluster_to_dict(cluster: Cluster) -> dict[str, Any]:
    return {
        "id": cluster.id,
        "name": cluster.name,
        "title": cluster.name,
        "color": cluster.color,
        "x": cluster.x,
        "y": cluster.y,
        "radius": cluster.radius,
        "visible": cluster.visible,
        "locked": cluster.locked,
        "expanded": cluster.expanded,
        "importance": cluster.importance,
        "sort_order": cluster.sort_order,
    }


def _settings_to_dict(settings: Any) -> dict[str, Any]:
    if settings is None:
        return {}
    return {
        "theme_mode": getattr(settings, "theme_mode", "dunkel"),
        "show_labels": getattr(settings, "show_labels", True),
        "zoom_factor": getattr(settings, "zoom_factor", 1.0),
        "relation_types": list(getattr(settings, "relation_types", [])),
    }


def _dict_to_graph_state(d: dict[str, Any]) -> GraphState:
    state = GraphState()
    for cd in d.get("cards", []):
        card = Card(
            id=cd.get("id", new_id()),
            title=cd.get("title", ""),
            body=cd.get("body", ""),
            cluster_id=cd.get("cluster_id"),
            x=float(cd.get("x", 0.0)),
            y=float(cd.get("y", 0.0)),
            color=cd.get("color") or "#38bdf8",
            tags=list(cd.get("tags", [])),
            favorite=bool(cd.get("favorite", False)),
            label=cd.get("label", ""),
            size=cd.get("size", "normal"),
            source_path=cd.get("source_path", ""),
            locked=bool(cd.get("locked", False)),
            position_locked=bool(cd.get("position_locked", False)),
            attachments=list(cd.get("attachments", [])),
            created_at=float(cd.get("created_at", now_ts())),
            modified_at=float(cd.get("modified_at", now_ts())),
        )
        state.cards[card.id] = card
    for ld in d.get("links", []):
        link = Link(
            id=ld.get("id", new_id()),
            source_id=ld.get("source_id", ""),
            target_id=ld.get("target_id", ""),
            relation_type=ld.get("relation_type") or ld.get("link_type", "verweist_auf"),
        )
        state.links[link.id] = link
    for cd in d.get("clusters", []):
        cluster = Cluster(
            id=cd.get("id", new_id()),
            name=cd.get("name") or cd.get("title", ""),
            color=cd.get("color", "#a78bfa"),
            x=float(cd.get("x", 0.0)),
            y=float(cd.get("y", 0.0)),
            radius=float(cd.get("radius", 220.0)),
            visible=bool(cd.get("visible", True)),
            locked=bool(cd.get("locked", False)),
            expanded=bool(cd.get("expanded", True)),
            importance=int(cd.get("importance", 0)),
            sort_order=int(cd.get("sort_order", 0)),
        )
        state.clusters[cluster.id] = cluster
    if isinstance(d.get("settings"), dict):
        state.settings = GraphSettings.from_dict(d["settings"])
    return state


# ===== PC-Steuerung / Analyse / Generischer Befehl =====

@api_bp.route("/pc/<path:command>", methods=["POST"])
def pc_command(command: str) -> Any:
    try:
        data = request.get_json(silent=True) or {}
        confirm = data.get("confirm", False)
        full_cmd = f"/pc {command}"
        result = handle_command(full_cmd, context={"source": "web", "settings": {}}, confirm_callback=lambda a, c: bool(confirm))
        return jsonify({"ok": True, "result": _result_to_dict(result)})
    except Exception as error:
        logger.exception("Fehler bei PC-Befehl")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/analyze", methods=["POST"])
def analyze() -> Any:
    try:
        data = request.get_json(silent=True) or {}
        text = data.get("text", "").strip()
        analysis_type = data.get("type", "analyse")
        if not text:
            return jsonify({"ok": False, "error": "Kein Text zum Analysieren angegeben."}), 400

        cmd_map = {
            "analyse": "/analyse",
            "zusammenfassung": "/zusammenfassung",
            "sprache": "/sprache",
            "zusammenhang": "/zusammenhang",
        }
        cmd = cmd_map.get(analysis_type, "/analyse")
        result = handle_command(f"{cmd} {text}", context={"source": "web", "settings": {}})
        return jsonify({"ok": True, "result": _result_to_dict(result)})
    except Exception as error:
        logger.exception("Fehler bei der Analyse")
        return jsonify({"ok": False, "error": str(error)}), 500


@api_bp.route("/command", methods=["POST"])
def generic_command() -> Any:
    try:
        data = request.get_json(silent=True) or {}
        prompt = data.get("prompt", "").strip()
        messages = data.get("messages", [])
        settings = data.get("settings", {})
        confirm = data.get("confirm", False)
        if not prompt:
            return jsonify({"ok": False, "error": "Kein Befehl angegeben."}), 400

        result = handle_command(
            prompt,
            context={"messages": messages, "settings": settings, "source": "web"},
            confirm_callback=lambda a, c: bool(confirm),
        )
        return jsonify({"ok": True, "result": _result_to_dict(result)})
    except Exception as error:
        logger.exception("Fehler beim Befehl")
        return jsonify({"ok": False, "error": str(error)}), 500
