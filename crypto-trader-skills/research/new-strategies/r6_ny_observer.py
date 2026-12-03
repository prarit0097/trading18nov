"""Run only the pre-enrolled public New York R6 window, under the original observer lease."""
import argparse
import time

from pilot_lifecycle import exclusive
from positioning_session_observer import sessions
from round6_enrollment import SCRATCH, registered_directory
import round6_live as live

FIRST = 1796307900


def check():
    matches = [folder for first, folder, _ in sessions() if first == FIRST]
    if len(matches) != 1 or matches[0] != registered_directory(FIRST):
        raise RuntimeError("Original New York observer schedule differs")
    folder = matches[0]
    if time.time() >= FIRST - 25 or list(folder.glob("[0-9]*.json")):
        raise RuntimeError("First original prefetch has passed or receipts already exist")
    return folder


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "run"))
    args = parser.parse_args()
    if args.command == "check":
        print("Verified unused original New York schedule", check().name)
    else:
        with exclusive(SCRATCH/"registered-positioning-session-observer"):
            live.run(check())
