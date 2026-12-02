from datetime import date, timedelta
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys

source, root = map(Path, sys.argv[1:])
sys.argv = [str(source), str(root/'daily')]
ref = runpy.run_path(str(source), run_name='__main__')
bars, tables = ref['native'], ref['shelves']
clock = [tables[3, v] for v in ('closed','legacy')]
first,last=date(2023,5,16),date(2024,3,31)
tick=D('.1')
cohorts={}
candidate_lots=[]
for idx, (day, o, h, l, c) in enumerate(bars):
    out=day+timedelta(days=7)
    if not first<=day<out<=last:continue
    cap1,floor1=clock[0][day]
    cap2,floor2=clock[1][day]
    if None in (cap1,cap2,floor1,floor2) or cap1!=cap2 or o<cap1+tick:continue
    stops=[(d,lo-max(model[d][1] for model in clock)+tick) for d,_,_,lo,_ in bars[idx:idx+7]]
    adverse=min(gap for _,gap in stops)
    if adverse<=0:continue
    row={'entry':str(day),'entry_threshold':str(cap1+tick),'entry_open':str(o),'exit':str(out),
         'authored_to_date':str(out-timedelta(days=2)),'min_margin_to_sell_stop':str(adverse)}
    candidate_lots.append(row)
    cohorts.setdefault(day.strftime('%Y-%m'),row)
report={'strategy_id':2954,'protocol_sha256':sha256((root/'protocol.md').read_bytes()).hexdigest(),
        'daily_provenance_sha256':sha256((root/'daily/round122-2954-first-day-screen.json').read_bytes()).hexdigest(),
        'daily_rows':len(bars),'candidate_count':len(candidate_lots),'cohorts':list(cohorts.values())}
(root/'gap-candidates.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(report)
