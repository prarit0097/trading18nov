"""Read the original local journals without modification. Emit only aggregate research counts."""
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import sqlite3

from fill_reference_checks import ACCOUNT, BOOK, ROOT, micros, workbook


def classify(row):
    sig = row['signal']
    assert sig == row['plan']['signal']
    if 'closed_at' not in sig:
        return 'missing_signal', None
    end = sig['closed_at'] * 1_000_000
    staged = micros(row['entry_observed_at'])
    if not 0 <= staged - end < 300_000_000:
        return 'signal_stale_at_staging', None
    quote = row.get('preflight_quote')
    if not quote:
        return 'no_successful_quote', None
    if not row.get('submission_started_at'):
        return 'no_dispatch_timestamp', None
    check = micros(quote['checked_at'])
    dispatch = micros(row['submission_started_at'])
    updated = quote['exchange_timestamp_us']
    if not (0 <= dispatch - end < 300_000_000 and end <= updated and
            0 <= check - updated <= 15_000_000 and staged <= check <= dispatch):
        return 'clock_or_signal_expiry', None
    bid, ask = D(quote['bid']), D(quote['ask'])
    threshold = D(sig['breakout_level'])
    assert 0 < bid <= ask and threshold > 0
    return ('above' if bid > threshold else 'at_or_below'), check


def main():
    rows = json.loads((ACCOUNT/'entries.json').read_bytes())
    by_batch = defaultdict(list)
    for row in rows:
        assert row['plan']['side']=='buy' and row['plan']['contracts']==3
        by_batch[row['batch_id']].append(row)
    groups = sorted(by_batch.values(), key=lambda g: int(g[0]['batch_id'].removeprefix('demo-')))
    assert len(groups)==93 and all(len(g)==len({r['plan']['symbol'] for r in g})==4 for g in groups)
    results = workbook()
    assert len(results)==209
    fields = Counter(); states = Counter(); reasons=Counter(); crossed = Counter()
    baskets=Counter(); won=Counter(); amounts=defaultdict(lambda: defaultdict(D)); active=defaultdict(set)
    quotes_with_raw_response=0
    latest_stage=max(micros(r['entry_observed_at']) for r in rows)
    for i,group in enumerate(groups):
        half='first46' if i<46 else 'last47'
        original_starts=[micros(r['submission_started_at']) for r in group if r.get('submission_started_at')]
        verified=[]; first=min(original_starts, default=None)
        for row in group:
            signal=row['signal']; label,check=classify(row)
            if set(signal)=={'status','reason'}: fields['reason_only']+=1
            else:
                assert set(signal)=={'status','version','entry','breakout_level','rvol','closed_at'}
                fields['closed_bar_summary']+=1
            quote=row.get('preflight_quote')
            if quote:
                fields['saved_preflight_bid_ask']+=1
                quotes_with_raw_response+= bool({'source_sha256','raw_sha256','raw_response'} & set(quote))
            states[half,row['state'],label]+=1
            reasons[half,label]+=1
            if check is None:continue
            verified.append((label,check))
            assert signal['status'] in ('ready','waiting')
            crossed[half,signal['status'],label]+=1
            if row['state']!='filled':continue
            record=results[str(row['order']['id'])]
            assert record['Coin']==row['plan']['symbol'] and record['Batch ID']==row['batch_id'] and record['Filled']==3
            v={k:D(str(record[col])) for k,col in [('gross','Gross P&L $'),('fees','Fees $'),('funding','Funding $'),('net','Net P&L $')]}
            assert abs(v['gross']-v['fees']+v['funding']-v['net'])<D('.0000001')
            won[half,label]+=v['net']>0
            active[half,label].add(i)
            for k,amt in v.items():amounts[half,label][k]+=amt
        if len(verified)==4:
            baskets[half,'four_valid_leg_quotes']+=1
            if all(check<=first for _,check in verified):baskets[half,'four_known_before_first_dispatch']+=1
    with closing(sqlite3.connect((ACCOUNT/'four-ready-quotes.sqlite3').as_uri()+'?mode=ro',uri=True)) as conn:
        captures=[json.loads(b) for b, in conn.execute('SELECT payload FROM observations')]
    before=[c for c in captures if D(str(c['captured_at']))*1_000_000<=latest_stage]
    assert not before
    public={}
    for p in ('bid_breakout_protocol.md','../../crypto_skills/delta_signal.py','../../crypto_skills/trade.py'):
        public[p]=hashlib.sha256((ROOT/p).read_bytes().replace(b'\r\n',b'\n')).hexdigest()
    output={'protocol_and_signal_code_lf_sha256':public,'recorded_fields':dict(fields),
            'raw_response_or_digest_on_saved_quotes':quotes_with_raw_response,
            'independent_candle_snapshots':len(captures),'independent_snapshots_by_last_staging':len(before),
            'original_signal_statuses':dict(Counter(r['signal']['status'] for r in rows)),
            'workbook_sha256':hashlib.sha256(BOOK.read_bytes()).hexdigest(),'halves':{}}
    for h in ['first46','last47']:
        priced={}
        for label in ['above','at_or_below']:
            priced[label]={'leg_states':{s:states[h,s,label] for s in ('filled','unfilled','batch_abandoned')},
                          'distinct_baskets_with_fills':len(active[h,label]),'net_winners':won[h,label],
                          'sum_usd':{k:str(v) for k,v in amounts[h,label].items()}}
        output['halves'][h]={'all_intents':{k:v for (half,k),v in reasons.items() if half==h},
                            'basket_timing':{k:baskets[h,k] for k in ('four_valid_leg_quotes','four_known_before_first_dispatch')},
                            'original_signal_vs_preflight':{f'{s}/{v}':crossed[h,s,v] for s in ('ready','waiting') for v in priced},
                            'outcomes':priced}
    return output


if __name__=='__main__':
    print(json.dumps(main(),indent=2,sort_keys=True))

