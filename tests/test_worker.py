import threading

from pi_device.spotify.worker import Worker


def test_worker_runs_actions_in_order_and_survives_errors() -> None:
    done: list[int] = []
    finished = threading.Event()
    ticked = threading.Event()

    def fail() -> None:
        raise ValueError("unexpected")

    worker = Worker("test-worker", on_tick=ticked.set)
    # Work handed over before the start is not lost
    worker.post(lambda: done.append(1))
    worker.start()
    worker.post(fail)
    worker.post(lambda: done.append(2))
    worker.post(finished.set)
    assert finished.wait(timeout=5.0) and ticked.wait(timeout=5.0)
    worker.stop()
    assert done == [1, 2]
