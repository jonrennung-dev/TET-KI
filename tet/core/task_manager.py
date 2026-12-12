"""TET Task-Manager: Unabhängige Hintergrundjobs mit separatem Start/Stopp/Status.

Verhindert, dass sich Hintergrund-Trainingsjobs gegenseitig blockieren oder ein
gemeinsames Stop-Event den gesamten Chat oder andere Aufgaben lahmlegt.
"""

from __future__ import annotations

import enum
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

logger = logging.getLogger("tet.task_manager")


class TaskStatus(str, enum.Enum):
    IDLE = "idle"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"
    FINISHED = "finished"
    ERROR = "error"


@dataclass
class TaskInfo:
    id: str
    name: str
    status: TaskStatus = TaskStatus.IDLE
    progress: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    started_at: float | None = None
    finished_at: float | None = None


class TaskManager:
    """Verwaltet Hintergrundjobs mit unabhängigem Lebenszyklus."""

    def __init__(self):
        self._lock = threading.Lock()
        self._tasks: dict[str, dict[str, Any]] = {}

    def register_task(
        self,
        task_id: str,
        name: str,
        target_fn: Callable[..., Any],
    ) -> None:
        """Registriert eine neue Hintergrundaufgabe."""
        with self._lock:
            if task_id in self._tasks and self._tasks[task_id]["status"] == TaskStatus.RUNNING:
                raise RuntimeError(f"Aufgabe '{task_id}' läuft bereits und kann nicht neu registriert werden.")
            self._tasks[task_id] = {
                "name": name,
                "target_fn": target_fn,
                "status": TaskStatus.IDLE,
                "progress": {},
                "error": None,
                "started_at": None,
                "finished_at": None,
                "stop_event": threading.Event(),
                "thread": None,
            }

    def start_task(self, task_id: str, *args: Any, **kwargs: Any) -> bool:
        """Startet eine registrierte Aufgabe in einem eigenen Thread."""
        with self._lock:
            task = self._tasks.get(task_id)
            if not task:
                raise KeyError(f"Aufgabe '{task_id}' ist nicht registriert.")
            if task["status"] == TaskStatus.RUNNING:
                return False  # Läuft bereits

            stop_event = threading.Event()
            task["stop_event"] = stop_event
            task["status"] = TaskStatus.RUNNING
            task["error"] = None
            task["started_at"] = time.time()
            task["finished_at"] = None
            task["progress"] = {"nachricht": "Startet..."}

            def _worker_wrapper():
                try:
                    def update_progress(data: dict[str, Any]):
                        with self._lock:
                            if task_id in self._tasks:
                                self._tasks[task_id]["progress"].update(data)

                    # Ziel-Funktion aufrufen (erhält stop_event und optional progress_callback)
                    task["target_fn"](
                        *args,
                        stop_event=stop_event,
                        update_progress=update_progress,
                        **kwargs,
                    )
                    with self._lock:
                        if stop_event.is_set():
                            task["status"] = TaskStatus.STOPPED
                        else:
                            task["status"] = TaskStatus.FINISHED
                except Exception as exc:
                    logger.exception("Fehler in Hintergrundaufgabe %s", task_id)
                    with self._lock:
                        task["status"] = TaskStatus.ERROR
                        task["error"] = str(exc)
                finally:
                    with self._lock:
                        task["finished_at"] = time.time()

            thread = threading.Thread(
                target=_worker_wrapper,
                name=f"TET-Task-{task_id}",
                daemon=True,
            )
            task["thread"] = thread
            thread.start()
            return True

    def stop_task(self, task_id: str, timeout: float = 5.0) -> bool:
        """Signalisiert einer Aufgabe das Beenden und wartet optional."""
        with self._lock:
            task = self._tasks.get(task_id)
            if not task:
                return False
            if task["status"] != TaskStatus.RUNNING:
                return True
            task["status"] = TaskStatus.STOPPING
            task["stop_event"].set()
            thread = task.get("thread")

        if thread and thread.is_alive():
            thread.join(timeout=timeout)

        with self._lock:
            if thread and thread.is_alive():
                return False
            task["status"] = TaskStatus.STOPPED
            return True

    def stop_all(self, timeout: float = 5.0) -> None:
        """Stoppt alle laufenden Aufgaben gleichzeitig."""
        running_ids = []
        with self._lock:
            for task_id, task in self._tasks.items():
                if task["status"] == TaskStatus.RUNNING:
                    task["status"] = TaskStatus.STOPPING
                    task["stop_event"].set()
                    running_ids.append((task_id, task.get("thread")))

        start_time = time.time()
        for task_id, thread in running_ids:
            if thread and thread.is_alive():
                remaining = max(0.0, timeout - (time.time() - start_time))
                if remaining > 0:
                    thread.join(timeout=remaining)
            with self._lock:
                task = self._tasks.get(task_id)
                if task and task["status"] == TaskStatus.STOPPING and (
                    thread is None or not thread.is_alive()
                ):
                    self._tasks[task_id]["status"] = TaskStatus.STOPPED

    def is_running(self, task_id: str) -> bool:
        """Prüft, ob eine Aufgabe gerade aktiv läuft."""
        with self._lock:
            task = self._tasks.get(task_id)
            return bool(task and task["status"] == TaskStatus.RUNNING)

    def get_info(self, task_id: str) -> TaskInfo | None:
        """Liefert strukturierte Informationen zu einer Aufgabe."""
        with self._lock:
            task = self._tasks.get(task_id)
            if not task:
                return None
            return TaskInfo(
                id=task_id,
                name=task["name"],
                status=task["status"],
                progress=dict(task["progress"]),
                error=task["error"],
                started_at=task["started_at"],
                finished_at=task["finished_at"],
            )

    def list_tasks(self) -> list[TaskInfo]:
        """Gibt eine Liste aller registrierten Aufgaben zurück."""
        with self._lock:
            return [
                TaskInfo(
                    id=t_id,
                    name=t["name"],
                    status=t["status"],
                    progress=dict(t["progress"]),
                    error=t["error"],
                    started_at=t["started_at"],
                    finished_at=t["finished_at"],
                )
                for t_id, t in self._tasks.items()
            ]


# Globales Singleton für die Applikation
GLOBAL_TASK_MANAGER = TaskManager()
