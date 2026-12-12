import threading

import pytest

from core.task_manager import TaskManager, TaskStatus


def _wait_for_worker(manager, task_id):
    thread = manager._tasks[task_id]["thread"]
    thread.join(timeout=2)
    assert not thread.is_alive()


def test_worker_exception_is_exposed_as_error():
    manager = TaskManager()

    def failing_job(stop_event, update_progress):
        raise ValueError("ungültiger Testzustand")

    manager.register_task("failure", "Fehler-Test", failing_job)
    assert manager.start_task("failure") is True
    _wait_for_worker(manager, "failure")

    info = manager.get_info("failure")
    assert info.status == TaskStatus.ERROR
    assert info.error == "ungültiger Testzustand"
    assert info.finished_at is not None


def test_unknown_task_has_consistent_query_and_control_results():
    manager = TaskManager()

    assert manager.get_info("unknown") is None
    assert manager.stop_task("unknown") is False
    with pytest.raises(KeyError, match="nicht registriert"):
        manager.start_task("unknown")


def test_stopping_one_parallel_task_does_not_stop_another():
    manager = TaskManager()
    started = {task_id: threading.Event() for task_id in ("first", "second")}

    def waiting_job(task_id):
        def run(stop_event, update_progress):
            started[task_id].set()
            stop_event.wait(timeout=2)
        return run

    manager.register_task("first", "Erster Task", waiting_job("first"))
    manager.register_task("second", "Zweiter Task", waiting_job("second"))
    manager.start_task("first")
    manager.start_task("second")

    assert started["first"].wait(timeout=1)
    assert started["second"].wait(timeout=1)
    assert manager.stop_task("first", timeout=1) is True

    assert manager.get_info("first").status == TaskStatus.STOPPED
    assert manager.is_running("second") is True
    assert manager.stop_task("second", timeout=1) is True


def test_stop_all_stops_every_running_task():
    manager = TaskManager()
    started = {task_id: threading.Event() for task_id in ("first", "second")}

    def waiting_job(task_id):
        def run(stop_event, update_progress):
            started[task_id].set()
            stop_event.wait(timeout=2)
        return run

    for task_id in started:
        manager.register_task(task_id, task_id, waiting_job(task_id))
        manager.start_task(task_id)
    assert all(event.wait(timeout=1) for event in started.values())

    manager.stop_all(timeout=1)

    assert all(manager.get_info(task_id).status == TaskStatus.STOPPED for task_id in started)


def test_stop_all_keeps_timed_out_worker_in_stopping_state():
    manager = TaskManager()
    started = threading.Event()
    release = threading.Event()

    def blocked_job(stop_event, update_progress):
        started.set()
        release.wait(timeout=2)

    manager.register_task("blocked", "Blockierter Task", blocked_job)
    manager.start_task("blocked")
    assert started.wait(timeout=1)

    manager.stop_all(timeout=0.01)

    assert manager._tasks["blocked"]["thread"].is_alive()
    assert manager.get_info("blocked").status == TaskStatus.STOPPING

    release.set()
    _wait_for_worker(manager, "blocked")
    assert manager.get_info("blocked").status == TaskStatus.STOPPED


def test_finished_task_id_can_be_registered_again():
    manager = TaskManager()
    completed = []

    def job(stop_event, update_progress):
        completed.append(True)

    manager.register_task("reusable", "Erster Lauf", job)
    manager.start_task("reusable")
    _wait_for_worker(manager, "reusable")
    assert manager.get_info("reusable").status == TaskStatus.FINISHED

    manager.register_task("reusable", "Zweiter Lauf", job)
    assert manager.start_task("reusable") is True
    _wait_for_worker(manager, "reusable")

    assert completed == [True, True]
    assert manager.get_info("reusable").status == TaskStatus.FINISHED