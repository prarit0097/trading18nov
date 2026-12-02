"""Reacquire the two public Gate spot books used in the fixed Round 131 route."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
import gzip
import json
import sys

BASE = "https://download.gatedata.org/spot"
PARTITION = "2025101021"
END_SECONDS = Decimal("1760131804")
DATA = {
    "BTC_USDT": (
        "btc",
        "60ac889f781fcb2844e2e57fdaa2dde54047d5b58e868bd93f4defbb456bf5bf",
        "691e68cecc9f1fbfe476278a801da3054eb8efa7d4b14de56a34d260b5d4663f",
    ),
    "ETH_USDT": (
        "eth",
        "97ef0c1c524f49cfca47232e50ebfcad8d83f8352cac5cf5ac6afe042a34e474",
        "0c539ab0ffe75587d039ba2ff67f3020dfeb2dbfdf192065c8248b59cc336b4b",
    ),
}

def digest(raw):
    return sha256(raw).hexdigest()

def read_public(url, cap, expected):
    req = Request(url, headers={"Accept-Encoding": "identity", "User-Agent": "Mozilla/5.0"})
    with urlopen(req, timeout=40) as response:
        assert response.status == 200
        raw = response.read(cap + 1)
        etag = response.headers.get("ETag")
    assert len(raw) <= cap and digest(raw) == expected
    return raw, {"url": url, "etag": etag, "bytes": len(raw), "sha256": expected}

def collect(output, market):
    short_name, snapshot_sha, full_sha = DATA[market]
    snapshot_source = f"{BASE}/orderbooks_slice/202510/{market}-{PARTITION}.gz"
    snapshot, snapshot_receipt = read_public(snapshot_source, 1_000_000, snapshot_sha)
    (output / f"gate-{short_name}-slice.gz").write_bytes(snapshot)
    delta_source = f"{BASE}/orderbooks/202510/{market}-{PARTITION}.csv.gz"
    raw, delta_receipt = read_public(delta_source, 12_000_000, full_sha)
    selected = []
    with gzip.GzipFile(fileobj=BytesIO(raw)) as stream:
        for n, line in enumerate(stream, 1):
            if Decimal(line.split(b",", 1)[0].decode()) > END_SECONDS:
                break
            selected.append(line)
    slice_raw = gzip.compress(b"".join(selected), mtime=0)
    name = f"gate-issuer-{market}-anchor-to-target.csv.gz"
    (output / name).write_bytes(slice_raw)
    delta_receipt.update(slice_file=name, slice_sha256=digest(slice_raw), target_rows=len(selected),
                         archive_rows_scanned=n, slice_bytes=len(slice_raw))
    (output / f"gate-issuer-{market}-anchor-to-target.json").write_text(
        json.dumps(delta_receipt, indent=2) + "\n", encoding="utf-8"
    )
    return market, snapshot_receipt

if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) == 2 else Path(__file__).resolve().parent
    folder.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(2) as executor:
        snapshot_receipts = dict(executor.map(lambda market: collect(folder, market), DATA))
    (folder / "gate-snapshot-receipts.json").write_text(
        json.dumps(snapshot_receipts, indent=2) + "\n", encoding="utf-8"
    )
