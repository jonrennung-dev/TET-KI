import threading

from ki import start_tet_listener


def main():
    stop_requested = threading.Event()
    listener = start_tet_listener(on_exit=stop_requested.set)
    if listener is None:
        return
    try:
        stop_requested.wait()
    except KeyboardInterrupt:
        pass
    finally:
        listener.stop()


if __name__ == "__main__":
    main()