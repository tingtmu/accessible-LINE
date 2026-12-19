"""Single dedicated UI Automation thread.

All UIA/COM work runs on one daemon thread (COM objects must not cross threads).
If a call hangs past its timeout, that thread is abandoned and a fresh one is
started, so one stuck COM call cannot block the server forever.
"""

from __future__ import annotations

import concurrent.futures
import logging
import queue
import threading
from collections.abc import Callable
from typing import Any, TypeVar

from .errors import LineError

log = logging.getLogger(__name__)
T = TypeVar("T")


def init_uiautomation() -> Any:
    """Initialize COM/UIA for the current thread and silence uiautomation's logger.

    uiautomation's Logger writes to ./@AutomationLog.txt and stdout, and may
    include element names (private chat data). We disable both.
    """
    import uiautomation as auto  # imported lazily: only ever on the worker thread

    auto.Logger.SetLogFile("")
    setattr(auto.Logger, "Write", staticmethod(lambda *a, **k: None))  # noqa: B010 - stubs type it
    auto.SetGlobalSearchTimeout(2)
    return auto.UIAutomationInitializerInThread()


class UiaWorker:
    def __init__(self, init: Callable[[], Any] = init_uiautomation) -> None:
        self._init = init
        self._lock = threading.Lock()
        self._queue: queue.Queue | None = None
        self.restarts = 0
        self.init_failed = False
        self._start()

    def _start(self) -> None:
        q: queue.Queue = queue.Queue()
        threading.Thread(target=self._run, args=(q,), daemon=True, name="uia-worker").start()
        self._queue = q

    def _run(self, q: queue.Queue) -> None:
        try:
            keepalive = self._init()
        except Exception as exc:  # noqa: BLE001 - fail every queued call instead of hanging
            log.error("UIA init failed: %s", type(exc).__name__)
            keepalive, init_error = None, exc
            self.init_failed = True
        else:
            init_error = None
        while True:
            item = q.get()
            if item is None:
                break
            fn, fut = item
            if not fut.set_running_or_notify_cancel():
                continue
            if init_error is not None:
                fut.set_exception(init_error)
                continue
            try:
                fut.set_result(fn())
            except BaseException as exc:  # noqa: BLE001 - propagated to caller
                fut.set_exception(exc)
        del keepalive

    def call(self, fn: Callable[[], T], timeout: float = 15.0) -> T:
        fut: concurrent.futures.Future = concurrent.futures.Future()
        with self._lock:
            q = self._queue
        if q is None:
            raise RuntimeError("worker closed")
        q.put((fn, fut))
        try:
            return fut.result(timeout)
        except concurrent.futures.TimeoutError:
            fut.cancel()  # a call still queued behind the stuck one must never run late
            with self._lock:
                if self._queue is q:  # first caller to notice: replace the stuck thread
                    log.warning("UIA call timed out; restarting worker thread")
                    q.put(None)  # the stuck thread exits once its call returns
                    self.restarts += 1
                    self._start()
            raise LineError("timeout") from None

    def close(self) -> None:
        with self._lock:
            if self._queue is not None:
                self._queue.put(None)
                self._queue = None
