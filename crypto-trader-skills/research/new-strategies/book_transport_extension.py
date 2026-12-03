"""Collect the pre-registered final 8 clock windows using the unchanged native recorder."""
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
import time

START = datetime(2026, 12, 3, 1, 31, tzinfo=timezone.utc).timestamp()
END = datetime(2026, 12, 3, 2, 12, tzinfo=timezone.utc).timestamp()
DESTINATION = Path("F:/Trade-research-scratch/triad-forward/book_transport_extension")

if __name__ == "__main__":
    DESTINATION.mkdir(exist_ok=True, parents=True)
    # Exclusive creation prevents launching a second native tape for the same clock series.
    with (DESTINATION / "registration.txt").open("x", encoding="utf8") as f:
        print(START, END, time.time(), file=f)
    while time.time() < START:
        time.sleep(min(30, max(0, START - time.time())))
    duration = int(END - time.time())
    if duration > 0:
        node = shutil.which("node")
        if not node:
            raise RuntimeError("Node unavailable")
        subprocess.run([node, str(Path(__file__).with_name("passive_microtape.mjs")),
                        str(DESTINATION), str(duration), "64"], check=True)
