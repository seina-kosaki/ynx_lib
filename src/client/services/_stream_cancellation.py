from threading import Lock


class StreamCancellation:
    def __init__(self):
        self._lock = Lock()
        self._cancelled = False

    def is_cancelled(self):
        with self._lock:
            return self._cancelled

    def try_cancel(self):
        with self._lock:
            if self._cancelled:
                return False
            self._cancelled = True
            return True

    def try_commit(self):
        with self._lock:
            # この判定を応答引き渡しの確定時点とする。
            return not self._cancelled
