"""Time end-to-end CLI runs on a deterministic mixed-locality trace."""
from pathlib import Path
import platform
import random
import statistics
import subprocess
import sys
import tempfile
import time


def main():
    exe = Path(sys.argv[1]).resolve()
    rng = random.Random(42)
    print(platform.platform(), platform.processor(), "Python", platform.python_version())
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "mixed.txt"
        path.write_text(" ".join(str(rng.randrange(16 if rng.random() < 0.9 else 256))
                                 for _ in range(100_000)))
        command = [exe, path, "32"]
        first = subprocess.check_output(command, text=True)
        print(first.strip())
        times = []
        for _ in range(5):
            start = time.perf_counter()
            result = subprocess.check_output(command, text=True)
            times.append((time.perf_counter() - start) * 1000)
            if result != first:
                raise RuntimeError("simulation results changed between runs")
        print("CLI milliseconds", [round(t, 2) for t in times])
        print("median ms", round(statistics.median(times), 2))


if __name__ == "__main__":
    main()
