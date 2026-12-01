
"""Run the original-spread PMM control on the preselected 2020 stress date."""
from argparse import ArgumentParser
import asyncio
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

DATE = "2020-12-01"
PINS = {
    "BTC": (
        "d832a2b75b051dd0e0e99eff820caea48f4c280bb0529026fa73fc3376ad4db8",
        "54dd710fd851ff140ecde35ad6b6b078a2547fa40591c9f2e706be477e0fc55e",
        "f4e20d6b2f12c74a707e5d964596cfebb596251b341dba14faf82e7ccdb2763b",
    ),
    "ETH": (
        "e5f705897f13e4d7957e06a91e58b59655f1d0391a76a7f18310ac21f0eaa3cb",
        "0b12b0cedf046a244fa5b399df087d85c367981ef6a45bc11fd65ce0ca56d57b",
        "c8e85716718e72fd81a2d4813710ef66b2e6ea92b6a914cac202107405fb8187",
    ),
}


async def main(args):
    spec = spec_from_file_location("previous_host",args.adapter)
    adapter = module_from_spec(spec)
    spec.loader.exec_module(adapter)
    adapter.PINS[DATE] = PINS[args.asset]
    ns = adapter.load(args.base,DATE)
    ns["INPUTS"] = PINS
    prior = ns["load_prior"](args.prior)
    archive = f"{args.asset}USDT-trades-{DATE}.zip.CHECKSUM"
    assert (args.market/archive).read_text().split()[0]==PINS[args.asset][-1]
    result = await ns["replay"](prior,args.sources,args.market,args.asset)
    result["date"] = DATE
    args.output.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8",newline="\n")
    print(args.asset,"fills",len(result["fills"]),"matched lots",len(result["matched_fifo_lots"]),
          "net inventory",result["inventory_delta"])


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    for key in ("adapter","base","prior","sources","market","output"):
        p.add_argument("--"+key,type=Path,required=True)
    p.add_argument("--asset",choices=tuple(PINS),required=True)
    asyncio.run(main(p.parse_args()))
