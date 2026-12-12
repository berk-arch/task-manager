"""The background helper for the shared team folder (v0.23).

A slow or unreachable network folder can make Windows wait 20-60 s before it gives up. So every
access to the team folder runs here, in one helper thread, and the window only gets the answer
later: clicks never wait for the network.

- One job at a time. While a job is still running, the regular checks (mailbox, last seen) are
  simply skipped, so a dead folder never piles up work.
- A job that takes longer than TIMEOUT_S counts as "offline"; its late answer is thrown away.
  (The team report, v0.23.6, gets longer: writing a big Excel file takes time, not the network.)
- The answer comes back on a short timer that only runs while a job is out.
Tests set `inline = True` to run jobs at once, without the thread."""
import queue
import threading
import time

from PySide6.QtCore import QObject, QTimer

TIMEOUT_S = 10.0
POLL_MS = 150


class TeamLink(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.inline = False
        self.clock = time.monotonic
        self._jobs = queue.Queue()
        self._answers = queue.Queue()
        self._thread = None
        self._out = None            # (job number, started, callback) of the job running now
        self._n = 0
        self._late = None           # a job that timed out but is still running
        self._poll = QTimer(self)
        self._poll.setInterval(POLL_MS)
        self._poll.timeout.connect(self.collect)

    def busy(self):
        return self._out is not None or self._late is not None

    def run(self, fn, args, done, timeout=TIMEOUT_S):
        """Run fn(*args) in the background; later done(ok, value) runs in the window.
        timeout: seconds before it counts as "not answering" (TIMEOUT_S unless said).
        ok False: value is the reason (the folder could not be reached, or it timed out).
        Returns False (and runs nothing) while another job is still out."""
        if self.busy():
            return False
        if self.inline:
            ok, value = _call(fn, args)
            done(ok, value)
            return True
        self._n += 1
        self._out = (self._n, self.clock(), done, timeout)
        self._jobs.put((self._n, fn, args))
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._work, name="questline-team", daemon=True)
            self._thread.start()
        self._poll.start()
        return True

    def _work(self):
        while True:
            n, fn, args = self._jobs.get()
            if n is None:
                return
            self._answers.put((n,) + _call(fn, args))

    def collect(self):
        """Hand finished answers to the window; give up on a job that takes too long."""
        while True:
            try:
                n, ok, value = self._answers.get_nowait()
            except queue.Empty:
                break
            if n == self._late:         # it gave up on this one already
                self._late = None
                continue
            if self._out is not None and self._out[0] == n:
                done = self._out[2]
                self._out = None
                done(ok, value)
        if self._out is not None and self.clock() - self._out[1] > self._out[3]:
            n, _t, done, _limit = self._out
            self._out, self._late = None, n     # still running: no new job until it ends
            done(False, "The team folder is not answering.")
        if not self.busy():
            self._poll.stop()

    def stop(self):
        self._poll.stop()
        if self._thread is not None and self._thread.is_alive():
            self._jobs.put((None, None, None))     # ends the thread once it is free


def _call(fn, args):
    try:
        return True, fn(*args)
    except OSError as e:
        return False, _reason(e)
    except Exception as e:      # a damaged file in the team folder must not stop Questline
        return False, "Something in the team folder could not be read (%s)." % type(e).__name__


def _reason(e):
    msg = e.strerror or str(e) or "The team folder could not be reached"
    return msg if msg.endswith(".") else msg + "."
