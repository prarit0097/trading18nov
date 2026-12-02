import hashlib
import runpy
import sys
from pathlib import Path

src, output = map(Path, sys.argv[1:])
expected = {
    "collect_39_market.py": "640610149699f03f5e4a5e0dd678d4efef8a59da9ee732677ee2d1446f608914",
    "verify_39_market.py": "e6a4627c279e07d1af519e1ef78a1200e1c406ce215d2adb2367bc7e60848e3e",
}
changes = {
    "collect_39_market.py": [
        ("('2019-05-01','2019-07-01','2019-08-01','2021-10-01')", "('2021-06-01','2021-12-01')"),
        ("'gemini':['ETHBTC']", "'kraken':['ETH/XBT'],'bitfinex':['ETHBTC']"),
        ("url=f'https", "encoded=symbol.replace('/', '%2F')\n url=f'https"),
        ("/{symbol}.csv.gz", "/{encoded}.csv.gz"),
        ("-{symbol}-quotes.csv.gz", "-{encoded}-quotes.csv.gz"),
        ("with p.open('wb') as file:\n    for block in response.iter_content(262144):file.write(block)",
         "with p.with_suffix('.part').open('wb') as file:\n    for block in response.iter_content(262144):\n     file.write(block)\n     if file.tell()>40_000_000: raise OSError('quote archive exceeds bounded size')\n   p.with_suffix('.part').replace(p)"),
    ],
    "verify_39_market.py": [
        ("'gemini':'ETHBTC'", "'kraken':'ETH/XBT','bitfinex':'ETHBTC'"),
    ]
}
for name, updates in changes.items():
    input_file = src / name
    digest = hashlib.sha256(input_file.read_bytes()).hexdigest()
    assert digest == expected[name], (name, digest)
    print(name, digest, flush=True)
    script = input_file.read_text(encoding="utf-8-sig")
    for old, new in updates:
        assert old in script, old
        script = script.replace(old, new)
    modified = output / name
    modified.write_text(script, encoding="utf-8", newline="\n")
    sys.argv = [str(modified), str(output)]
    runpy.run_path(str(modified), run_name="__main__")
