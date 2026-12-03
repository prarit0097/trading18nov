from pathlib import Path
from hashlib import sha256
from urllib.parse import urlparse,parse_qs
from collections import defaultdict,Counter
from datetime import datetime,timezone
from decimal import Decimal as D
from fractions import Fraction as Q
import gzip,json,sys
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
def digest(b):return sha256(b).hexdigest()
def load(p):return json.loads(gzip.decompress(p.read_bytes()),parse_float=D)
def clock(b):return b//60000000000*60-120
def gather(clocks, cache):
 prod=defaultdict(dict);dem=defaultdict(dict);dig={}
 manifest=json.loads((root/'crosslead_v2_manifest.json').read_bytes())
 for page in manifest['nov11_20']:
  if not any(page['start']<=t<page['end'] for t in clocks):continue
  f=cache/'crosslead_v2'/page['file'];assert digest(f.read_bytes())==page['sha256']
  dig[f.name]=page['sha256']
  for sym,rows in load(f).items():
   if sym.startswith('BIN:'):continue
   assert len(rows)==page['rows'][sym]
   for t,o,h,l,c,v in rows:
    if t in clocks:assert dem[sym].setdefault(t,(D(c),v))==(D(c),v)
 original=load(root/'calendar_impulse_inputs.json.gz')['blocks']['nov11_20']['production']
 for page in original['receipts']:
  u=page['url'];parsed=urlparse(u);qs=parse_qs(parsed.query);s=page['symbol']
  assert parsed.hostname=='api.india.delta.exchange' and qs['resolution']==['1m'] and qs['symbol']==[s]
  if not any(int(qs['start'][0])<=t<=int(qs['end'][0]) for t in clocks):continue
  g=cache/'calendar_impulse'/(digest(u.encode())+'.gz');raw=gzip.decompress(g.read_bytes())
  assert digest(raw)==page['response_sha256'];dig[u]=page['response_sha256']
  body=json.loads(raw,parse_float=D);assert body['success'] and len(body['result'])==page['source_rows']
  for r in body['result']:
   t=r['time'];c=D(r['close']);v=r['volume']
   if t in clocks:assert prod[s].setdefault(t,(c,v))==(c,v)
 return dem,prod,dig
