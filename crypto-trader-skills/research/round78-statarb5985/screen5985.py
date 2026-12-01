import asyncio
import bisect
import csv
import gzip
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal as D, ROUND_CEILING
from hashlib import file_digest
from pathlib import Path
from types import SimpleNamespace as NS
from zipfile import ZipFile

import pandas as pd


ROOT = Path(__file__).resolve().parent
OLDER = ROOT.parent.parent / 'round71' / 'statarb5985'
sys.dont_write_bytecode = True
sys.path.insert(0, str(OLDER))
import verify_r71_statarb5985 as r71


REFRESH = 30
HOLD = 120
US = 1_000_000
ORDER_ACK = 250_000


def write(name, value):
    (ROOT/name).write_text(json.dumps(value,indent=2,default=str)+'\n',encoding='utf8')


def checked_data(date, day):
    candles, sampled, files = {}, {}, {}
    for asset in ('BTC','ETH'):
        symbol = asset+'USDT'
        pair = asset+'-USDT'
        archive = ROOT / f'{symbol}-1m-{date}.zip'
        sha = archive.with_suffix('.zip.CHECKSUM').read_text().split()[0]
        assert archive_hash(archive) == sha
        with ZipFile(archive) as z, z.open(z.namelist()[0]) as stream:
            rows = list(csv.DictReader(line.decode('ascii') for line in stream))
        ts = [int(r['open_time'])//1000 for r in rows]
        assert ts == list(range(day,day+86400,60))
        assert all(int(r['close_time'])==int(r['open_time'])+59999 for r in rows)
        candles[pair] = pd.DataFrame({'timestamp':ts,'close':[float(r['close']) for r in rows]})
        qpath = ROOT / f'{date}-{symbol}-quotes.csv.gz'
        points, prior = {}, None
        cut = iter(range(day+300*60,day+86400,60))
        t = next(cut)
        with gzip.open(qpath,'rt',newline='') as stream:
            for row in csv.DictReader(stream):
                ex,rec=int(row['timestamp']),int(row['local_timestamp'])
                assert ex<=rec and row['symbol']==symbol and row['exchange']=='binance-futures'
                while t is not None and t*US<rec:
                    assert prior and prior[1]<=t*US
                    points[t]=prior
                    t=next(cut,None)
                if t is None:
                    break
                prior=(ex,rec,row['bid_price'],row['ask_price'])
        assert len(points)==1140
        sampled[pair]=points
        files[pair]={'candle_zip_sha':sha,'quote_sha':archive_hash(qpath),'trade_sha':archive_hash(ROOT / f'{date}-{symbol}-trades.csv.gz')}
    return candles,sampled,files


def archive_hash(file):
    with file.open('rb') as stream:
        return file_digest(stream,'sha256').hexdigest()


async def init(extra_date=None):
    b = r71.base_verifier(OLDER/'verify_statarb5985.py')
    env, _, published = b.runtime(OLDER)
    r71.bind_lifecycle(b,env,OLDER)
    manifest = r71.market_assets(b)
    rules, _ = await b.rule_data(OLDER)
    if extra_date:
        b.DAY=int(datetime.fromisoformat(extra_date).replace(tzinfo=timezone.utc).timestamp())
        candles,sampled,manifest = checked_data(extra_date,b.DAY)
        funding = {}
        sizing={}
        for pair in r71.PAIRS:
            ex,visible,bid,ask=sampled[pair][b.DAY+300*60]
            mid=(D(bid)+D(ask))/2
            rule=rules[pair]
            step=rule.min_base_amount_increment
            min_lmt=r71.qfloor(mid*(1-published.quoter_spread),rule.min_price_increment)
            raw=rule.min_notional_size/min_lmt
            qty=max(rule.min_order_size,(raw/step).to_integral_value(rounding=ROUND_CEILING)*step)
            sizing[pair]={'mid':mid,'known_us':visible,'required_quote_ceiling_usdt':(qty*mid).to_integral_value(rounding=ROUND_CEILING)}
        quote=max(h['required_quote_ceiling_usdt'] for h in sizing.values())
        params={'id':'late-archive-rules-pinned','connector_pair_dominant':b.ConnectorPair(connector_name='binance_perpetual',trading_pair='BTC-USDT'),
                'connector_pair_hedge':b.ConnectorPair(connector_name='binance_perpetual',trading_pair='ETH-USDT'),
                'min_amount_quote':quote,'total_amount_quote':quote*2}
    else:
        candles,funding,sampled,_=b.feed_data(OLDER,b.market_manifest())
        sizing, params = r71.minimum_parameters(b,published,sampled,rules)
    params.update(quoter_refresh=REFRESH,quoter_cooldown=HOLD)
    config = env['StatArbConfig'](**params)
    connector = env['PerpetualDerivativePyBase'](rules,[env['OrderType'].LIMIT_MAKER])
    provider = b.ReplayProvider(connector,candles,sampled)
    provider.dominant, provider.hedge = config.connector_pair_dominant,config.connector_pair_hedge
    controller = env['StatArb'](config,market_data_provider=provider)
    return b,env,manifest,candles,funding,rules,sizing,config,connector,provider,controller


def extra_tape(date, kind, pair, windows):
    rows=[]
    symbol=pair.replace('-','')
    left=[r[0] for r in windows]
    with gzip.open(ROOT / f'{date}-{symbol}-{kind}.csv.gz','rt',newline='') as stream:
        for r in csv.DictReader(stream):
            ex,received=int(r['timestamp']),int(r['local_timestamp'])
            if received>windows[-1][1]:
                break
            ix=bisect.bisect_right(left,received)-1
            if ix<0 or received>windows[ix][1]:
                continue
            assert ex<=received and r['symbol']==symbol and r['exchange']=='binance-futures'
            if kind=='quotes':
                rows.append((received,D(r['bid_price']),D(r['ask_price']),D(r['bid_amount']),D(r['ask_amount'])))
            else:
                rows.append((received,ex,r['side'],D(r['price']),D(r['amount']),int(r['id'])))
    return [x[0] for x in rows],rows


async def main():
    extra_date=sys.argv[1] if len(sys.argv)>1 else None
    b,env,manifest,candles,funding,rules,sizing,cfg,connector,provider,controller = await init(extra_date)
    probes = {}
    for n in range(300,1440):
        t = b.DAY+n*60
        provider.now=t
        await controller.update_processed_data()
        if controller.processed_data['signal']:
            actions=controller.determine_executor_actions()
            probes[t]=(int(controller.processed_data['signal']),controller.processed_data['z_score'],[a.executor_config for a in actions])
    if not extra_date:
        assert len(probes)==102
    windows=[((t-2)*US,(t+HOLD+3)*US) for t in probes]
    pull=(lambda k,p: extra_tape(extra_date,k,p,windows)) if extra_date else (lambda k,p:r71.tick_tape(b,OLDER,manifest,k,p,windows))
    books={p:pull('quotes',p) for p in r71.PAIRS}
    prints={p:pull('trades',p) for p in r71.PAIRS}
    rows=[]
    summary=Counter()
    for t, (signal,z,orders) in probes.items():
        samples=[]
        for spec in orders:
            p,side=spec.trading_pair,spec.side.name
            rules_here=rules[p]
            ready=r71.latest(books[p],t*US+US)
            issued=min(spec.entry_price,ready[1]) if side=='BUY' else max(spec.entry_price,ready[2])
            price=r71.qfloor(issued,rules_here.min_price_increment)
            qty=r71.qfloor(spec.amount,rules_here.min_base_amount_increment)
            candidate={'side':side,'pair':p,'entry_limit':price,'quantity':qty,'allowed':False}
            samples.append(candidate)
            if qty < rules_here.min_order_size or qty*price < rules_here.min_notional_size:
                candidate['missing']='minimum admission'
                continue
            ack=t*US+US+ORDER_ACK
            if r71.crosses(r71.latest(books[p],ack),side,price):
                candidate['missing']='post-only entry crosses'
                continue
            maker=r71.capacity(prints[p],ack,(t+REFRESH)*US,side,price,qty)
            if maker is None:
                candidate['missing']='no full signed entry before refresh'
                continue
            tp_mount=((maker['local_receipt_us']+US-1)//US)*US
            tp_book=r71.latest(books[p],tp_mount)
            own=NS(config=spec,entry_price=price,get_price=lambda _c,_p,price_type:tp_book[2 if price_type.name=='BestAsk' else 1])
            tp=r71.qfloor(env['take_profit_price'].fget(own),rules_here.min_price_increment)
            out_side='SELL' if side=='BUY' else 'BUY'
            tp_ack=tp_mount+ORDER_ACK
            candidate.update(entry=maker,entry_ack=ack,tp_price=tp,tp_ack=tp_ack)
            if r71.crosses(r71.latest(books[p],tp_ack),out_side,tp):
                candidate['missing']='post-only TP crosses'
                continue
            out=r71.capacity(prints[p],tp_ack,(t+HOLD)*US,out_side,tp,qty)
            if out is None:
                candidate['missing']='no full signed TP before hold'
                continue
            candidate.update(allowed=True,exit=out)
        parent={'timestamp':t,'signal':signal,'z':z,'legs':samples}
        rows.append(parent)
        filled_legs=sum('entry' in x for x in samples)
        closed=sum(x['allowed'] for x in samples)
        summary[(filled_legs,closed)]+=1
    exact_candidates=[r for r in rows if len(r['legs'])==2 and all(x['allowed'] for x in r['legs'])]
    write(f'{extra_date}-screen5985.json' if extra_date else 'screen5985.json',{'params':cfg.model_dump(mode='json'),'sizing':sizing,'probes':len(probes),
                             'day':extra_date or '2026-11-01','data_receipts':manifest,
                             'count_matrix_exp':[{ 'entered_leg_count':e,'exited_leg_count':x,'count':q} for (e,x),q in sorted(summary.items())],
                             'all_candidates':exact_candidates,'all_windows':rows})
    print('Pair screen',summary,'possible matched two-leg cycles',len(exact_candidates),flush=True)
    for r in exact_candidates[:4]: print(r,flush=True)


if __name__ == '__main__':
    asyncio.run(main())
