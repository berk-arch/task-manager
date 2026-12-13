"""The quiet test runner (v0.23.11): only failures and one summary line.

    python tests/run.py                  all tests
    python tests/run.py --only v0_23_5   only tests/test_v0_23_5*.py (while building a version)
    python tests/run.py --slow 15        also list the 15 slowest tests

The usual  python -m unittest discover -s tests  still works the same.
"""
import argparse
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import base     # noqa: E402  (Qt offscreen, fonts, paths: before any test file loads)


class TimedResult(unittest.TextTestResult):
    def startTest(self, test):
        self._t0 = time.perf_counter()
        super().startTest(test)

    def stopTest(self, test):
        self.times.append((time.perf_counter() - self._t0, test.id()))
        super().stopTest(test)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run Questline's tests quietly.")
    ap.add_argument("--only", default="", help="only test files whose name contains this")
    ap.add_argument("--slow", type=int, default=0, help="list the N slowest tests")
    args = ap.parse_args(argv)
    pattern = "test_*%s*.py" % args.only if args.only else "test_*.py"
    suite = unittest.defaultTestLoader.discover(base.HERE, pattern=pattern, top_level_dir=base.HERE)
    TimedResult.times = []
    with open(os.devnull, "w") as quiet:
        runner = unittest.TextTestRunner(stream=quiet, verbosity=0, resultclass=TimedResult)
        t0 = time.perf_counter()
        res = runner.run(suite)
        took = time.perf_counter() - t0
    for kind, items in (("FAIL", res.failures), ("ERROR", res.errors)):
        for test, trace in items:
            print("%s: %s\n%s" % (kind, test.id(), trace))
    if args.slow:
        for s, name in sorted(TimedResult.times, reverse=True)[:args.slow]:
            print("%6.2f s  %s" % (s, name))
    bad = len(res.failures) + len(res.errors)
    print("%s: %d tests in %.0f s%s" % ("OK" if not bad else "FAILED", res.testsRun, took,
                                        "" if not bad else ", %d failed" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
