"""Run the fixed February session with the existing two-asset quote replay."""
from hashlib import sha256
from pathlib import Path
import sys

prior_path = Path(sys.argv.pop(1)).resolve()
prior_source = prior_path.read_text(encoding="utf-8")
changes = {
    'DATE = "2022-12-01"': 'DATE = "2022-02-01"',
    '/quotes/2022/12/01/': '/quotes/2022/02/01/',
    'The only complete untested staged 2022 month-start pair was fixed by receipt metadata. Pinned strategy and the prior 0.25 percentage point replay settings carry forward.': 'The earliest untested date identified by Round 103 was selected before download. Pinned strategy and the prior 0.25 percentage-point settings carry forward.',
    'Matching June exchangeInfo and the five-minute PERCENT_PRICE guard are not proved here.': 'A matching dated February exchangeInfo response and the five-minute PERCENT_PRICE guard are not proved here.',
}
for old, new in changes.items():
    if prior_source.count(old) != 1:
        raise ValueError(f"Unexpected parent replay adapter SHA-256: {sha256(prior_path.read_bytes()).hexdigest()}")
    prior_source = prior_source.replace(old, new)
globals_for_run = {"__name__": "__main__", "__file__": __file__}
exec(compile(prior_source, str(prior_path), "exec"), globals_for_run)
