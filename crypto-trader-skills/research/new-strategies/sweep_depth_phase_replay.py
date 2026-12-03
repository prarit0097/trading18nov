"""Score only the preregistered native depth cadence replication windows."""
from argparse import ArgumentParser
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import gzip
import json

from aligned_pair_checks import provider_bounds
from sweep_depth_operational_room import ROOT, F, replay_segments, read

PROTOCOL = ROOT / "sweep_depth_phase_protocol.md"
REGISTRATION = ROOT / "sweep_depth_phase_registration.json"


def run(count):
    launch = read(F / "source.json")
    reg = read(REGISTRATION)
    match = REGISTRATION.read_bytes() == (F / "quote-phase-registration.json").read_bytes()
    assert match
    raw = PROTOCOL.read_bytes()
    normalized = raw.replace(b"\r\n", b"\n")
    assert reg["protocol_raw_sha256"] == "f821f364cab844426a1230d5ed6d7b882adcdd3a08378254ea0af1d039ba0732"
    assert sha256(normalized).hexdigest() == (
        "f0249f47e64a128b6580265ffa5f823a2c5aa3df6b93eb1eba2c711e0de0f0db"
    )
    start = int(datetime(2026, 12, 3, 19, 25, tzinfo=timezone.utc).timestamp())
    assert reg["windows"] == [[start, start + 60], [start + 180, start + 240]]
    reference = launch["reference"]
    _, upper = provider_bounds(reg["probe"], reference, start, True)
    assert reg["registered"][0] <= reg["probe"]["begin"][0] <= reg["probe"]["finish"][0] <= reg["saved"][0]
    assert all(abs(x[0]-reference[0]-x[1]+reference[1]) < 10**7 for x in (reg["registered"], reg["saved"]))
    assert reg["saved"][0] / 1e9 + float(upper) / 1000 < start
    segments = [(a, a, b, [reg["probe"]]) for a, b in reg["windows"][:count]]
    data = replay_segments(segments, (segments[-1][2] + 4) * 1000)
    data["phase_registration_sha256"] = sha256(REGISTRATION.read_bytes()).hexdigest()
    for start_text, report in data["windows"].items():
        tally = {key: Counter(scheduled=0, calibrated=0, flexible=0, fixed=0)
                 for key in ("phase_3_4", "phase_0_1_2")}
        rows = {r["second"]: r for r in report["snapshots"]}
        start_second = int(start_text)
        for second in range(start_second, start_second + 60):
            period = "phase_3_4" if second % 5 >= 3 else "phase_0_1_2"
            tally[period]["scheduled"] += 1
            if second in rows:
                row = rows[second]
                tally[period]["calibrated"] += 1
                tally[period]["flexible"] += row["any_roster"]
                tally[period]["fixed"] += row["fixed"]
        assert tally["phase_3_4"]["scheduled"] == 24 and tally["phase_0_1_2"]["scheduled"] == 36
        report["phase_comparison"] = tally
    return data


if __name__ == "__main__":
    cli = ArgumentParser()
    cli.add_argument("--windows", type=int, choices=(1, 2), default=2)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    data = run(args.windows)
    out = ROOT / f"sweep_depth_phase_result_{args.windows}.json.gz"
    if args.write:
        text = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
        out.write_bytes(gzip.compress(text, mtime=0))
    assert json.loads(gzip.decompress(out.read_bytes())) == data
    for slot, report in data["windows"].items():
        print(slot, report["phase_comparison"])
