"""Run the separately preregistered February Hedge #5994 volatility sample."""

import argparse
from decimal import Decimal
import json
import logging
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root.parent))
from replay_hedge5994 import replay  # noqa: E402
import verify_round100_hedge5994 as independent  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--round66", required=True, type=Path)
    parser.add_argument("--data", default=root, type=Path)
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    sys.path.insert(0, str(args.round66))
    import verify_hedge5994 as native

    env, _, _ = native.runtime(args.round66)
    rules = native.venue_rules(args.round66)
    rules = rules | {
        "min_notional": "100",
        "min_notional_dated_witness": "https://www.binance.com/en/support/announcement/detail/10999fd17dc045de801c0c78ab29e6fc",
    }
    record = replay(native, env, args.data, "2026-02-01", rules)
    output = {"rules_witness": rules, "pinned_commit": native.COMMIT, "replays": [record]}
    (args.data / "source-replay.json").write_text(
        json.dumps(output, indent=2, default=str) + "\n", encoding="utf-8", newline="\n"
    )
    independent.NOTIONAL = Decimal(rules["min_notional"])
    verification = independent.validate_session(args.data, json.loads(json.dumps(record, default=str)))
    (args.data / "independent-replay.json").write_text(json.dumps(verification, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(verification, record["censored"], flush=True)


if __name__ == "__main__":
    main()