def rebuild(ledger_dir, workbook, cache):
 import fill_reference_checks as raw
 import fill_reference as matched
 raw.ACCOUNT, raw.BOOK = ledger_dir, workbook
 matched.LEDGER, matched.BOOK = ledger_dir/'ledger.json', workbook
 load_legs, FOUR, read_trades=raw.load_legs, raw.FOUR, matched.read_trades
 legs,rcpt=load_legs()
 groups=defaultdict(list)
 for z in legs:groups[z['batch']].append(z)
 hist={b:rows for b,rows in groups.items() if {z['s'] for z in rows}==FOUR}
 assert len(hist)==31 and sum(map(len,hist.values()))==124
 ind={b:{z['symbol']:z for z in rows} for b,rows in read_trades()}
 dem,prod,receipts=gather({clock(b) for b in hist},cache)
 agg=[];reason=Counter()
 for b,rows in sorted(hist.items()):
  t=clock(b);assert 60*10**9<=b-(t+60)*10**9<120*10**9
  exposure=premium=D(0); numer=denom=Q(0); scored=[];missing=set()
  sums={key:sum(z['expected'][key] for z in rows) for key in ('gross','fees','funding','net','entry_vs_mark')}
  assert sums['net']==sums['gross']-sums['fees']+sums['funding']
  for r in rows:
   s=r['s'];qty=r['q'];a=dem[s].get(t);am=dem['MARK:'+s].get(t);p=prod[s].get(t);pm=prod['MARK:'+s].get(t)
   assert r['expected']['net']==ind[b][s]['net'] and r['expected']['entry_vs_mark']==ind[b][s]['entry_vs_mark']
   for name,z in (('demo_trade',a),('demo_mark',am),('prod_trade',p),('prod_mark',pm)):
    if not z or z[0]<=0:missing.add(name+'_row_unavailable')
    elif 'trade' in name and (z[1] is None or z[1]<=0):missing.add(name+'_inactive')
   if not all([a,am,p,pm]) or not a[1] or not p[1]:continue
   assert min(a[0],am[0],p[0],pm[0])>0
   rel=a[0]/am[0]/(p[0]/pm[0])-1
   wt=qty*pm[0];value=wt*rel;exposure+=wt;premium+=value
   denom+=Q(qty)*Q(pm[0]);numer+=Q(qty)*Q(pm[0])*(Q(a[0])*Q(pm[0])/(Q(p[0])*Q(am[0]))-1)
   actual=-r['expected']['entry_vs_mark'];assert actual==-ind[b][s]['entry_vs_mark']
   scored.append((value,actual))
  status='unknown' if missing else 'veto' if premium>D('.00178')*exposure else 'keep'
  if status!='unknown':assert (numer*100000>178*denom)==(status=='veto') and len(scored)==4
  reason.update(missing)
  agg.append(dict(day=datetime.fromtimestamp(b//10**9,timezone.utc).date().isoformat(),status=status,known=scored,**sums,bp=None if missing else 10000*premium/exposure))
 def summarize(ls):
  out={}
  for s in ['all','veto','keep','unknown']:
   g=[z for z in ls if s=='all' or z['status']==s]; val=[z['bp'] for z in g if z['bp'] is not None]
   out[s]=dict(baskets=len(g),wins=sum(z['net']>0 for z in g),**{k:str(sum((z[k] for z in g),D(0))) for k in ('net','fees','gross','funding','entry_vs_mark')},min_premium_bp=str(min(val)) if val else None,max_premium_bp=str(max(val)) if val else None)
  return out
 pair=[p for z in agg for p in z['known']];nz=[p for p in pair if p[0] and p[1]];legs_pct=sum((x*y>0) for x,y in nz)
 out=dict(groups=summarize(agg),days={day:summarize([z for z in agg if z['day']==day]) for day in sorted({z['day'] for z in agg})},missing_reason=reason,leg_signs=dict(available=len(pair),nonzero=len(nz),equal=legs_pct,zero_forecast=sum(not x for x,y in pair),zero_actual=sum(not y for x,y in pair),estimated_excess_cost=str(sum(x for x,y in pair)),actual_fill_minus_mark=str(sum(y for x,y in pair))),public_receipts=receipts)
 return out

def public(result):
    for name, expected in result['manifests'].items():
        buf=(root/name).read_bytes()
        if name.endswith('.json'):
            buf=buf.replace(b'\r\n',b'\n')
        assert digest(buf)==expected
    registration=(root/'ledger_venue_premium_protocol.md').read_bytes().replace(b'\r\n',b'\n')
    assert digest(registration)==result['protocol_lf_sha256']
    for g in [result['groups'],*result['days'].values()]:
        for key,r in g.items():
            assert D(r['gross'])-D(r['fees'])+D(r['funding'])==D(r['net'])
        for k in ('baskets','wins','gross','fees','funding','net','entry_vs_mark'):
            assert sum(D(g[s][k]) for s in ('veto','keep','unknown'))==D(g['all'][k])
    for s in ('veto','keep','unknown','all'):
        for k in ('baskets','wins','net','gross','fees','funding'):
            assert D(result['groups'][s][k])==sum(D(g[s][k]) for g in result['days'].values())
    assert result['groups']['all']['baskets']==31 and len(result['public_receipts'])==18
    assert result['leg_signs']['equal']<=result['leg_signs']['nonzero']<=124

def main():
    import argparse
    cli=argparse.ArgumentParser()
    cli.add_argument('--ledger-dir',type=Path)
    cli.add_argument('--workbook',type=Path)
    cli.add_argument('--source-cache',type=Path)
    args=cli.parse_args(); result=json.loads((root/'ledger_venue_premium_results.json').read_bytes())
    public(result)
    paths=(args.ledger_dir,args.workbook,args.source_cache)
    if any(paths) and not all(paths):
        cli.error('Provide --ledger-dir, --workbook and --source-cache together.')
    if all(paths):
        assert digest(args.workbook.read_bytes())==result['workbook_sha256']
        out=rebuild(*paths)
        assert out=={k:v for k,v in result.items() if k not in ('manifests','protocol_lf_sha256','workbook_sha256')}
        print('Original four-coin fills, wallets, workbook and both public archives matched all published aggregates.')
    else:
        print('Public registration, manifests, accounting identities and group/day totals verified.')

if __name__=='__main__':
    main()
