
"""Execute the pinned Round 79 PMM host on a different, hash-pinned archive."""
from argparse import ArgumentParser
import asyncio
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

BASE_SHA = "14439fa30e12a334c74e2e04d5f09952ab6ee752f58dcb212a15351a6e4b7d2f"
PINS = {
    "2025-12-01": (
        "d88190d1bad71bcfec8bc70ff67571085bb15f703a7cb4b88d6cf2e84cbe2820",
        "5d566a00b7d4e3a92a1fb5010dd14b89cab409420ef625ed7484b5bcdc810d10",
        "20f5d0b82f74778554ee150b25120a654d8b43d4a43320e76d73f4807adc5d3d",
    ),
    "2026-03-01": (
        "6c6f28d44c8385e1d9e7640a84fe602d9ab31e53952f16bab2e7a89d1efb1243",
        "e9df54cd315671c70c78577fedd7e5c71b46d6eec6e1ac7876aeb876f57cf3e0",
        "7d69d3587e5545710d62feea463b78763b6f5f5f37d52855c059a1ab5deb7a90",
    ),
}


def load(base, date):
    raw = base.read_bytes()
    assert sha256(raw).hexdigest() == BASE_SHA
    src = raw.decode("utf8")
    assert src.count('-trades-2026-02-01.zip') == 1
    archived = src.replace('-trades-2026-02-01.zip',f'-trades-{date}.zip')
    ns = {"__name__":"alt_replay","__file__":str(base)}
    exec(compile(archived,str(base),"exec"),ns)
    ns["DAY"] = int(datetime.fromisoformat(date).replace(tzinfo=timezone.utc).timestamp())
    ns["INPUTS"] = {"ETH":PINS[date]}
    return ns


async def main(args):
    ns = load(args.base,args.date)
    prior = ns["load_prior"](args.prior)
    path = args.market/f"ETHUSDT-trades-{args.date}.zip.CHECKSUM"
    assert path.read_text().split()[0] == PINS[args.date][-1]
    result = await ns["replay"](prior,args.sources,args.market,"ETH")
    result["date"] = args.date
    args.output.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8",newline="\n")
    print(args.date,"fills",len(result["fills"]),"closed partial lots",len(result["matched_fifo_lots"]),
          "net inventory",result["inventory_delta"])


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for k in ("base","prior","sources","market","output"):
        p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--date",choices=tuple(PINS),required=True)
    asyncio.run(main(p.parse_args()))
