"""Report predeclared paired same-packet feasibility and separate publication/order failures."""
from collections import Counter
import json,gzip
from paired_clock import *
def load(path):return json.loads(gzip.decompress(path.read_bytes()))
def write():
    r=load(OUT);z=load(INPUT);v=r['summary'];cases=r['cases'];rows=[]
    get=lambda d,k:d.get(k,0)
    def fraction(c,a,b):return f"{get(c,a)}/{get(c,b)}"
    for name in ('1','2','3','all'):
        for phase in ('phase34','phase012'):
            c=v[name][phase]['counts'];tag='3/4' if phase=='phase34' else '0/1/2'
            rows.append(f"| {name} | {tag} | {c['scheduled']} | {fraction(c,'fresh_flexible','fresh_measured')} | {fraction(c,'aging_flexible','aging_measured')} | {get(c,'fresh_only')} | {get(c,'aging_only')} | {get(c,'both_pass')} | {get(c,'both_fail')} | {get(c,'unavailable')} |")
    chart=[];cross=Counter()
    for mode in ('fresh','aging'):
        for ch in ('books','marks'):
            q=v['all']['all']['channel_counts'][mode][ch]
            chart.append(f"| {mode} | {ch} | {q['coin_snapshots']} | {q['packets_observed']} | {q['passed']} | {q['unproven_publication']} | {q['older_than_3s']} | {q['future_update']} |")
    for e in cases:
        if any(e[m]['state']!='measured' for m in ('fresh','aging')):continue
        for s in FIVE:
            for ch in ('books','marks'):
                a=e['aging']['per_coin'][s][ch];b=e['fresh']['per_coin'][s][ch]
                if a['unproven_publication'] and not b['unproven_publication'] and b['observations']:
                    key='same' if a['observations']==b['observations'] else 'different'
                    cross[key]+=1
    fr=v['all']['phase34']['counts'];oth=v['all']['phase012']['counts'];bmark=r['within_session_benchmark']
    decision=('The registered within-session benchmark passed. A separate prospective strategy-signal experiment at these phases is justified as an operational next test.' if bmark else 'The registered within-session benchmark failed. This sample does not establish phases 3/4 as a dependable starting point for strategy entries.')
    strong=[b for b in (1,2,3) if get(v[str(b)]['phase34']['counts'],'fresh_flexible')>0]
    valid=[e for e in cases if e['fresh']['state']==e['aging']['state']=='measured']
    ages=lambda k:[e[k]['probe_age_s'] for e in valid]
    describe=lambda ds:f'{min(ds):.1f}–{max(ds):.1f} s' if ds else 'unavailable'
    lines=['# Does a fresher clock bound recover usable native quotes?', '',
        f"Fresh calibration gave {fraction(fr,'fresh_flexible','fresh_measured')} feasible four-coin observations at seconds 3/4 and {fraction(oth,'fresh_flexible','fresh_measured')} at seconds 0/1/2. The aging calibration gave {fraction(fr,'aging_flexible','aging_measured')} and {fraction(oth,'aging_flexible','aging_measured')}, respectively. Fresh bounds found qualifying seconds at phases 3/4 in {len(strong)} of three blocks. **{decision}**",'',
        '| Block | UTC second modulo 5 | Scheduled | Fresh pass / measured | Aging pass / measured | Fresh only | Aging only | Both pass | Both fail | Unavailable pair |',
        '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|',*rows,'',
        f"The one aging probe was {describe(ages('aging'))} old at the sampled clocks. The new per-observation probes were {describe(ages('fresh'))} old. Both methods used the same recorded book and mark stream, two clock providers, identical 500 ppm padding, three-second exchange-age threshold and the same portfolio checks. All {len(cases)} observations were scheduled 21 seconds apart. They are repeated views of one testnet session. [Precommitted protocol](paired_clock_protocol.md)",'',
        '## Where the evidence failed','',
        '| Bound | Channel | Coin observations | Packet observed | Passed full clock/market checks | Publication before callback unproven | Exchange update older than 3s | Exchange update in future |',
        '|---|---|---:|---:|---:|---:|---:|---:|',*chart,'',
        f"Failure counts can overlap. In {cross['same']} coin-channel observations the new bound established publication-before-receipt using exactly the same possible latest frames that failed that proof under the aging bound. In another {cross['different']} it restored that proof while changing which latest frames were plausible. A fresh probe cannot change the exchange's original update time. A valid mark and book still need three contracts of depth per side, a spread at most 30 bp, appropriate tick-rounded entry caps, a mark strictly inside the cap-based bracket, and four feasible legs within the original margin and loss budgets. Across all phases, the fixed BTC/ETH/SOL/XRP roster passed {fraction(v['all']['all']['counts'],'fresh_fixed','fresh_measured')} fresh and {fraction(v['all']['all']['counts'],'aging_fixed','aging_measured')} aging-clock checks. No directional signal, private fill, P&L or order was involved.",'',
        f"The independent audit uses the raw NTP wire replies, native time stamps, every admissible book and mark, and a separate signed budget calculation. The recorder ended after {z['terminal']['records']:,} records. Run `python -B paired_clock.py` and `python -B paired_clock_checks.py` for the offline replay. Source and clock input SHA-256 values are `{r['wire_sha256']}` and `{r['inputs_sha256']}`. [Full native tape](paired_clock_wire.jsonl.gz) · [Original clock evidence](paired_clock_inputs.json.gz) · [Results](paired_clock_results.json.gz)"]
    (ROOT/'paired_clock_readout.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
if __name__=='__main__':write()
