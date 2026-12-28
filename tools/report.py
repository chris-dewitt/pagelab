"""Build a self-contained HTML replay from the simulator's CSV events."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import tempfile


def replay(exe, trace, capacity):
    output = subprocess.check_output(
        [exe, trace, str(capacity), "--steps"], text=True, timeout=30
    )
    events = {}
    for row in csv.DictReader(output.splitlines()):
        events.setdefault(row["policy"], []).append([
            int(row["page"]), int(row["slot"]), int(row["fault"]),
            int(row["evicted"]) if row["evicted"] else None,
        ])
    return events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args()
    with args.trace.open("rb") as f:
        raw = f.read(4097)
    if len(raw) > 4096 or not 1 <= len(raw.split()) <= 64:
        parser.error("use 1 to 64 references and at most 4096 bytes for the visual replay")
    with tempfile.TemporaryDirectory() as folder:
        trace = Path(folder) / "trace.txt"
        trace.write_bytes(raw)
        data = {k: replay(args.exe.resolve(), trace, k) for k in range(1, 9)}
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    out = Path("out/pagelab.html")
    out.parent.mkdir(exist_ok=True)
    payload = json.dumps(data, separators=(",", ":")).replace("<", r"\u003c")
    out.write_text(template.replace("__EVENTS__", payload), encoding="utf-8")
    print(out.resolve())


if __name__ == "__main__":
    main()
