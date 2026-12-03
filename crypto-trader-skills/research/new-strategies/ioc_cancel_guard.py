"""Audit actual downstream fills after a fully cancelled entry IOC, grouped output only."""
from collections import Counter,defaultdict
from datetime import datetime
from decimal import Decimal as D
from pathlib import Path
from statistics import median
import json

from external_fee_effect import BOOK, private_aggregate, workbook_rows

DIR=Path(__file__).resolve().parents[2]/"runs/trade1"
CORE={"BTCUSD","ETHUSD","SOLUSD","XRPUSD"}
METRICS=("gross","fee","funding","net")


def dt(x):
    return datetime.fromisoformat(x)


def moneygroup(trades):
    sums={k:sum((r[k] for r in trades),D(0)) for k in METRICS}
    return {"legs":len(trades),"win_legs":sum(r["net"]>0 for r in trades),**sums}


def compare(batches):
    rec={}
    for label in ("observed","stop_after_cancel"):
        groups=[g[label] for g in batches]
        rows=[r for group in groups for r in group]
        rec[label]=dict(**moneygroup(rows),attempts=len(groups),active_batches=sum(bool(g) for g in groups),
            win_batches=sum(sum(r["net"] for r in g)>0 for g in groups),four_filled=sum(len(g)==4 for g in groups),
            partial_filled=sum(0<len(g)<4 for g in groups))
    rec['downstream']=moneygroup([r for g in batches for r in g['downstream']])
    return rec


def audit():
    ledger=json.loads((DIR/'ledger.json').read_bytes())
    intents=json.loads((DIR/'entries.json').read_bytes())
    rows=workbook_rows(BOOK)
    checked=private_aggregate(DIR/'ledger.json',BOOK)['all']
    fills={str(f['id']):f for f in ledger['raw']['fills']}
    trades={str(r['order_id']):r for r in ledger['trades']}
    assert len(fills)==418 and set(trades)==set(rows)
    groups=defaultdict(list)
    for intent in intents:groups[intent['batch_id']].append(intent)
    assert len(groups)==93 and len(intents)==372
    decisions=[]; submitted=Counter(); cancel_by=Counter(); slot0=Counter(); proof=Counter()
    lag=[]; count=Counter(); seen=set(); removed_ids=set()
    for gid,group in sorted(groups.items()):
        group=sorted(group,key=lambda x:x['batch_slot'])
        assert [i['batch_slot'] for i in group]==[1,2,3,4] and len({i['plan']['symbol'] for i in group})==4
        first=None; alltrades=[]; retained=[]; later=[]; later_sent=0
        for i in group:
            st=i['state'];order=i.get('order')
            if st=='batch_abandoned':
                assert not order
                count['unsubmitted']+=1
                continue
            assert order['size']==3 and order['time_in_force']=='ioc' and order['order_type']=='limit_order' and order['side']=='buy'
            assert order['product_symbol']==i['plan']['symbol'] and order['client_order_id']==i['client_order_id']
            symbol=order['product_symbol']
            count['submitted']+=1;submitted[st]+=1
            if first is not None:
                delta=(dt(order['created_at'])-dt(first['order']['updated_at'])).total_seconds()
                # Same exchange clock and original static slot order.
                assert delta>0
                later_sent+=1;lag.append(delta)
                proof['later_exchange_orders']+=1
                if i.get('submission_started_at'):
                    proof['later_local_dispatch_timestamps']+=1
                    if dt(i['submission_started_at'])>dt(first['order']['updated_at']):
                        proof['later_local_clock_after_exchange_final']+=1
                if 'response_received_at' in first or 'acknowledged_at' in first:
                    proof['explicit_local_cancel_ack']+=1
            if st=='unfilled':
                assert order['state']=='cancelled' and order['unfilled_size']==3 and order['cancellation_reason']=='order_size_not_available_in_orderbook'
                assert str(order['id']) not in trades
                cancel_by[symbol]+=1
                if first is None:first=i;slot0[i['batch_slot']]+=1
                continue
            assert st=='filled' and order['state']=='closed' and order['unfilled_size']==0
            oid=str(order['id']);assert oid not in seen;seen.add(oid)
            trade=trades[oid];r=rows[oid]
            assert trade['batch_id']==gid==r['Batch ID'] and trade['batch_slot']==i['batch_slot'] and trade['filled_contracts']==trade['exited_contracts']==3
            source=[fills[str(k)] for k in trade['fill_ids']]
            assert len(source)==2
            buy,sell=sorted(source,key=lambda v:dt(v['created_at']))
            assert buy['side']=='buy' and str(buy['order_id'])==oid and sell['side']=='sell' and str(order['average_fill_price'])==str(buy['price'])
            gross=(D(sell['price'])-D(buy['price']))*3*D(str(trade['contract_value']))
            fee=sum(D(str(f['commission'])) for f in source)
            fund=D(str(trade['funding']));net=gross-fee+fund
            assert net==D(str(trade['net_pnl'])) and abs(net-D(str(r['Net P&L $'])))<=D('.00000001')
            leg=dict(symbol=symbol,gross=gross,fee=fee,funding=fund,net=net)
            alltrades.append(leg)
            if first is None:retained.append(leg)
            else:
                later.append(leg)
                removed_ids.add(oid)
        count['batches_with_cancel']+=int(first is not None)
        count['batches_later_sent']+=bool(later_sent)
        count['batches_later_filled']+=bool(later)
        count['later_also_cancelled']+=later_sent-len(later)
        count['changed_partial_wholly_removed']+=bool(later) and not retained
        count['changed_partial_with_prior']+=bool(later) and bool(retained)
        decisions.append(dict(observed=alltrades,stop_after_cancel=retained,downstream=later,
            core={i['plan']['symbol'] for i in group}==CORE))
    assert seen==set(rows)
    # Independent set comparison: use only terminal venue order timestamps and
    # re-read the original workbook totals for the skipped proxy, without slots.
    independently_removed=set()
    for group in groups.values():
        rejected=[dt(i['order']['updated_at']) for i in group if i['state']=='unfilled']
        if not rejected:
            continue
        independently_removed.update(str(i['order']['id']) for i in group if i['state']=='filled' and dt(i['order']['created_at'])>min(rejected))
    assert independently_removed==removed_ids
    rounded=sum(D(str(rows[k]['Net P&L $'])) for k in independently_removed)
    underlying=sum(r['net'] for g in decisions for r in g['downstream'])
    assert abs(rounded-underlying)<D('.000001')
    proof['explicit_local_cancel_ack']+=0
    allgroup=compare(decisions)
    assert allgroup['observed']['net']==D(checked['net'])
    assert allgroup['observed']['legs']==allgroup['stop_after_cancel']['legs']+allgroup['downstream']['legs']
    for k in METRICS:
        assert allgroup['observed'][k]==allgroup['stop_after_cancel'][k]+allgroup['downstream'][k]
    return dict(total=allgroup,earlier_46=compare(decisions[:46]),later_47=compare(decisions[46:]),
        original_core_4=compare([g for g in decisions if g['core']]),count=count,submitted=submitted,
        cancel_symbol=cancel_by,first_cancel_slot=slot0,timestamp_evidence=proof,
        exchange_gap_seconds=dict(min=min(lag),median=median(lag),max=max(lag)))


if __name__=='__main__':
    print(json.dumps(audit(),default=str,indent=2))
