import threading
import time

import pytest

from accessible_line.errors import LineError
from accessible_line.worker import UiaWorker


def make():
    return UiaWorker(init=lambda: None)


def test_runs_on_single_dedicated_thread():
    w = make()
    names = {w.call(lambda: threading.current_thread().name) for _ in range(5)}
    assert names == {"uia-worker"}
    assert w.call(lambda: threading.current_thread()) is not threading.main_thread()
    w.close()


def test_exception_propagates():
    w = make()
    with pytest.raises(ZeroDivisionError):
        w.call(lambda: 1 / 0)
    assert w.call(lambda: 42) == 42
    w.close()


def test_timeout_restarts_worker():
    w = make()
    with pytest.raises(LineError) as e:
        w.call(lambda: time.sleep(2), timeout=0.1)
    assert e.value.code == "timeout"
    assert w.restarts == 1
    assert w.call(lambda: "alive", timeout=1) == "alive"
    w.close()


def test_init_failure_fails_calls_fast():
    def bad_init():
        raise RuntimeError("no COM")

    w = UiaWorker(init=bad_init)
    with pytest.raises(RuntimeError):
        w.call(lambda: 1, timeout=2)
    w.close()


def test_timed_out_queued_call_never_runs():
    w = make()
    ran = []
    blocker = threading.Event()
    t = threading.Thread(target=lambda: w.call(blocker.wait, timeout=5))
    t.start()
    time.sleep(0.05)
    with pytest.raises(LineError):
        w.call(lambda: ran.append(1), timeout=0.1)  # queued behind the blocker
    blocker.set()
    t.join()
    time.sleep(0.1)
    assert ran == []
    w.close()
