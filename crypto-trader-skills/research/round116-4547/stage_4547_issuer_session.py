"""Stage checksummed future mark, funding and execution archives for the authored June session."""

import csv
import json
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from io import TextIOWrapper
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

DAY = "2022-06-01"
MONTH = DAY[:7]
MARKETS = ("AXSUSDT", "SUSHIUSDT", "KSMUSDT", "ENSUSDT", "PEOPLEUSDT")
BASE = "https://data.binance.vision/data/futures/um/"


def archive_name(symbol, kind):
    directory, interval, day = {
        "mark": ("daily/markPriceKlines", "/1m", DAY),
        "funding": ("monthly/fundingRate", "", MONTH),
        "trades": ("daily/aggTrades", "", DAY),
    }[kind]
    label = {"mark": "1m", "funding": "fundingRate", "trades": "aggTrades"}[kind]
    return f"{directory}/{symbol}{interval}/{symbol}-{label}-{day}.zip"


def fetch(root, symbol, kind):
    output = root / 'round116/ghost-issuer'
    folder = output / symbol
    folder.mkdir(exist_ok=True)
    name = archive_name(symbol, kind)
    url = BASE + name
    body = folder / (kind + "-file.body")
    checksum = folder / (kind + "-checksum.body")
    previous = {
        "AXSUSDT": root / "round112/axs4547-issuer",
        "SUSHIUSDT": root / "round114/sushi4547-issuer",
    }.get(symbol)
    if previous and (previous / body.name).is_file() and not body.is_file():
        body.write_bytes((previous / body.name).read_bytes())
        checksum.write_bytes((previous / checksum.name).read_bytes())
    if not (body.is_file() and checksum.is_file()):
        with urlopen(url + ".CHECKSUM", timeout=15) as response:
            sidecar = response.read(1024)
        with urlopen(url, timeout=30) as response:
            binary = response.read(48 * 1024 * 1024 + 1)
        assert len(binary) <= 48 * 1024 * 1024
        assert sha256(binary).hexdigest() == sidecar.decode("ascii").split()[0]
        body.write_bytes(binary)
        checksum.write_bytes(sidecar)
    digest = sha256(body.read_bytes()).hexdigest()
    expected, checksummed_name = checksum.read_text(encoding="ascii").split()
    assert digest == expected and checksummed_name.strip("*") == name.split("/")[-1]
    with ZipFile(body) as z:
        assert z.testzip() is None and len(z.namelist()) == 1
        with TextIOWrapper(z.open(z.namelist()[0]), encoding="ascii") as rows:
            data = csv.reader(rows)
            first = next(data)
            n = 0
            prior = None
            limits = []
            start = int(datetime.fromisoformat(DAY).replace(tzinfo=timezone.utc).timestamp()) * 1000
            clock_col = 5 if kind=="trades" else 0
            def observe(row):
                nonlocal n, prior
                clock = int(row[clock_col])
                if prior is None:
                    limits.append(clock)
                else:
                    assert prior <= clock
                    if kind=="mark":
                        assert clock-prior==60_000
                n += 1
                prior = clock
                if kind!="funding":
                    assert start<=clock<start+86_400_000
            if first[clock_col].isdigit():
                observe(first)
            for row in data:
                observe(row)
            limits.append(prior)
            assert n > 0
            if kind == "mark":
                assert n==1440 and limits==[start,start+86_400_000-60_000]
    return {"symbol":symbol,"kind":kind,"archive_url":url,"checksum_url":url+".CHECKSUM",
            "sha256":digest,"bytes":body.stat().st_size,"row_count":n,"clock_bounds_ms":limits,
            "archive_member":z.namelist()[0]}


def worker(root, item):
    symbol, kind = item
    try:
        result=fetch(root,symbol,kind)
        print(symbol,kind,result["row_count"],result["bytes"],flush=True)
        return result
    except (OSError, AssertionError, ValueError) as exc:
        print(symbol,kind,type(exc).__name__,str(exc),flush=True)
        return {"symbol":symbol,"kind":kind,"archive_url":BASE+archive_name(symbol,kind),
                "error_type":type(exc).__name__,"error":str(exc)}


def main(root):
    output = root / "round116/ghost-issuer"
    output.mkdir(exist_ok=True, parents=True)
    jobs=[(symbol,kind) for symbol in MARKETS for kind in ("mark","funding","trades")]
    with ThreadPoolExecutor(max_workers=5) as workers:
        receipts=list(workers.map(lambda item: worker(root,item),jobs))
    target=output/"binance-session-receipts.json"
    target.write_text(json.dumps(receipts,indent=2)+"\n",encoding="utf-8",newline="\n")
    assert len(receipts)==15 and not [x for x in receipts if "error" in x], target


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("research_root", type=Path)
    main(parser.parse_args().research_root)
