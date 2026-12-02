"""Open the registered R6 live observer's immutable receipt for authenticated admission."""
import json
from pathlib import Path

import round6_live as live
from ioc_pilot import observed_signal
from pilot_lifecycle import SYMBOLS, require

FOLDER=Path("F:/codex-temp/round6-live-forward-20261203")
SOURCES={"round6_live.py","round6_rules.py","basket_forward.py","basket_replay.py",
         "round6_live-calibration.json","round6-protocol.md","round2_forward.py"}


def unpack(binding, now, directory=FOLDER):
    slot=binding["slot"]
    schedule=json.loads((directory/"schedule.json").read_bytes())
    require(schedule["first"]<=slot<=schedule["last"] and (slot-schedule["first"])%300==0 and
            schedule["slots"]==live.SLOTS and set(schedule["versions"])==SOURCES,"Unregistered live slot")
    for source,expected in schedule["versions"].items():
        require(live.file_hash(live.ROOT/source)==expected,"Published observer differs from registered version")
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
