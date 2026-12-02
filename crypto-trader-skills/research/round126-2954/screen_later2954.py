from datetime import date
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys

source, root = map(Path, sys.argv[1:])
sys.argv = [str(source), str(root / 'daily')]
built = runpy.run_path(str(source), run_name='__main__')
bars, shelves = built['native'], built['shelves']
closed, legacy = (shelves[3, variant] for variant in ('closed', 'legacy'))
start, end = date(2025, 6, 28), date(2026,11,30)
tick = D('.1')
candidates = []
for k, (day, op, high, low, _) in enumerate(bars):
    if not start <= day <= end:
        continue
    cap, stop = closed[day]
    prior_cap, prior_stop = legacy[day]
    if cap is None or cap != prior_cap or None in (stop, prior_stop):
        continue
    if not op < cap + tick <= high or low <= max(stop, prior_stop) - tick:
        continue
    tested = []
    for model in (closed, legacy):
        for nxt, _, _, l, _ in bars[k+1:]:
            if nxt > end:
                break
            other_stop = model[nxt][1] - tick
            if l <= other_stop:
                tested.append((nxt, other_stop))
                break
    if len(tested) != 2 or tested[0] != tested[1]:
        continue
    ex, px = tested[0]
    candidates.append({'entry': day.isoformat(), 'enter': str(cap + tick), 'exit': ex.isoformat(),
                       'leave': str(px), 'days': (ex-day).days})
candidates.sort(key=lambda a: (a['days'], a['entry']))
selected = {}
for row in candidates:
    if row['exit'] == '2025-10-10':
        continue
    selected.setdefault(row['exit'], row)
    if len(selected)==4:
        break
payload={'id':2954,'protocol_sha256':sha256((root/'protocol.md').read_bytes()).hexdigest(),
         'daily_screen_sha256':sha256((root/'daily/round122-2954-first-day-screen.json').read_bytes()).hexdigest(),
         'daily_history_rows':len(bars),'date_bounds':[start.isoformat(),end.isoformat()],
         'candidate_count':len(candidates),'distinct_exit_count':len({x['exit'] for x in candidates}),
         'selected':list(selected.values())}
(root/'candidate-receipt.json').write_text(json.dumps(payload,indent=2)+'\n',encoding='utf-8')
print(json.dumps(payload,indent=2),flush=True)
