"""Render the two registered observations as a compact human-readable study report."""
from roster_books import *
from roster_books_replay import PACK,RESULT

def dollars(n):return ("−" if float(n)<0 else "")+f"${abs(float(n)):,.3f}" if n is not None else "unknown"
def endpoint(d):
    p=d['hypothetical_quote_markout']
    if not p:return 'unavailable'
    v=list(map(D,p['portfolio']['net']))
    return dollars(v[0]) if v[0]==v[1] else f'{dollars(v[0])} to {dollars(v[1])}'
def build():
    data=read(RESULT);source=json.loads(gzip.decompress(PACK.read_bytes()));lines=[
        '# Four of five Delta demo perpetuals on observed public books','',
        'The full native India testnet catalogue contained 17 perpetual contracts. Five matched the nine allowed underlying assets and the live linear USD-settled contract rules. They were BTC, ETH, SOL, XRP and DOGE. BNB, TRX, USDT and USDC were absent as eligible underlyings in this snapshot. A three-contract leg represented 0.003 BTC, 0.03 ETH, 3 SOL, 3 XRP or 300 DOGE. [Public product catalogue](https://cdn-ind.testnet.deltaex.org/v2/products?page_size=100&contract_types=perpetual_futures)','',
        '| UTC entry | Fresh books at selection / entry / deadline | Fixed projected room | Ex-BTC projected room | Extra IOC checks at selection, ex BTC | Economic admissions, flexible / fixed | Hypothetical 10 min, fixed / ex BTC |',
        '|---|---:|---:|---:|---|---:|---|']
    details=[]
    for t in SLOTS:
        v=data['windows'][str(t)];delta=v['endpoint_diagnostics'];n=lambda key:sum(not q['reasons'] for q in v['phases'][key].values())
        sig=lambda group: sum(bool(v['paths'][s]['public_markout']) for s in group)
        tag=datetime.fromtimestamp(t,timezone.utc).strftime('%H:%M')
        def room(arm):
            decision=delta[arm]['decision'];return dollars(decision['room']) if decision else 'unavailable'
        def structurally_ok(arm):
            d=delta[arm];passed=sum(not reasons for reasons in d['selection_ioc'].values())
            return f"{passed}/4 legs"
        o=['yes' if v['selection'][s] else 'no' for s in ('selected','fixed')]
        lines.append(f"| {tag} | {n('decision')}/5 · {n('entry')}/5 · {n('exit')}/5 | {room('fixed')} | {room('omit_btc')} | {structurally_ok('omit_btc')} | {' / '.join(o)} | {endpoint(delta['fixed'])} / {endpoint(delta['omit_btc'])} |")
        ss=v['selection']['legs'];b=v['ioc']['diag']
        sens=', '.join(f"{s[:-3]} {'long' if d['side']==1 else 'short'} {dollars(d['room'])}" for s,d in ss.items())
        absent=', '.join(s[:-3] for s in FIVE if s not in ss) or 'none'
        details += [f"**{tag} UTC.** Per-leg projected net room was {sens or 'unobservable'}. Unavailable directions numbered {len(FIVE)-len(ss)}. The base and IOC selection witnesses were {'both confirmed before entry' if all(v['timely'].values()) else str(v['timely'])}.",
                    f"BTC long spread at selection was {', '.join(f'{float(x):.2f}' for x in b['BTCUSD']['1']['spread_bp']) or 'unknown'} bp. Long feasibility flags were {', '.join(b['BTCUSD']['1']['reasons']) or 'none'}.",
                    '']
        for name in ('fixed','omit_btc'):
            d=delta[name];p=d['hypothetical_quote_markout']
            if p:
                vals=', '.join(f"{k} {dollars(bounds[0])} to {dollars(bounds[1])}" for k,bounds in p['portfolio'].items())
                details.extend([f"Conditional {name.replace('_',' ')} endpoint estimates in USD were {vals}. It contributes zero entries to this test.",''])
    lines += ['',*details,'Projected room uses the smallest signed native midpoint move over the preceding 110 seconds minus the observed decision spread and stressed 26.7 bp round-trip baseline costs, multiplied by the actual three-contract quantity. Simulated capital was $136.80 with the original per-leg, combined loss and margin caps. The IOC comparison further limits spread to 30 bp, caps the order at three bp beyond the executable price and requires a fresh mark strictly inside the capped stop/target. It rechecks these conditions at entry. [Baseline registration](roster_books_protocol.md) · [Supplemental IOC registration](roster_books_ioc_protocol.md)','',
        'The endpoint diagnostic crosses the displayed entry and ten-minute exit prices, charges fees and estimated execution drag and requires observable depth and risk feasibility. It was specified after the first decision and before either exit. A positive crossed-book markout on an abstained proposal cannot count as a win. Intrahold protective fills and account P&L remain unknown. [Diagnostic timing and definition](roster_books_diagnostic_note.md)','',
        'The official exchange describes snapshots on a grid tied to each contract funding interval. The current four standard contracts reported eight hours and DOGE one hour. DOGE’s prior 24 observed rate changes lay on hourly boundaries. Both holds lay between grid points. Eight-hour rates were unchanged in the prior day’s retrieved minute observations. None of these observations are private funding postings. [Funding schedule](https://www.delta.exchange/support/solutions?articleId=80001183756)','',
        f"One finite native connection captured {source['n_rows']:,} original events. Each endpoint uses the latest causally possible native quote across bounds derived entirely from earlier independent clock probes. Sub-millisecond ordering and exchange UTC remain conditional on the recorded clocks. Source pack SHA-256 `{data['source_sha256']}`. [Public source pack](roster_books_market.json.gz) · [Per-coin observations and results](roster_books_results.json)",'',
        'Run `python -B roster_books_replay.py` and `python -B roster_books_checks.py` in this directory. Adding `--raw` to the second command also checks the completed full source chunks retained in the local scratch archive. The fixture tests a wide-spread BTC substitution, protection rejection and flat/missing inputs. No private query, order or account action was taken.']
    return '\n'.join(lines)+'\n'
if __name__=='__main__':
    (ROOT/'roster_books_readout.md').write_text(build(),encoding='utf8')

