"""Run the two finite, pre-registered public positioning observers in UTC order."""
from hashlib import sha256
import json

from pilot_lifecycle import exclusive
from round6_enrollment import SCRATCH, WINDOWS, registered_directory
import round6_live as live


def sessions():
    for label in ("london","newyork"):
        source=live.ROOT/f"positioning_session_{label}.json"
        raw=source.read_bytes()
        first=json.loads(raw)["first"]
        matches=[item for item in WINDOWS if item[0]==first]
        if len(matches)!=1 or sha256(raw).hexdigest()!=matches[0][2]:
            raise ValueError("Unregistered session")
        yield first,matches[0][1],raw


def main():
    SCRATCH.mkdir(exist_ok=True,parents=True)
    with exclusive(SCRATCH/"registered-positioning-session-observer"):
        for first,folder,raw in sessions():
            folder.mkdir(exist_ok=True,parents=True)
            schedule=folder/"schedule.json"
            if not schedule.exists():
                with schedule.open("xb") as file:
                    file.write(raw)
            if registered_directory(first)!=folder:
                raise ValueError("Session source identity mismatch")
            live.run(folder)


if __name__=="__main__":
    main()
