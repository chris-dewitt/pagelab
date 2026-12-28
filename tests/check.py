"""Black-box checks. No production policy code is imported."""
import csv
from collections import deque
from functools import lru_cache
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

EXE = Path(sys.argv.pop(1)).resolve()
ROOT = Path(__file__).resolve().parents[1]


def oracle(trace, capacity):
    """Minimize faults over every legal choice of victim, for tiny inputs."""
    @lru_cache(None)
    def cost(i, resident):
        if i == len(trace):
            return 0
        p = trace[i]
        if p in resident:
            return cost(i + 1, resident)
        if len(resident) < capacity:
            return 1 + cost(i + 1, resident | {p})
        return 1 + min(cost(i + 1, (resident - {q}) | {p}) for q in resident)

    return cost(0, frozenset())


def online(trace, capacity, policy):
    queue = deque()
    marked = set()
    for page in trace:
        miss = page not in queue
        victim = None
        if miss:
            if len(queue) == capacity:
                if policy == "CLOCK":
                    while queue[0] in marked:
                        marked.remove(queue[0])
                        queue.rotate(-1)
                victim = queue.popleft()
            queue.append(page)
        elif policy == "LRU":
            queue.remove(page)
            queue.append(page)
        if policy == "CLOCK":
            marked.add(page)
        yield miss, victim


class TestSimulator(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test trace.txt"

    def call(self, *args, ok=True):
        run = subprocess.run([EXE, self.path, *map(str, args)], capture_output=True,
                             text=True, timeout=10)
        if not ok:
            self.assertNotEqual(run.returncode, 0)
            self.assertEqual(run.stdout, "")
            self.assertIn("pagelab:", run.stderr)
            return
        self.assertEqual(run.returncode, 0, run.stderr)
        return list(csv.DictReader(run.stdout.splitlines()))

    def test_anomaly(self):
        self.path = ROOT / "traces/anomaly.txt"
        for capacity, expected in [(3, 9), (4, 10)]:
            rows = {r["policy"]: r for r in self.call(capacity)}
            self.assertEqual(int(rows["FIFO"]["faults"]), expected)
            for row in rows.values():
                self.assertEqual(int(row["hits"]) + int(row["faults"]), 12)
                self.assertEqual(int(row["evictions"]), int(row["faults"]) - capacity)

    def test_bad_inputs(self):
        self.call(3, ok=False)
        for text in ("", "  ", "-1", "1 2x", "4294967296", "3.0", "1 " * 1000001):
            self.path.write_text(text)
            self.call(3, ok=False)
        self.path.write_text("1")
        for args in [(), (0,), (257,), ("3a",), (2, "--unknown")]:
            self.call(*args, ok=False)

    def test_reference_models(self):
        rng = random.Random(2026)
        traces = [[0], [0, 4294967295, 0], [1] * 6, [1, 2, 3, 4, 2, 5, 6, 2]]
        traces += [[rng.randrange(6) for _ in range(12)] for _ in range(12)]
        for trace in traces:
            self.path.write_text(" ".join(map(str, trace)))
            for k in range(1, 5):
                with self.subTest(trace=trace, frames=k):
                    events = self.call(k, "--steps")
                    self.assertEqual(len(events), 4 * len(trace))
                    for name in ("FIFO", "LRU", "CLOCK", "OPT"):
                        rows = [r for r in events if r["policy"] == name]
                        self.assertEqual([int(r["page"]) for r in rows], trace)
                        slots = [None] * k
                        actual = []
                        for i, (r, p) in enumerate(zip(rows, trace), 1):
                            slot = int(r["slot"])
                            self.assertTrue(0 <= slot < k)
                            self.assertEqual(int(r["step"]), i)
                            miss = bool(int(r["fault"]))
                            self.assertEqual(miss, p not in slots)
                            if not miss:
                                self.assertEqual(slots[slot], p)
                            elif None in slots:
                                self.assertIsNone(slots[slot])
                            old = int(r["evicted"]) if r["evicted"] else None
                            self.assertEqual(old, slots[slot] if miss else None)
                            slots[slot] = p
                            actual.append((miss, old))
                        if name == "OPT":
                            self.assertEqual(sum(m for m, _ in actual), oracle(trace, k))
                        else:
                            self.assertEqual(actual, list(online(trace, k, name)))


if __name__ == "__main__":
    unittest.main()
