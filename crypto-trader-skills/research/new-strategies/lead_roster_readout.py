"""Write a concise, source-linked account of the prospective public evidence."""
from lead_roster_replay import *
def number(x):
    v=D(str(x));return ('−' if v<0 else '+')+format(abs(v),'.4f')
def interval(a):
    if a is None:return 'unknown'
    return number(a[0]) if D(a[0])==D(a[1]) else number(a[0])+' to '+number(a[1])
def main():
    z=read(RESULT);m=json.loads(gzip.decompress(PACK.read_bytes()))
    schedules=[];legs=[];both=won=maybe=0;lost=0;approved=0;arm_ends=0;extra=[]
    for t in T:
        label=datetime.fromtimestamp(t,timezone.utc).strftime('%H:%M:%S')
        v=z['windows'][str(t)];sel=v['decision']
        out=v['coin_endpoints'];priced=sum(o['long'] is not None and o['short'] is not None for o in out.values())
        both+=priced
        if sel:
            p=sel['per_coin']
            agree=sum(isinstance(k['side'],int) for k in p.values())
            positive=sum(k['room'] is not None and D(k['room'])>0 for k in p.values())
            priced_signal=sum(k['room'] is not None for k in p.values())
        else:agree=positive=priced_signal='unknown'
        term=lambda name:v['paths'][name]['state'].replace('_',' ')
        approved+=bool(sel and v['witnessed'] and sel['selected'])
        arm_ends+=v['paths']['selected']['public_endpoint'] is not None
        schedules.append(f"| {label} | {agree} | {priced_signal} | {positive} | {term('selected')} | {term('fixed')} | {priced}/5 |")
        for s in FIVE:
            x=out[s];long=x['long'];short=x['short']
            if long and short:
                a,b=long['net'],short['net'];vmin=max(D(a[0]),D(b[0]));vmax=max(D(a[1]),D(b[1]))
                won+=vmin>0;maybe+=vmax>0;lost+=vmax<=0
            if sel:
                e=sel['per_coin'][s]
                direction='long' if e['side']==1 else 'short' if e['side']==-1 else 'none'
                model=e['veto'] or 'individual room passed'
                model=model.replace('_',' ')
                room='—' if e['room'] is None else number(e['room'])
            else:direction,model,room='unknown','missing selection witness','—'
            reasons=' / '.join(', '.join(x[part]) or 'pass' for part in ('entry_errors','exit_errors'))
            legs.append(f"| {label} | {s[:-3]} | {direction} | {model} | {room} | {interval(long['net']) if long else 'unknown'} | {interval(short['net']) if short else 'unknown'} | {reasons} |")
        w=m['windows'][str(t)]
        if w['seal']:
            lag=t-w['seal']['finished'][0]/1e9
            extra.append(f"{label} witness persisted {lag:.2f} observer-clock seconds ahead of entry")
    lines=['# Can two external markets independently qualify each coin?', '',
        f'Across two prospective ten-minute windows, the flexible roster qualified at {approved}/2 entries and produced {arm_ends} observable strategy endpoints. Native Delta demo books supported {both}/10 possible coin-window round trips. These are public quote observations. Realized and bracket-protected account P&L are unknown.','',
        '| UTC entry on Dec 3, 2026 | Coins with joint direction | Joint-direction coins with decision book | Individually above stressed costs | Flexible four | Fixed four | Measured native endpoints |','|---|---:|---:|---:|---|---|---:|',*schedules,'',
        'A coin needed matching price direction and buyer-initiated quote imbalance over each of two consecutive two-minute blocks on both Binance spot and USD-M perpetuals. The last source bar closed 90 seconds before entry. The conservative move had to pay that coin’s native spread and 26.7 bp stressed round-trip allowance. Pairing the two Binance market types provides corroboration. Both venues belong to one exchange, and the observations do not establish that Binance predicts Delta. [Spot fields](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints) · [USD-M fields](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Kline-Candlestick-Data) · [Precommitted protocol](lead_roster_protocol.md)','',
        '## Measured native ten-minute endpoints','',
        'The long and short columns are hypothetical three-contract round trips crossing the displayed native bid and ask at the two fixed clocks. Dollar ranges cover plausible book selections under the pre-entry UTC bounds. Both directions include 5.9 bp fees and 3 bp additional drag per side. The public results also retain gross movement, fees, drag and 1.5× stressed net values. These diagnostics are excluded from strategy wins and losses.','',
        '| UTC entry | Coin | Witnessed external sign | Coin rule outcome | Projected stressed room, USD | Long net, USD | Short net, USD | Entry / exit books |','|---|---|---|---|---:|---:|---:|---|',*legs,'',
        f'On {won}/{both} observable coin-windows, at least one hindsight direction was unambiguously positive after costs. At most {maybe}/{both} could be positive across the timestamp bounds. In {lost}/{both}, even the better direction could not cover costs. Two scheduled observations of related markets cannot estimate a win probability.','',
        ' '.join(extra)+'. Each source archive includes the exchange kline time, local receipt time, raw public reply and SHA-256. Native bounds use two NTP providers, a bounded drift allowance, native publication time and exchange book update time. The five-contract catalogue, three-contract size, 5× maximum leverage, 80% of $136.80 margin, $10 per-leg and $30 combined planned loss and mark-bracket tests were held fixed. [Market evidence](lead_roster_market.json.gz) · [Measured outcomes and unknowns](lead_roster_results.json)','',
        'The original ledgers were verified directly. The recorded 209 legs in 65 batches had 49 wins and −$23.90119818 net. The historical catalogue screen reproduced 16,002 matched configuration pairs. Its narrower study had 1,536 direct rows and 768 derived summaries over the same 42 dates. These data motivated independent per-leg cost qualification and a fixed-roster comparator. [Ledger comparison](payoff_frontier_readout.md) · [Catalogue comparison](catalogue_uncertainty_readout.md)','',
        f"Raw native stream contained {m['total_rows']:,} events. Recorded input pack SHA-256 `{z['evidence_sha256']}`. Run `python -B lead_roster_replay.py` and `python -B lead_roster_checks.py` in this directory. The verifier’s optional `--raw` also reconciles the original scratch chunks. No new trading orders, account reads or account changes were involved."]
    (ROOT/'lead_roster_readout.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
if __name__=='__main__':main()
