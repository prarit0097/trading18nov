"""Open the registered R6 live observer's immutable receipt for authenticated admission."""
from hashlib import sha256
import json
from pathlib import Path

import round6_live as live
from ioc_pilot import observed_signal
from pilot_lifecycle import SYMBOLS, require

SCRATCH = Path("F:/codex-temp")
# Each entry binds the first clock and exact pre-observation manifest. The
# intervening public-only window has no account admission.
WINDOWS = (
    (1796243400, SCRATCH / "round6-live-forward-20261203",
     "3c91294f97de3938f3389baa90cf2904cb289444e05fbc4f0ddd3b0884af7b2a"),
    (1796264100, SCRATCH / "round6-registered-20261203T0215Z",
     "417af157b8176a0a91267982c6e8f0f0362543f25d48a61281584971ed89cdc7"),
    (1796284500, SCRATCH / "round6-session-london-20261203",
     "9d07c40152aff8a96b2b6e7d1732fefe1f0f4b40de5cad91a075e6618dffdb04"),
    (1796307900, SCRATCH / "round6-session-newyork-20261203",
     "41abaf800216ac8dd547cfd1871d43091fcd82cc0c2f00648dccba15931a47f9"),
)
SOURCES={"round6_live.py","round6_rules.py","basket_forward.py","basket_replay.py",
         "round6_live-calibration.json","round6-protocol.md","round2_forward.py"}


def registered_directory(slot):
    require(type(slot) is int and slot % 300 == 0, "Invalid live clock")
    matches = [window for window in WINDOWS if window[0] <= slot < window[0] + 300 * live.SLOTS]
    require(len(matches) == 1, "No unique account study for clock")
    first, directory, expected_hash = matches[0]
    raw = (directory / "schedule.json").read_bytes()
    require(sha256(raw).hexdigest() == expected_hash, "Changed registered schedule")
    schedule = json.loads(raw)
    require(schedule["first"] == first and schedule["last"] == first + 300 * (live.SLOTS - 1)
            and schedule["created_at"] < first - 25 and schedule["slots"] == live.SLOTS
            and set(schedule["versions"]) == SOURCES, "Unregistered live schedule")
    for source,expected in schedule["versions"].items():
        require(live.file_hash(live.ROOT/source)==expected,"Published observer differs from registered version")
    return directory


def unpack(binding, now):
    slot=binding["slot"]
    require(type(slot) is int and slot <= now < slot + 60, "Decision outside its registered minute")
    directory = registered_directory(slot)
    data=json.loads((directory/(str(slot)+".json")).read_bytes())
    features,bars=observed_signal(data,binding,now)
    for s in SYMBOLS:
        book=data["books"][s]
        require(all(live.valid(r) for r in bars[s]) and book["fresh"] is True and
                slot<=book["received_at"]<=data["observed_at"] and
                book["exchange_at"]<=book["received_at"] and
                0<=data["observed_at"]-book["exchange_at"]<=3 and 0<=data["observed_at"]-book["received_at"]<=3,
                "Causal decision book unavailable")
    return dict(slot=slot,features=features,bars=bars,sides=data["findings"][binding["family"]]["sides"],
                books=data["books"],received=data["observed_at"],digest=data["market_input_sha256"])
