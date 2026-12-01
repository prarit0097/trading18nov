"""Scale publisher inventory while keeping the sealed #5994 replay engine intact."""

import argparse
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
import importlib.util
import json
import logging
from pathlib import Path
import sys

BASE_REPLAY = "08841c909977f12d072d77db6500764cc8d2d71f0bf642143f707b0e8c2ad06e"
BASE_CHECK = "901c0297bc23cba619e8ace8f133cfe05fca9e143c7a247b6d380e3c91c681f0"
PRE_REGISTRATION = "d151348ad11b8249ad06669a13fb32e9550e215db4d5d44791daaf70597eabb3"
SCALES = (2, 3)


def checked(path, digest):
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == digest
    return raw


def load_base(path):
    checked(path, BASE_REPLAY)
    spec = importlib.util.spec_from_file_location("hedge_base_replay", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_checker(path):
    source = checked(path, BASE_CHECK).decode("utf-8")
    substitutions = {
        "position, anchor = D(-1), None": 'position, anchor = D(record["initial_perpetual_position_btc"]), None',
        'target = -(mids["kucoin"] + mids["binance"] / 2) / perp':
            'target = -(mids["kucoin"] + mids["binance"] / 2) * D(record["inventory_factor"]) / perp',
        "total_position = prior[-1] if prior else D(-1)":
            'total_position = prior[-1] if prior else D(record["initial_perpetual_position_btc"])',
    }
    for old, new in substitutions.items():
        assert source.count(old) == 1
        source = source.replace(old, new)
    local_namespace = {"__name__": "hedge_scaled_independent_checker", "__file__": str(path)}
    exec(compile(source, str(path), "exec"), local_namespace)
    return local_namespace["validate_session"]


def replay_all(baseline, native, data, rt66):
    base_seed, base_collateral = baseline.SEED, baseline.COLLATERAL
    base_make = baseline.make_strategy

    def scaled_make(engine, env, start, tick, step):
        scaled_seed, scaled_collateral = baseline.SEED, baseline.COLLATERAL
        try:
            baseline.SEED, baseline.COLLATERAL = base_seed, base_collateral
            markets, strategy = base_make(engine, env, start, tick, step)
        finally:
            baseline.SEED, baseline.COLLATERAL = scaled_seed, scaled_collateral

        factor = scaled_seed / base_seed
        for market in markets.values():
            market.balances.update({asset: value * factor for asset, value in market.balances.items()})
        perp = markets["binance_perpetual"]
        perp.account_positions[baseline.PAIR].update_position(amount=scaled_seed)
        assert perp.get_balance("USDT") == scaled_collateral
        assert markets["kucoin"].get_balance("BTC") == factor
        assert markets["binance"].get_balance("BTC") == factor * Decimal(".5")
        return markets, strategy

    baseline.make_strategy = scaled_make
    cached_data = lru_cache(maxsize=1)(baseline.make_data)
    baseline.make_data = lambda room, date, clocks: cached_data(room, date, tuple(clocks))
    unscaled_replay = baseline.replay

    def run_date(date, factor):
        # Change starting quantities and collateral only. The sealed engine prices all orders.
        baseline.SEED = base_seed * factor
        baseline.COLLATERAL = base_collateral * factor
        record = unscaled_replay(native, env, data, date, rules)
        record.update(inventory_factor=factor, initial_perpetual_position_btc=str(baseline.SEED),
                      initial_collateral_usdt=str(baseline.COLLATERAL))
        print(date, factor, len(record["modeled_fills"]), len(record["closed_adjustments"]), record["censored"], flush=True)
        return record

    env, _, _ = native.runtime(rt66)
    rules = native.venue_rules(rt66)
    records = []
    for day in baseline.DATES:
        records.extend(run_date(day, factor) for factor in SCALES)
    return {"rules_witness": rules, "pinned_commit": native.COMMIT, "cases": records}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--round100",type=Path,required=True)
    parser.add_argument("--round66",type=Path,required=True)
    parser.add_argument("--data",type=Path,required=True)
    parser.add_argument("--output",type=Path,default=Path(__file__).resolve().parent)
    parser.add_argument("--verify-only",action="store_true")
    args=parser.parse_args()
    logging.disable(logging.CRITICAL)
    checked(args.output/"preregistration.md",PRE_REGISTRATION)
    payload = args.output/"scaled-source-replay.json"
    if not args.verify_only:
        sys.path.insert(0,str(args.round66))
        import verify_hedge5994 as native
        baseline = load_base(args.round100/"replay_hedge5994.py")
        receipt = replay_all(baseline,native,args.data,args.round66)
        payload.write_text(json.dumps(receipt,default=str,indent=2)+"\n",encoding="utf-8",newline="\n")
    else:
        receipt = json.loads(payload.read_bytes())
        verifier = load_checker(args.round100/"verify_round100_hedge5994.py")
        validated=[]
        for row in receipt["cases"]:
            outcome = verifier(args.data,row)
            outcome["inventory_factor"] = row["inventory_factor"]
            validated.append(outcome)
            print(outcome,flush=True)
        (args.output/"scaled-independent-replay.json").write_text(
            json.dumps(validated,indent=2)+"\n",encoding="utf-8",newline="\n"
        )


if __name__ == "__main__":
    main()

