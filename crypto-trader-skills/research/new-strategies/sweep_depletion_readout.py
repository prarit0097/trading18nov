"""Human-readable report of registered projected rooms, signed endpoints and portfolio coverage."""
from sweep_depletion_replay import *
def money(x):
    z=D(str(x));return ('−' if z<0 else '+')+'$'+format(abs(z),'.4f')
def rng(v):return money(v[0]) if v[0]==v[1] else money(v[0])+' to '+money(v[1])
def summary(arm):
    diag=[m for r in arm.values() for m in r['diagnostic'].values()]
    obs=[m['net'] for m in diag if m['net']]
    return len(diag),sum(m['depth_projection'] is not None for m in diag),sum(m['depth_projection'] is not None and D(m['depth_projection'])>0 for m in diag),len(obs),sum(D(y['net'][0])>0 for y in obs),[sum(D(y['net'][j]) for y in obs) for j in range(2)]
def make():
    saved=read(OUT);rows=[];table=[]
    for key,label in [('early','Earlier tape, diagnostic'),('prospective','New prospective tape')]:
        v=saved[key];total,signed,room,measured,wins,pnl=summary(v)
        candidates=sum(r['outcomes']['selected']['state']=='public_endpoint' for r in v.values())
        table.append(f"| {label} | {len(v)} | {total} | {signed} | {room} | {measured} | {wins}/{measured} | {rng(pnl) if measured else 'unknown'} | {candidates if key=='prospective' else 'unverified'} |")
        for t,r in v.items():
            for s,l in r['decision']['legs'].items():
                diag=r['diagnostic'][s];net=diag['net'];side={1:'long',-1:'short',None:'—'}[l['side']]
                rr=money(l['room']) if l['room'] else '—';out=rng(net['net']) if net else 'unavailable'
                reason=(l['reason'] or 'eligible').replace('_',' ');rows.append(f"| {datetime.fromtimestamp(int(t),timezone.utc).strftime('%H:%M:%S')} | {s[:-3]} | {side} | {rr} | {reason} | {out} |")
    positives=[]
    for t,r in saved['prospective'].items():
        for s,leg in r['decision']['legs'].items():
            if leg['room'] is None or D(leg['room'])<=0:continue
            realized=r['diagnostic'][s]['net'];side='long' if leg['side']==1 else 'short'
            outcome=rng(realized['net']) if realized else 'unavailable at the registered price endpoints'
            positives.append(f"{datetime.fromtimestamp(int(t),timezone.utc).strftime('%H:%M:%S')} {s[:-3]} {side} projected {money(leg['room'])} stressed room and its ten-minute signed net was {outcome}")
    if positives:
        detail='The individually positive prospective legs can be evaluated separately. '+'. '.join(positives)+'. They did not constitute a four-coin portfolio.'
    else:detail='No prospective individual leg projected positive stressed room.'
    source=json.loads(gzip.decompress(P.read_bytes()));terminal=source['terminal']
    text=['# Can a native queue depletion pay for a three-contract trade?', '',
        'The rule compares bid and ask contracts lost over sixty seconds on a price range visible in both snapshots. It projects the larger net change through the new displayed ladder, prices the next three contracts there, and deducts the current spread and stressed round-trip costs. A disappearing order could be a cancellation. Published depth alone cannot show who caused it or whether it will repeat. [Registered rule](sweep_depletion_protocol.md)','',
        '| Sample on December 3, 2026 | Clocks | Coin offers | Signed within visible depth | Positive projected stressed room | Priced directional endpoints | Net wins | Aggregate net USD | Qualified portfolio endpoints |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|',*table,'',detail,'',
        'Net wins count individually signed coin movements with a complete three-contract crossed-book exit after ten minutes. Those diagnostics also include signed proposals that failed the cost gate. One portfolio entry would require four independently positive legs plus fresh native depth, mark, bracket, margin and planned-risk checks. The earlier tape had already been used and lacks a contemporary mark or UTC calibration. Its outcomes are diagnostics only. The later sample was registered before either window. Two windows on one day cannot establish a repeatable win probability. [Earlier observations](sweep_depletion_early.json.gz) · [Prospective observations](sweep_depletion_market.json.gz)','',
        '| Entry UTC | Coin | Signed direction | Projected stressed room | Decision reason | Actual-book ten-minute net diagnostic |','|---|---|---|---:|---|---:|',*rows,'',
        'The forecast uses the price after consuming the estimated quantity, the current full spread, the adverse three-basis-point IOC cap and 1.5× fees plus drag. The diagnostic uses actual entry/deadline bid and ask, 5.9 bp fees and 3 bp extra drag per side. Ranges cover all plausible snapshots under the two-provider clock bounds. It assumes the displayed quantity can trade. No actual fill, protective fill or private return was measured. [Price and risk results](sweep_depletion_results.json)','',
        f"The new native socket recorded {terminal['records']:,} frames and controls and ended at its declared deadline. Inputs include original selected full ladders, receipt timestamps, clock probes and the source hash for the full recording. The independent verifier recomputes depleted volume on overlap support, the volume-weighted marginal walk, signed risk and directional endpoints. Run `python -B sweep_depletion_replay.py` and `python -B sweep_depletion_checks.py` in this directory. Adding `--raw` to the latter also checks original full local recordings. No orders were placed. [Independent verifier](sweep_depletion_checks.py)"]
    (ROOT/'sweep_depletion_readout.md').write_text('\n'.join(text)+'\n',encoding='utf8')
if __name__=='__main__':make()

