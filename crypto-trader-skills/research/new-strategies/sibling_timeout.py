"""Check public sibling-time bounds, optionally rebuilding them from original local records."""
import argparse
from collections import Counter
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from statistics import median

from fill_reference_checks import micros

REPORT=Path(__file__).with_name('sibling_timeout_results.json')
THRESHOLDS=(0,1,3,5,10,30,60,300)


def reconstruct(private_directory, book_path):
    from openpyxl import load_workbook
    data=json.loads((private_directory/'ledger.json').read_bytes())
    timers=json.loads((private_directory/'time-exits.json').read_bytes())
    assert data['environment']=='india_testnet'
    with closing(load_workbook(book_path,read_only=True,data_only=True)) as book:
        rows=book['Trades'].values
        labels=next(row for row in rows if row and row[0]=='Coin')
        records=[dict(zip(labels,row)) for row in rows]
    verified={str(r['Entry order ID']):r for r in records if r.get('Verified')=='Yes'}
    fills={str(f['order_id']):f for f in data['raw']['fills']}
    assert len(fills)==len(data['raw']['fills'])==2*len(verified)
    assert set(verified)=={str(t['order_id']) for t in data['trades']}
    reasons=Counter()
    with closing(sqlite3.connect(':memory:')) as db:
        db.execute('create table legs(entry text primary key, cohort text, deadline int, closed int, loss int)')
        for trade in data['trades']:
            key=str(trade['order_id']); row=verified[key]
            assert row['Batch ID']==trade['batch_id'] and row['Coin']==trade['symbol']
            assert row['Filled']==row['Exited']==3 and row['Remaining']==0
            assert len(trade['exit_order_ids'])==1
            start=micros(fills[key]['created_at'])
            end=micros(fills[str(trade['exit_order_ids'][0])]['created_at'])
            deadline=micros(timers[key]['deadline_at'])
            assert deadline-start==600_000_000 and abs(micros(row['Deadline UTC'])-deadline)<1000
            assert abs(micros(row['Last exit fill UTC'])-end)<1000
            assert trade['exit_reason'].replace('_',' ')==row['Exit reason']
            reasons[row['Exit reason']]+=1
            net=Decimal(str(row['Net P&L $']))
            assert abs(net-Decimal(str(trade['net_pnl'])))<Decimal('.0000001')
            db.execute('insert into legs values(?,?,?,?,?)',(key,trade['batch_id'],deadline,end,net<0))
        early,groups=db.execute('select sum(closed<deadline),count(distinct cohort) from legs').fetchone()
        db.execute("""create view room as
                      select a.entry, a.cohort, count(*)+1 as cohort_size,
                             a.deadline-min(b.closed) as room_us,
                             a.deadline-min(case when b.loss then b.closed end) as loss_room_us
                      from legs a join legs b on a.cohort=b.cohort and a.entry<>b.entry
                      group by a.entry,a.cohort,a.deadline""")
        report={'workbook_sha256':sha256(book_path.read_bytes()).hexdigest(),'legs':len(verified),
                'baskets':groups,'actual_early_closes':early,'actual_exit_reasons':dict(reasons),'cohorts':{}}
        for name,condition in [('multi_leg','cohort_size>=2'),('four_leg','cohort_size=4')]:
            rows=list(db.execute('select cohort,room_us,loss_room_us from room where '+condition))
            positive=[us for _,us,_ in rows if us>0]
            counts={}
            for seconds in THRESHOLDS:
                bound=seconds*1_000_000;subset=[r for r in rows if r[1]>bound]
                counts[str(seconds)]={'target_legs':len(subset),'target_baskets':len({r[0] for r in subset}),
                    'target_legs_after_losing_sibling':sum(r[2] is not None and r[2]>bound for r in subset)}
            report['cohorts'][name]={'eligible_legs':len(rows),'eligible_baskets':len({r[0] for r in rows}),
                    'positive_room_median_us':median(positive) if positive else None,
                    'positive_room_max_us':max(positive,default=None),'strict_seconds_remaining':counts}
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--private-directory',type=Path)
    parser.add_argument('--workbook',type=Path)
    args=parser.parse_args()
    report=json.loads(REPORT.read_bytes())
    if args.private_directory is None and args.workbook is None:
        print(json.dumps(report,indent=2))
    elif args.private_directory is None or args.workbook is None:
        parser.error('Supply both local paths to rebuild source aggregates')
    else:
        assert reconstruct(args.private_directory,args.workbook)==report
        print('Matched original workbook digest and all aggregate timing counts.')

