import argparse
import concurrent.futures
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = "https://candledata.fxcorporate.com"
DOC = "https://github.com/fxcm/MarketData/blob/master/README.md"
CASES = {
    "documented_eurusd_control": f"{BASE}/H1/EURUSD/2020/1.csv.gz",
    "dated_eurusd_control": f"{BASE}/H1/EURUSD/2023/46.csv.gz",
    "usoil_daily_2023": f"{BASE}/D1/USOil/2023.csv.gz",
    **{
        f"usoil_h1_w{week}": f"{BASE}/H1/USOil/2023/{week}.csv.gz"
        for week in (32, 33, 34, 35, 36, 37, 45, 46)
    },
}


def probe(root, item):
    name, url = item
    record = {"name": name, "url": url}
    try:
        try:
            response = urlopen(Request(url, headers={"User-Agent": "Historical candle research"}), timeout=15)
        except HTTPError as error:
            response = error
        with response:
            raw = response.read(1_500_001)
            assert len(raw) <= 1_500_000, name
            record.update(http=response.code, final_url=response.url, bytes=len(raw),
                          sha256=hashlib.sha256(raw).hexdigest())
    except OSError as error:
        return record | {"error": type(error).__name__}
    if raw.startswith(bytes.fromhex("1f8b")):
        path = root / (name + ".gz")
        path.write_bytes(raw)
        payload = gzip.decompress(raw)
        reader = csv.reader(io.StringIO(payload.decode("utf-8-sig")))
        fields = next(reader)
        rows = list(reader)
        record.update(gzip_csv=True, head=fields, rows=len(rows))
        if rows:
            record.update(first=rows[0][0], last=rows[-1][0])
    else:
        record.update(gzip_csv=False)
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("scratch", type=Path)
    args = parser.parse_args()
    args.scratch.mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as workers:
        records = list(workers.map(lambda item: probe(args.scratch, item), CASES.items()))
    report = {
        "publisher": DOC,
        "scope": "FXCM public CandleData sample file checks for the original 2023 USOIL windows. "
                 "An unavailable URL does not establish that FXCM has no historical data or was the FMZ source.",
        "records": records,
        "results": [],
    }
    markets = [r for r in records if r["name"].startswith("usoil_")]
    controls = [r for r in records if r["name"].endswith("_control")]
    report["candidate_candle_series"] = [r["name"] for r in markets if r.get("gzip_csv")]
    if not report["candidate_candle_series"]:
        statuses = "/".join(str(r.get("http", r.get("error"))) for r in controls)
        report["coverage"] = [
            [i, "Pending · FXCM public sample exposes no dated USOil price file",
             f"Checked eight H1 weekly URLs and the 2023 daily URL for the exchange's USOil spelling. "
             f"No candidate gzip candle series was recovered; two documented EURUSD-format controls gave {statuses}. "
             "FMZ provider binding, causal reference prices and original fills remain unresolved."]
            for i in (1013, 2248)
        ]
    out = args.scratch / "round112-fxcm-usoil-samples.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print([(r["name"], r.get("http", r.get("error")), r.get("rows")) for r in records])
    print(hashlib.sha256(out.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()

