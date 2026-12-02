import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import timedelta
from pathlib import Path
import importlib.util
import io
import json
import sys
import os

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "round74" / "index4629"
research = os.environ.get("ROUND110_4629_RESEARCH")
collector_path = Path(research) / "round74-index4629" / "collect_index4629.py" if research else BASE / "collect_index4629.py"
spec = importlib.util.spec_from_file_location("previous_collector", collector_path)
collector = importlib.util.module_from_spec(spec)
spec.loader.exec_module(collector)
FIXED_WINDOW = timedelta(hours=2)
collector.END_US = int((collector.START + FIXED_WINDOW).timestamp()) * 1_000_000


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, required=True)
    args = parser.parse_args()
    args.folder.mkdir(parents=True, exist_ok=True)
    if research:
        published = Path(research) / "fmz-native-round74-4629-index-hedge.json"
        earlier = json.loads(published.read_bytes())["historical_tape"]
    else:
        earlier = json.loads((BASE / "fresh" / "archive-quotes-manifest.json").read_bytes())
    manifest = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for symbol, content, receipt in pool.map(collector.quotes, collector.SYMBOLS):
            first_rows = earlier[symbol]["rows"]
            old_slice = b"".join(content.splitlines(keepends=True)[:first_rows + 1])
            assert collector.sha(old_slice) == earlier[symbol]["bounded_slice_sha256"]
            (args.folder / f"{symbol}.csv").write_bytes(content)
            manifest[symbol] = {
                **receipt,
                "round74_prefix_sha256": earlier[symbol]["bounded_slice_sha256"],
                "round74_prefix_quote_rows": first_rows,
            }
            print(symbol, receipt["rows"], receipt["bounded_slice_sha256"], flush=True)
    data = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (args.folder / "archive-quotes-manifest.json").write_bytes(data)
    print("extended manifest", collector.sha(data))


if __name__ == "__main__":
    main()

