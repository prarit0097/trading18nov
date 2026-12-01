"""Stage the hash-pinned sources and public market-only inputs for #5981."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

import yaml

from collect_derive_5981 import main as collect_tape
from verify_multigrid5981 import (
    ARCHIVE_MEMBERS, CONFIG_ARCHIVE, CONFIG_ARCHIVE_HASH, DATA_HASHES, OWN_SOURCES,
    REV, helper, load, sha,
)


RAW = f"https://raw.githubusercontent.com/hummingbot/hummingbot/{REV}/"
OPENAPI = "https://docs.derive.xyz/openapi.json"
FIELDS = {
    "controller_name", "controller_type", "total_amount_quote", "leverage", "position_mode",
    "connector_name", "trading_pair", "max_open_orders", "max_orders_per_batch", "order_frequency",
    "keep_position", "min_spread_between_orders", "min_order_amount_quote", "activation_bounds",
}
GRID_FIELDS = {"grid_id", "start_price", "end_price", "limit_price", "side", "amount_quote_pct", "enabled"}
BARRIER_FIELDS = {
    "open_order_type", "take_profit_order_type", "take_profit", "stop_loss", "time_limit",
    "trailing_stop", "stop_loss_order_type", "time_limit_order_type",
}


def fetch(url):
    req = Request(url, headers={"User-Agent": "public-market-research/1.0"})
    with urlopen(req, timeout=30) as response:
        return response.read()


def keep_fields(values, names):
    return {key: value for key, value in values.items() if key in names}


def write_verified(path, raw, expected):
    assert sha(raw) == expected, path
    path.write_bytes(raw)


def config_inputs(folder):
    with urlopen(CONFIG_ARCHIVE, timeout=30) as response:
        archive = response.read()
    assert sha(archive) == CONFIG_ARCHIVE_HASH
    with ZipFile(BytesIO(archive)) as zipper:
        for name, expected in ARCHIVE_MEMBERS.items():
            # Never read or extract other members of the attachment.
            raw = zipper.read("conf/controllers/" + name)
            assert sha(raw) == expected, name
            values = yaml.safe_load(raw)
            filtered = keep_fields(values, FIELDS)
            filtered["grids"] = [keep_fields(g, GRID_FIELDS) for g in values["grids"]]
            filtered["triple_barrier_config"] = keep_fields(values["triple_barrier_config"], BARRIER_FIELDS)
            target = "public-" + name
            write_verified(folder / target, yaml.safe_dump(filtered, sort_keys=True).encode(), DATA_HASHES[target])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--base", type=Path, required=True)
    args = parser.parse_args()
    folder, base = args.folder, helper(args.base)
    folder.mkdir(parents=True, exist_ok=True)
    source_manifest = {**base.SOURCES, **OWN_SOURCES}

    def stage_source(entry):
        name, (source, digest) = entry
        write_verified(folder / name, fetch(RAW + source), digest)

    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(stage_source, source_manifest.items()))
    write_verified(folder / "derive-openapi.json", fetch(OPENAPI), DATA_HASHES["derive-openapi.json"])
    config_inputs(folder)
    collect_tape(folder)
    for name, expected in DATA_HASHES.items():
        load(folder / name, expected)
    print(f"Staged and verified {len(source_manifest)} pinned source files and {len(DATA_HASHES)} public filters/market inputs")


if __name__ == "__main__":
    main()
