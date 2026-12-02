"""Collect unused AXSUSDT depth between the existing 00:00 and 00:30 files."""
from concurrent.futures import ThreadPoolExecutor
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def main():
    target = Path(__file__).resolve().parent
    filters = [{"channel": ch, "symbols": ["axsusdt"]} for ch in ("depthSnapshot", "depth")]

    def fetch(span):
        offset, size = span
        query = urlencode({"from": "2022-06-01", "offset": offset, "sliceSize": size,
                           "filters": json.dumps(filters, separators=(",", ":"))})
        url = "https://api.tardis.dev/v1/data-feeds/binance-futures?" + query
        request = Request(url, headers={"Accept-Encoding": "gzip"})
        with urlopen(request, timeout=20) as response:
            compressed = response.read(10_000_001)
            assert response.status == 200 and 0 < len(compressed) < 10_000_001
            encoding = response.headers.get("Content-Encoding")
        blob = decompress(compressed) if encoding == "gzip" else compressed
        assert 0 < len(blob) < 40_000_000
        name = f"tardis-axsusdt-20220601-depth{offset:03}-{offset+size-1:03}.jsonl"
        (target / name).write_bytes(blob)
        return {"offset": offset, "minutes": size, "file": name, "url": url,
                "bytes": len(blob), "sha256": sha256(blob).hexdigest()}

    with ThreadPoolExecutor(max_workers=3) as pool:
        samples = list(pool.map(fetch, ((1, 10), (11, 10), (21, 9))))
    payload = (json.dumps(samples, indent=2) + "\n").encode()
    (target / "axs-continuity-00-01-through-00-29.json").write_bytes(payload)
    print(len(samples), sum(item["bytes"] for item in samples), sha256(payload).hexdigest())


if __name__ == "__main__":
    main()
