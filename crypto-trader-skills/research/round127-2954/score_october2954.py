from datetime import datetime
from decimal import Decimal as D, ROUND_DOWN
from hashlib import file_digest
import csv
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile

evidence, market, funding_data, api = map(Path, sys.argv[1:])
def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream,'sha256').hexdigest()
def content(path):
    with ZipFile(path) as z,z.open(z.namelist()[0]) as member:
        yield from csv.DictReader(io.TextIOWrapper(member,encoding='ascii'))
def millis(value):
    return int(datetime.fromisoformat(value).timestamp()*1000)

plan=evidence/'october-gap-plan.json'
baseline=evidence/'gap-archive-plan.json'
raw=evidence/'october-gap-causal-books.json'
group=json.loads(raw.read_bytes())
case,=group['observations']
assert digest(plan)==group['plan_sha256']
base_selection=json.loads(baseline.read_bytes())
child_selection=json.loads(plan.read_bytes())
cohorts=json.loads((evidence/'gap-candidates.json').read_bytes())['cohorts']
reviewed={r['entry'] for r in base_selection['planned']}
earliest_skipped=next(r for r in cohorts if r['entry'] not in reviewed)
child,=child_selection['planned']
assert all(child[k]==v for k,v in earliest_skipped.items())
assert child['entry']==case['candidate']['entry']
assert child['files']==[f for f in base_selection['inventory'] if f['date'] in (child['entry'],child['exit'])]
unused_budget=base_selection['budget_bytes']-sum(x['bytes'] for x in base_selection['planned'] if x['entry']<child['entry'])
assert unused_budget<child['bytes']<=base_selection['budget_bytes']
assert case['full_pair'] and D(case['candidate']['min_margin_to_sell_stop'])>0
entry,exit_=(case[k] for k in ('entry','exit'))
entry_ms,exit_ms=(x['cutoff_ms'] for x in (entry,exit_))
assert (entry_ms,exit_ms)==(1696204800071,1696809600061)
assert millis(case['candidate']['authored_to_date']+'T23:59:00+00:00')+24*3600000+60000==exit_ms//86400000*86400000
qty=D(case['size_btc'])
start=D(50000)
crosschecks={}
for label, leg, side, px_field, qty_field in (
    ('entry',entry,'false','best_ask_price','best_ask_qty'),
    ('exit',exit_,'true','best_bid_price','best_bid_qty'),
):
    q,t=(leg['archive_receipts'][k] for k in ('bookTicker','aggTrades'))
    qfile,tfile=(market/d['name'] for d in (q,t))
    assert digest(qfile)==q['sha256'] and digest(tfile)==t['sha256']
    first=next(content(tfile))
    cut=leg['cutoff_ms']
    assert int(first['transact_time'])+40==cut
    if label=='entry':
        assert D(first['price'])>=D(case['candidate']['entry_threshold'])
    quotes=[]
    for row in content(qfile):
        event,txn=(int(row[k]) for k in ('event_time','transaction_time'))
        if event>cut+2000:
            break
        if txn<=cut:
            quotes.append((int(row['update_id']),event,txn,D(row[px_field]),D(row[qty_field])))
    ordinary=max(q for q in quotes if q[1]<=cut)
    txn_only=max(quotes)
    assert ordinary[:3]==(leg['quote']['update_id'],leg['quote']['event_ms'],leg['quote']['transaction_ms'])
    assert ordinary[3]==txn_only[3]==D(leg['touch'])
    assert ordinary[4]==D(leg['eligibility_qty'])
    for quote in (ordinary,txn_only):
        assert quote[4]>=qty
        for trade in content(tfile):
            trade_ms=int(trade['transact_time'])
            if trade_ms>cut:break
            if trade_ms>=quote[2] and trade['is_buyer_maker']==side:
                raise AssertionError(('signed aggressor at transaction boundary',label,trade_ms,trade['price']))
    crosschecks[label]={
        'both_clock_quote': [str(x) for x in ordinary],
        'transaction_only_quote': [str(x) for x in txn_only],
        'same_price_and_full_liquidity':True,
        'qty':str(qty),
    }

