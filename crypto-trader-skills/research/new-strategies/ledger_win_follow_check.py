"""Verify aggregate results offline; explicit local input enables the full fill-to-wallet reconstruction."""
import argparse
import hashlib
import json
from collections import defaultdict
from decimal import Decimal as D
from datetime import datetime, timezone, timedelta
from itertools import permutations
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SIGNS = ('win', 'nonwin', 'no_prior', 'unavailable')
COUNTS = ('baskets', 'legs', 'winning_baskets')
AMOUNTS = ('gross', 'fees', 'funding', 'net')

def aggregate_check(result):
    protocol = (ROOT/'ledger_win_follow_protocol.md').read_bytes().replace(b'\r\n', b'\n')
    assert hashlib.sha256(protocol).hexdigest() == result['protocol_lf_sha256']
    for group in (result['pooled'], result['exact_four'], *result['UTC_segments'].values()):
        for row in group.values():
            assert 0 <= row['winning_baskets'] <= row['baskets'] <= row['legs']
            assert D(row['gross']) - D(row['fees']) + D(row['funding']) == D(row['net'])
        for field in (*COUNTS, *AMOUNTS):
            assert sum(D(group[s][field]) for s in SIGNS) == D(group['all'][field])
    for s in ('all', *SIGNS):
        for field in (*COUNTS, *AMOUNTS):
            assert sum(D(group[s][field]) for group in result['UTC_segments'].values()) == D(result['pooled'][s][field])
    summary = result['pooled']['all']
    assert summary['baskets'] == 65 and summary['legs'] == 209 and result['IST_days'] == 1
    assert result['source_reconciled']['wallet_rows'] == {'cashflow':208,'commission':418,'funding':6}

def reconstruct(account_dir, workbook):
    import fill_reference_checks as original
    from fill_reference_checks import load_legs, micros
    ACCOUNT = account_dir
    original.ACCOUNT = account_dir
    original.BOOK = workbook
    L,receipt=load_legs();q=json.loads((ACCOUNT/'ledger.json').read_bytes())['raw']['transactions']
    cash=defaultdict(list);f=defaultdict(list)
    for x in q:
     a=x['meta_data'];s=a['product_symbol'];ts=micros(x['created_at']);amt=D(x['amount'])
     if x['transaction_type']=='cashflow':cash[(s,D(a['entry_price']),D(a['exit_price']),D(a['position_size']),amt)].append(ts)
     elif x['transaction_type']=='funding':f[s].append((ts,amt))
    applied={}
    for k,times in cash.items():
     legs=[r for r in L if (r['s'],r['px0'],r['px1'],D(3),r['expected']['gross'])==k]
     assert len(times)==len(legs)
     # A realized settlement cannot precede the execution that generated it.
     assignment=[q for q in permutations(times) if all(end_t>=r['end'] for r,end_t in zip(legs,q))]
     assert len(assignment)==1
     for leg,settle in zip(legs,assignment[0]):applied[(leg['batch'],leg['s'])]=settle
    batches=defaultdict(list);used=set()
    for r in L:
     b,s,end=r['batch'],r['s'],r['end']; vals=r['expected'];ready=max(end,r['posted'])
     if vals['gross']:
      times=cash[(s,r['px0'],r['px1'],D(3),vals['gross'])]
      assert times
      # The portfolio-wide exchange ordering constraint identified one unique assignment.
      ready=max(ready,applied[(b,s)])
     fund=[(ts,m) for ts,m in f[s] if m==vals['funding'] and m!=0]
     assert not vals['funding'] or len(fund)==1
     assert sum(m for ts,m in fund)==vals['funding']
     for t,m in fund:assert (s,t) not in used;used.add((s,t));ready=max(ready,t)
     batches[b].append((ready*1000,s,vals))
    assert len(used)==sum(map(len,f.values()))
    obs=[];last=None
    for b,ls in sorted(batches.items()):
     total={field:sum(x[2][field] for x in ls) for field in ['net','gross','fees','funding']}
     state='no_prior' if last is None else 'unavailable' if last[0]>=b else 'win' if last[1]>0 else 'nonwin'
     obs.append(dict(t=b,status=state,four={x[1] for x in ls}=={'BTCUSD','ETHUSD','SOLUSD','XRPUSD'},n=len(ls),**total))
     last=(max(x[0] for x in ls),total['net'])
    def summarise(where):
     ls=[x for x in obs if where(x)];out={}
     for key in ('all','win','nonwin','no_prior','unavailable'):
      z=[x for x in ls if key=='all' or x['status']==key]
      out[key]={'baskets':len(z),'legs':sum(x['n'] for x in z),'winning_baskets':sum(x['net']>0 for x in z),**{f:str(sum((x[f] for x in z),D(0))) for f in ['gross','fees','funding','net']}}
     return out
    dates=lambda x:datetime.fromtimestamp(x['t']//10**9,timezone.utc)
    out={'pooled':summarise(lambda x:True),'exact_four':summarise(lambda x:x['four']),'UTC_segments':{day:summarise(lambda x:dates(x).date().isoformat()==day) for day in sorted({dates(x).date().isoformat() for x in obs})},'IST_days':len({dates(x).astimezone(timezone(timedelta(hours=5,minutes=30))).date() for x in obs}),'source_reconciled':{'wallet_rows':receipt['wallet_rows'],'verified_legs':len(L),'funding_rows_matched':len(used),'nonunique_cashflow_keys':sum(len(x)>1 for x in cash.values())}}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ledger-dir', type=Path, help='Directory containing original verified ledger, entries and time-exit JSON.')
    parser.add_argument('--workbook', type=Path, help='Matching trade1 Excel workbook.')
    args = parser.parse_args()
    result = json.loads((ROOT/'ledger_win_follow_results.json').read_bytes())
    aggregate_check(result)
    if (args.ledger_dir is None) != (args.workbook is None):
        parser.error('--ledger-dir and --workbook must be supplied together')
    if args.ledger_dir is not None:
        assert hashlib.sha256(args.workbook.read_bytes()).hexdigest() == result['workbook_sha256']
        underlying = reconstruct(args.ledger_dir, args.workbook)
        assert underlying == {k:v for k,v in result.items() if k not in ('workbook_sha256','protocol_lf_sha256')}
        print('Verified 209 original legs, wallet postings and 64 prior-basket comparisons.')
    else:
        print('Verified public aggregate accounting and calendar totals.')

if __name__ == '__main__':
    main()
