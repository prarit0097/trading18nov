"""Compare prior complete official daily archives with timestamped REST observations."""
import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal as D
from hashlib import sha256
import io
import json
from pathlib import Path
from statistics import mean
from zipfile import ZipFile

from round6_inputs import BASE, get
from round6_live import PATHS, ROOT, SYMBOLS, decode, save, source

DAY = "2026-12-01"
START = 1796126400   # 12:00 UTC, before the prospective observations


def archive(pair, kind, local):
    if kind == "kline":
        suffix=f"klines/{pair}/5m/{pair}-5m-{DAY}.zip"
    else:
        suffix=f"metrics/{pair}/{pair}-metrics-{DAY}.zip"
    url=f"{BASE}/daily/{suffix}"
    buf=get(url)
    checksum=get(url+".CHECKSUM").split()[0].decode()
    if sha256(buf).hexdigest()!=checksum:
        raise ValueError("Publisher checksum mismatch")
    (local/suffix.split("/")[-1]).write_bytes(buf)
    with ZipFile(io.BytesIO(buf)) as z:
        rows=list(csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]),encoding="utf8")))
    return rows,dict(url=url,checksum_sha256=checksum)


def run(local):
    local.mkdir(parents=True,exist_ok=True)
    out={}
    for s in SYMBOLS:
        metrics,metric_receipt=archive(s+"T","metric",local)
        klines,kline_receipt=archive(s+"T","kline",local)
        daily={int(datetime.fromisoformat(r["create_time"]).replace(tzinfo=timezone.utc).timestamp()):r for r in metrics}
        ks={int(r["open_time"])//1000:r for r in klines}
        times=list(range(START,START+2100,300))
        checks={}
        for kind in PATHS:
            payload=source(kind,s,START-300,9)
            save(local/f"{s}-{kind}.json",payload)
            rows=decode(kind,s,payload,START-300,9)
            if kind=="kline":
                cols=dict(close="close",volume="volume",buy="taker_buy_volume")
                matches=sum(all(rows[t][a]==float(ks[t][b]) for a,b in cols.items()) for t in times)
                checks[kind]=dict(exact=matches,body_sha256=payload["body_sha256"])
                continue
            field={"oi":"sum_open_interest","top":"sum_toptrader_long_short_ratio","crowd":"count_long_short_ratio"}[kind]
            def diffs(shift):
                return [abs(rows[t+shift][kind]-float(daily[t][field]))/float(daily[t][field]) for t in times]
            errors={str(shift):mean(diffs(shift)) for shift in (-300,0,300)}
            checks[kind]=dict(exact=sum(e==0 for e in diffs(0)),max_relative_error=max(diffs(0)),
                              mean_relative_errors_by_rest_offset_seconds=errors,
                              body_sha256=payload["body_sha256"],same_stamp_best=errors["0"]<min(errors["-300"],errors["300"]))
        implied=[float(D(daily[t]["sum_open_interest_value"])/D(daily[t]["sum_open_interest"])/D(ks[t]["close"])) for t in times]
        out[s]=dict(checks=checks,metric_archive=metric_receipt,kline_archive=kline_receipt,
                    oi_value_per_base_relative_to_close_range=[min(implied),max(implied)])
    ok=all(item["checks"]["kline"]["exact"]==7 and item["checks"]["oi"]["exact"]==7 and
           all(item["checks"][k]["same_stamp_best"] and item["checks"][k]["max_relative_error"]<=.001 for k in ("top","crowd"))
           and all(.98<v<1.02 for v in item["oi_value_per_base_relative_to_close_range"]) for item in out.values())
    return dict(alignment_verified=ok,sample_first_utc="2026-12-01T12:00:00+00:00",
                sample_last_utc="2026-12-01T12:30:00+00:00", stamps_per_market=7,markets=out,
                archive_metric_semantics="Empirical UTC snapshot label. Publisher does not certify interval aggregation boundaries or release latency.",
                price_volume_semantics="Kline start label. Base volume and taker-buy base volume use the underlying coin.")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("directory",type=Path)
    args=p.parse_args()
    result=run(args.directory)
    save(ROOT/"round6_live-calibration.json",result)
    print(json.dumps({s:r["checks"] for s,r in result["markets"].items()},indent=2))
    print("Alignment verified",result["alignment_verified"])
