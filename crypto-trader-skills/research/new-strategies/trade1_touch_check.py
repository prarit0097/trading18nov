from pathlib import Path
from collections import defaultdict,Counter
from datetime import datetime,timezone
from decimal import Decimal as D
from hashlib import sha256
import argparse,gzip,json
ROOT=Path(__file__).resolve().parent

def reconstruct(ledger_dir,workbook):
 import fill_reference_checks as raw
 import fill_reference as matched
 raw.ACCOUNT,raw.BOOK=ledger_dir,workbook
 matched.LEDGER,matched.BOOK=ledger_dir/'ledger.json',workbook
 load_legs,ACCOUNT,FOUR,micros=raw.load_legs,ledger_dir,raw.FOUR,raw.micros
 read_trades=matched.read_trades
 rows,rcpt=load_legs()
 bookrows={batch:{r['symbol']:r for r in legs} for batch,legs in read_trades()}
 tickets={}
 for r in json.loads((ACCOUNT/'entries.json').read_bytes()):
  if r.get('order'):
   k=int(r['batch_id'][5:]),r['plan']['symbol'];assert k not in tickets;tickets[k]=r
 groups=defaultdict(list);allrows=[]
 for r in rows:
  k=(r['batch'],r['s']);t=tickets.pop(k);ref=bookrows[k[0]][k[1]]
  q=r['q'];actual=r['expected']; assert actual['net']==ref['net']==actual['gross']-actual['fees']+actual['funding']
  assert actual['gross']==q*(r['px1']-r['px0'])
  p=t['preflight_quote'] if 'preflight_quote' in t else None
  day=datetime.fromtimestamp(k[0]//10**9,timezone.utc).date().isoformat()
  sent=micros(t['submission_started_at']) if t.get('submission_started_at') else None
  z=dict(symbol=r['s'],net=actual['net'],gross=actual['gross'],fee=actual['fees'],funding=actual['funding'],saw=None,submit=sent,over=None,day=day,entry=1,earlier=k[0])
  if p:
   ask=D(p['ask']); bid=D(p['bid']);pn=r['px0'];a=micros(p['checked_at']);assert a<=sent and p['exchange_timestamp_us']<=r['begin']
   assert D(t['order']['limit_price'])==D(t['plan']['limit']) and D(t['order']['limit_price'])>=pn
   diff=q*(pn-ask);assert diff==r['quote']['fill_minus_ask'] and q*(pn-(ask+bid)/2)==r['quote']['fill_minus_midpoint']
   z.update(saw=a,over=diff,comparison='above' if pn>ask else 'equal' if pn==ask else 'below',cap_minus_ask=D(t['order']['limit_price'])-ask)
  groups[k[0]].append(z);allrows.append(z)
 assert len(groups)==65
 assert all(r['order']['state']=='cancelled' for r in tickets.values())
 def summary(ls):
  return {'observations':len(ls),'wins':sum(x['net']>0 for x in ls),'gross':str(sum((x['gross'] for x in ls),D(0))),'commissions':str(sum((x['fee'] for x in ls),D(0))),'funding':str(sum((x['funding'] for x in ls),D(0))),'net':str(sum((x['net'] for x in ls),D(0))),'excess_above_ask':str(sum((max(D(0),x['over']) for x in ls if x['over'] is not None),D(0)))}
 def leg_groups(ls):
  return {tag:summary([x for x in ls if tag=='all' or (x['over'] is None and tag=='unobserved') or (x['over'] is not None and (tag=='known' or tag==x['comparison'] or tag=='compatible' and x['over']<=0))]) for tag in ('all','known','compatible','above','equal','below','unobserved')}
 basket_rows=[]
 for ls in groups.values():
  if {x['symbol'] for x in ls}!=FOUR:continue
  known=[x for x in ls if x['saw'] is not None];breach=any(x['over']>0 for x in known)
  tag='full_breach' if len(known)==4 and breach else 'full_compatible' if len(known)==4 else 'partial_breach' if breach else 'unknown'
  early=None if len(known)!=4 or any(x['submit'] is None for x in ls) else max(x['saw'] for x in ls)<=min(x['submit'] for x in ls)
  at_creation=None if len(known)!=4 else max(x['saw'] for x in ls)*1000<=ls[0]['earlier']
  z={k:sum(x[k] for x in ls) for k in ('net','gross','funding','fee')}
  z.update(tag=tag,all_quotes_before_first_submit=early,all_quotes_at_creation=at_creation,quote_count=len(known),over=sum(max(x['over'],D(0)) for x in known));basket_rows.append(z)
 out=dict(legs=leg_groups(allrows),coin={s:leg_groups([x for x in allrows if x['symbol']==s]) for s in sorted({x['symbol'] for x in allrows})},utc={d:leg_groups([x for x in allrows if x['day']==d]) for d in sorted({x['day'] for x in allrows})},four={t:summary([x for x in basket_rows if x['tag']==t]) for t in ('full_compatible','full_breach','partial_breach','unknown')},four_quote_counts=Counter(row['quote_count'] for row in basket_rows),chronology={k:Counter(str(x[k]) for x in basket_rows) for k in ('all_quotes_before_first_submit','all_quotes_at_creation')},cap_relative_to_ask=Counter('above' if x['cap_minus_ask']>0 else 'equal' if x['cap_minus_ask']==0 else 'below' for x in allrows if x['over'] is not None))
 assert (out['legs']['below']['observations'],out['legs']['equal']['observations'],out['legs']['above']['observations'])==(49,62,28)
 out['excluded_cancelled']=len(tickets)
 return out
def verify(j):
    source=(ROOT/'trade1_touch_protocol.md').read_bytes().replace(b'\r\n',b'\n')
    assert sha256(source).hexdigest()==j['protocol_lf_sha256']
    def additive(total, parts):
        for field in total:
            assert D(total[field])==sum(D(part[field]) for part in parts)
    for group in [j['legs'],*j['utc'].values(),*j['coin'].values()]:
        for r in group.values():
            assert D(r['gross'])-D(r['commissions'])+D(r['funding'])==D(r['net'])
        additive(group['all'],[group['known'],group['unobserved']])
        additive(group['known'],[group['compatible'],group['above']])
        additive(group['compatible'],[group['below'],group['equal']])
    for group in ('coin','utc'):
        for name,total in j['legs'].items():
            additive(total,[i[name] for i in j[group].values()])
    assert sum(r['observations'] for r in j['four'].values())==31
    assert sum(j['four_quote_counts'].values())==31
    assert j['legs']['known']['observations']==sum(j['cap_relative_to_ask'].values())
    assert all(sum(row.values())==31 for row in j['chronology'].values())

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--ledger-dir',type=Path)
    cli.add_argument('--workbook',type=Path)
    args=cli.parse_args()
    j=json.loads(gzip.decompress((ROOT/'trade1_touch_results.json.gz').read_bytes()))
    verify(j)
    if (args.ledger_dir is None)!=(args.workbook is None):
        cli.error('Both original input paths are required for the private reconstruction.')
    if args.ledger_dir is not None:
        assert sha256(args.workbook.read_bytes()).hexdigest()==j['workbook_sha256']
        rebuilt=json.loads(json.dumps(reconstruct(args.ledger_dir,args.workbook)))
        assert rebuilt=={k:v for k,v in j.items() if k not in ('protocol_lf_sha256','workbook_sha256')}
        print('Original order, quote, fill, wallet and workbook records reproduce each group.')
    else:
        print('Public protocol, accounting, subsets and date/asset partitions verified.')

if __name__=='__main__':
    main()
