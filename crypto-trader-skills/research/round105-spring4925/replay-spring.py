"""Run a fixed March, April or May 2022 session through the previous GCC replay adapter."""
from pathlib import Path
import sys

day = sys.argv.pop(1)
if day not in ("2022-03-01", "2022-04-01", "2022-05-01"):
    raise ValueError(f"Session is outside the selected batch: {day}")
parent = Path(sys.argv.pop(1)).resolve()
source = parent.read_text(encoding="utf-8")
changes = {
    'DATE = "2022-12-01"': f'DATE = "{day}"',
    '/quotes/2022/12/01/': '/quotes/' + day.replace('-', '/') + '/',
    'with_name("preregistration.md")': 'with_name("protocol.md")',
    'The only complete untested staged 2022 month-start pair was fixed by receipt metadata. Pinned strategy and the prior 0.25 percentage point replay settings carry forward.': 'This is one of the three preselected March to May UTC month starts. Original strategy, fixed 0.25 percentage-point settings and prior top-of-book model carry forward.',
    'Matching June exchangeInfo and the five-minute PERCENT_PRICE guard are not proved here.': 'Exact session exchangeInfo and the historical five-minute PERCENT_PRICE guard are not proved.',
}
for old, new in changes.items():
    if source.count(old) != 1:
        raise ValueError(f"Parent replay adapter changed at {old!r}")
    source = source.replace(old, new)
exec(compile(source, str(parent), "exec"), {"__name__": "__main__", "__file__": __file__})
