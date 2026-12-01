import json
from pathlib import Path
import sys
from PIL import Image

ROOT = Path(__file__).resolve().parent
STAGE = ROOT.parents[1] / 'round87' / 'drexel4111'
sys.path.insert(0, str(STAGE))
from stage4111 import DAY, H4, MINUTE, QUARTER, START, STOP, aggregate, digest, market

source = STAGE / 'chart-4111.png'
assert digest(source) == '659f907fded891ac5115b8945611c41e5cb79741543b232f0d5a7b1ccbecf9fc'
pixels = Image.open(source).convert('RGB').load()


def count_tips(color, direction):
    found = []
    for x in range(535, 1610, 6):
        for y in range(356, 844):
            if pixels[x,y] != color or pixels[x+1,y] != color:
                continue
            if any(pixels[x+i,y+direction*j] != color for j in range(4) for i in range(-j, 2+j)):
                continue
            if any(pixels[x+i,y+direction*j] == color for j in range(4) for i in (-j-1, 2+j)):
                continue
            if all(pixels[x+i,y+direction*j] == color for j in (4,5,6) for i in (0,1)):
                found.append((x,y))
    return found


markers = { 'red_down': count_tips((233,60,75),-1), 'blue_up': count_tips((57,96,248),1) }
quarters, receipts = market('BTCUSDT', '15m')
bars = aggregate(quarters, H4, QUARTER)
red = {x for x, y in markers['red_down']}
checks = []
for phase_hour in range(0,24,4):
    phase = phase_hour*60*MINUTE
    complete = {}
    for stamp, _, high, *_ in bars:
        day = (stamp-phase)//DAY
        complete[day] = max(complete.get(day, 0), high)
    running = {}
    days = {'developing':set(), 'projected':set()}
    for stamp, _, high, *_ in bars:
        day = (stamp-phase)//DAY
        running[day] = max(running.get(day,0),high)
        if not START <= stamp < STOP:
            continue
        index = (stamp-START)//H4
        if running[day] == high:
            days['developing'].add(index)
        if complete[day] == high:
            days['projected'].add(index)
    for policy, indices in days.items():
        for fill_offset in range(-2,3):
            predicted = {535+6*(i+fill_offset) for i in indices}
            checks.append({'phase_hour':phase_hour,'policy':policy,'fill_offset':fill_offset,
                           'predicted':len(predicted),'match':len(red&predicted),
                           'missed_observed':len(red-predicted)})

result = {'chart_sha256':digest(source), 'markets':receipts,'red_arrow_bars':len(red),
          'marks':markers, 'checks':checks,
          'scope':'Raster witnesses include overlapping simulated order annotations. These are observable markers, not an independently recovered broker ledger.'}
(ROOT/'native-arrows4111.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
print({k:(len(v),len({x for x,y in v})) for k,v in markers.items()})
for policy in ('developing','projected'):
    print(policy,max((row for row in checks if row['policy']==policy),key=lambda row:row['match']))
