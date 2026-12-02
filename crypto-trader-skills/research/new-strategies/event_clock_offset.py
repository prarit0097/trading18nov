"""Measure per-request clock offset bounds for the public Bybit HTTP time service."""
import argparse
from http.client import HTTPSConnection
import json
from pathlib import Path
import time


def sample():
    rows = []
    conn = HTTPSConnection("api.bybit.com",timeout=7)
    try:
        for _ in range(8):
            start = time.time_ns()
            monotonic = time.monotonic_ns()
            conn.request("GET", "/v5/market/time", headers={"Cache-Control":"no-cache"})
            response = conn.getresponse()
            raw = response.read()
            end = time.time_ns()
            if response.status != 200:
                raise RuntimeError(f"Time service returned HTTP {response.status}")
            data = json.loads(raw)
            server = int(data["result"]["timeNano"])
            if data.get("retCode") != 0 or (rows and server <= rows[-1]["server_ns"]):
                raise ValueError("Server time did not advance")
            if abs(end-start-(time.monotonic_ns()-monotonic)) > 5_000_000:
                raise ValueError("Local wall clock changed during sampling")
            rows.append(dict(start_ns=start,end_ns=end,server_ns=server,
                             lower_ms=(server-end)/1e6,upper_ms=(server-start)/1e6))
            time.sleep(.15)
    finally:
        conn.close()
    return dict(source="https://api.bybit.com/v5/market/time",samples=rows,
                lower_ms=max(r["lower_ms"] for r in rows),upper_ms=min(r["upper_ms"] for r in rows),
                definition="Server clock minus local wall clock; common interval assumes stable offset "
                           "and responses generated between start and end. REST is distinct from the WebSocket publisher.")


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    result=sample()
    result["consistent"]=result["lower_ms"]<=result["upper_ms"]
    args.output.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    print(result["lower_ms"],result["upper_ms"])