p0,p1=(D(x['touch']) for x in (entry,exit_))
assert (start/p0).quantize(D('.001'),rounding=ROUND_DOWN)==qty
mark=funding_data/'mark-BTCUSDT-1m-2023-10.zip'
funding=funding_data/'BTCUSDT-fundingRate-2023-10.zip'
for path in (mark,funding):
    assert digest(path)==path.with_suffix('.zip.CHECKSUM').read_text().split()[0]
minute={}
for row in content(mark):
    t=int(row['open_time'])
    lo,hi,op,cl=(D(row[k]) for k in ('low','high','open','close'))
    assert int(row['close_time'])==t+59999 and 0<lo<=min(op,cl)<=max(op,cl)<=hi
    minute[t]=(op,hi,lo,cl)
assert list(minute)==list(range(1696118400000,1698796800000,60000))
rates={}
for row in content(funding):
    t=int(row['calc_time'])
    assert int(row['funding_interval_hours'])==8 and t not in rates
    rates[t]=D(row['last_funding_rate'])
samples={int(r['fundingTime']):r for r in json.loads(api.read_bytes())}
assert all(r['symbol']=='BTCUSDT' and D(r['fundingRate'])==rates[t] for t,r in samples.items() if t in rates)
min_mark=min(v[2] for t,v in minute.items() if entry_ms<=t+59999 and t<=exit_ms)
assert qty*p0<=start and min_mark>p0*D('.90')
events={}
for t,v in rates.items():
    if not entry_ms-15000<=t<=exit_ms+15000:continue
    assert t in samples
    price=D(samples[t]['markPrice']) if samples[t]['markPrice'] else None
    op,hi,lo,_=minute[t//60000*60000]
    value=-qty*v*(price if price is not None else op)
    low,high=sorted((-qty*v*lo,-qty*v*hi)) if price is None else (value,value)
    hold=entry_ms<t<exit_ms
    near=min(abs(t-entry_ms),abs(t-exit_ms))<=15000
    events[t]={'rate':str(v),'mark':str(price if price is not None else op),
        'mark_source':'settlement mark' if price is not None else 'official minute mark open',
        'held':hold,'within_15_seconds':near,'cashflow':str(value),
        'cashflow_range':[str(low),str(high)]}
assert len(events)>=21 and len(events)<=23
funding_cash=sum(D(r['cashflow']) for r in events.values() if r['held'])
funding_low=sum(min(D(0),D(r['cashflow_range'][0])) if r['within_15_seconds']
                else D(r['cashflow_range'][0]) for r in events.values() if r['held'] or r['within_15_seconds'])
funding_high=sum(max(D(0),D(r['cashflow_range'][1])) if r['within_15_seconds']
                else D(r['cashflow_range'][1]) for r in events.values() if r['held'] or r['within_15_seconds'])
gross=qty*(p1-p0)
entry_fee,exit_fee=p0*qty*D('.0004'),p1*qty*D('.0004')
fee=entry_fee+exit_fee
after=gross-fee
net=after+funding_cash
margin=p0*qty*D('.10')
assert margin+entry_fee<start and qty*p0+qty*p0*D('.0005')<=start and funding_low<=funding_cash<=funding_high
assert net<0
marks={t+59999:v[3] for t,v in minute.items() if entry_ms<t+59999<exit_ms}
timeline=sorted(marks.keys()|{t for t,r in events.items() if r['held']}|{entry_ms,exit_ms})
peak=[start]*3
dd=[D(0)]*3
pct=D(0)
cash=D(0)
last=p0
for t in timeline:
    last=marks.get(t,last)
    value=gross if t==exit_ms else qty*(last-p0)
    if t in events and events[t]['held']:
        cash+=D(events[t]['cashflow'])
    fee_to_date=fee if t==exit_ms else entry_fee
    for i, wallet in enumerate((start+value,start+value-fee_to_date,start+value-fee_to_date+cash)):
        peak[i]=max(peak[i],wallet)
        dd[i]=max(dd[i],peak[i]-wallet)
        if i==2:
            pct=max(pct,(peak[i]-wallet)/peak[i])
assert cash==funding_cash
score={'id':2954,'period':'2023-10-02 to 2023-10-09 UTC','group':'Pine / ZigZag opening-gap model',
       'market':'Binance USD-M BTCUSDT perpetual','quote_currency':'USDT','exit':'Authored To Date market close',
       'trades':1,'unsettled':0,'gross_wins':int(gross>0),'fee_wins':int(after>0),'net_wins':int(net>0),
       'gross':float(gross),'fees':float(fee),'after_fees':float(after),'execution':0.0,'funding':float(funding_cash),
       'net':float(net),'gross_dd':float(max(D(0),-gross)),'fee_dd':float(max(D(0),-after)),
       'net_dd':float(max(D(0),-net)),'net_dd_pct':float(max(D(0),-net)/start),
       'realized_gross':float(gross),'realized_after_fees':float(after),'realized_net':float(net),
       'interval':'1d decision / 40 ms model','archive_interval':'Trade and BBO events / 1m marks',
       'order_family':'Stop entry + date-based close','pine_source_version':2}
comparisons={'gross_pnl_usdt':gross,'commission_usdt':fee,'after_fee_pnl_usdt':after,'funding_pnl_usdt':funding_cash,
             'net_pnl_usdt':net,'sampled_marked_drawdown_usdt':dd[2],'sampled_marked_drawdown_fraction':pct}
independent4=evidence/'october2954-official-4bp.json'
independent5=evidence/'october2954-official-5bp.json'
different=json.loads(independent4.read_bytes())
assert all(abs(D(different[field])-value)<D('1e-21') for field,value in comparisons.items())
assert D(json.loads(independent5.read_bytes())['net_pnl_usdt'])==gross-qty*(p0+p1)*D('.0005')+funding_cash
report={'id':2954,'coverage':[[2954,'Tested · full historical BTC opening-gap cycle',
         'The separately budgeted October 2–9 window with authored weekly and To Date controls modeled one fully closed 1.786 BTC long. Both exchange-clock price rules give the same fills. Gross, modeled fees, historical funding and realized drawdown are linked to the verified row. The separate evidence also reports minute-mark drawdown. Three other windows remain diagnostic.']],
        'results':[score],'qualifying_case_sha256':digest(raw),'child_plan_sha256':digest(plan),
        'initial_prequote_screen_sha256':digest(baseline),
        'independent_review_sha256':{p.name:digest(p) for p in (independent4,independent5,evidence/'october2954-chronology-audit.json')},'fee_model_rate':'0.0004','fee_sensitivity_rate':'0.0005',
        'net_at_5_bp_usdt':str(gross-qty*(p0+p1)*D('.0005')+funding_cash),
        'minimum_held_mark':str(min_mark),'entry_initial_margin_10pct':str(margin),
        'drawdown_model':'Workbook uses realized P&L at the close. This report also retains sampled peak-to-valley drawdown from the official minute marks, fill fees and funding events.',
        'sampled_marked_drawdown':{'gross_usdt':str(dd[0]),'after_fees_usdt':str(dd[1]),'net_usdt':str(dd[2]),'net_fraction':str(pct)},
        'funding_archive_sha256':digest(funding),'mark_archive_sha256':digest(mark),
        'prior_funding_api_sha256':digest(api),'funding_events':events,
        'funding_combined_sensitivity_usdt':[str(funding_low),str(funding_high)],
        'net_combined_sensitivity_usdt':[str(after+funding_low),str(after+funding_high)],
        'clock_sensitivity':crosschecks,'position_start_btc':'0','position_end_btc':'0',
        'terminal_equity_usdt':str(start+net),'realized_drawdown_usdt':str(max(D(0),-net)),
        'scope':'Independent historical Binance model using published strategy controls. Original FMZ broker performance and real execution were not attested.'}
(evidence/'round127-2954-october-workbook-result.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print({k:score[k] for k in ('gross','fees','after_fees','funding','net','net_dd','net_dd_pct')},flush=True)
print('Sampled marked drawdown',report['sampled_marked_drawdown'],flush=True)


