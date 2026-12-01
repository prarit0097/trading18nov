"""Build causally bounded Drexel replay inputs and alternative source clocks."""

from pathlib import Path
from hashlib import sha256
import json
import sys

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
STAGE = ROOT.parents[1] / 'round87' / 'drexel4111'
sys.path.insert(0, str(STAGE))
from stage4111 import DAY, HISTORY, H4, QUARTER, START, STOP, aggregate, compare_tape, digest, market, source


def original_chart():
    p = STAGE / 'tradingview-drexel.html'
    page = BeautifulSoup(p.read_text(encoding='utf8'), 'html.parser')
    state = next(json.loads(n.string) for n in page.select('script[type="application/prs.init-data+json"]')
                 if n.string and 'ssrIdeaData' in n.string and '3epQbFUv' in n.string)
    idea = next(v['ssrIdeaData'] for v in state.values() if isinstance(v, dict) and 'ssrIdeaData' in v)
    chart = json.loads(idea['content'])
    main = next(s for s in chart['panes'][0]['sources'] if s['type'] == 'MainSeries')
    assert main['state']['symbol'] == idea['symbol']['pro_symbol'] == 'FX:NZDUSD'
    assert main['state']['interval'] == '60'
    assert main['symbolInfo']['exchange'] == 'FXCM'
    return {'symbol': 'FX:NZDUSD', 'interval_minutes': 60, 'publisher_page_sha256': digest(p),
            'publisher': 'https://www.tradingview.com/script/3epQbFUv-Drexel-Strategy/'}


def policy_inputs(quarters):
    chart = aggregate(quarters, H4, QUARTER)
    short = tuple(block for block in (QUARTER, 2*QUARTER, 4*QUARTER, 8*QUARTER, H4))
    lows_by_close = {i: {} for i in short}
    for step in short:
        for open_time, _, _, low, *_ in aggregate(quarters, step, QUARTER):
            if (open_time+step) % H4 == 0:
                lows_by_close[step][open_time+step] = low
    daily = {}
    high = low = None
    day = None
    policies = {name: [] for name in ('confirmed', 'previous', 'developing')}
    for bar in chart:
        t, _, bar_high, bar_low, *_ = bar
        end = t+H4
        day_open = t//DAY*DAY
        if day_open != day:
            day, high, low = day_open, bar_high, bar_low
        else:
            high, low = max(high, bar_high), min(low, bar_low)
        if end % DAY == 0:
            daily[day] = (high, low)
        if t < START:
            continue
        low_parts = [lows_by_close[step][end] for step in short]
        component = min(low_parts)
        assert component == bar_low
        for name, (rh,rl) in {
            'confirmed': daily[(end//DAY-1)*DAY],
            'previous': daily[day-DAY],
            'developing': (high,low),
        }.items():
            policies[name].append([t,bar_low == max(component,rl),bar_high == rh,rh,rl])
    return [bar for bar in chart if bar[0] >= START], policies


def main(doc):
    staged = {'source': source(doc), 'original_chart': original_chart(), 'start':START, 'end':STOP, 'markets':{}}
    for symbol in ('BTCUSDT','ETHUSDT'):
        quarter, q = market(symbol,'15m')
        minute,m = market(symbol,'1m')
        rebuilt=aggregate(minute,QUARTER,60_000)
        cuts = [(a,b) for a,b in zip(quarter,rebuilt,strict=True) if a[1:5]!=b[1:5]]
        replacements={}
        if cuts:
            assert symbol=='BTCUSDT'
            tape=compare_tape(cuts)
            replacements = {w['timestamp']:(w['timestamp'],*w['trade_tape']) for w in tape['windows']}
        limited=[row for row in quarter if HISTORY<=row[0]<STOP]
        chart, signals=policy_inputs(limited)
        assert len(chart)==180
        for length in (24, 49, 83, 109, 145, 179):
            limit = START+length*H4
            trimmed, prefix = policy_inputs([bar for bar in limited if bar[0]<limit])
            assert trimmed==chart[:length]
            assert all(values==signals[k][:length] for k,values in prefix.items())
        alt_chart, alt_signals=policy_inputs([replacements.get(bar[0], bar) for bar in limited])
        assert alt_signals==signals
        assert all(x[:5]==y[:5] for x,y in zip(chart,alt_chart,strict=True))
        staged['markets'][symbol]={'chart':chart,'policies':signals,'archive_receipts':q+m,
            'tape_corrections_leave_chart_ohlc_and_gates_unchanged': True, 'prefix_checks':6}
        print(symbol, {k:[sum(r[1] for r in a),sum(r[2] for r in a)] for k,a in signals.items()})
    packet=json.dumps(staged,default=str,indent=2)+'\n'
    p=ROOT/'drexel4111-replay-inputs.json'
    p.write_text(packet,encoding='utf8',newline='\n')
    print(sha256(p.read_bytes()).hexdigest())


if __name__=='__main__':
    main(Path(sys.argv[1]))
