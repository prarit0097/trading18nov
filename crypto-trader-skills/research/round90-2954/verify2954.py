"""Verify the publisher's terminal BTC lot against checksummed public data."""

import csv
from datetime import UTC, datetime
from decimal import Decimal as D
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
DAY = 'https://data.binance.vision/data/futures/um/daily'
PIN = 'dcff70ee9a791c692b4a102b90ef28f0f5b7ee8336442bc0db7b8b61925ab070'
PNG = 'ed099604f8541a3a733814fcbcc6391c4d82f3d147bd61ff65ed85ba15c3ba36'


def digest(p):
    return sha256((ROOT/p).read_bytes()).hexdigest()


def at(text):
    return int(datetime.fromisoformat(text).replace(tzinfo=UTC).timestamp()*1000)


def date_of(ms):
    return datetime.fromtimestamp(ms/1000, UTC).isoformat(timespec='milliseconds')


def rows(family, date, receipts):
    kline = family == 'klines'
    name = f'BTCUSDT-{"1m" if kline else family}-{date}.zip'
    expected, remote = (ROOT/f'{name}.CHECKSUM').read_text().split()
    assert remote==name and digest(name)==expected
    href=f'{DAY}/{family}/BTCUSDT/{"1m/" if kline else ""}{name}'
    receipts.append({'url':href,'sha256':expected})
    with ZipFile(ROOT/name) as z, io.TextIOWrapper(z.open(z.namelist()[0]),encoding='ascii') as s:
        yield from csv.DictReader(s)


def main():
    assert digest('pinned2954.md')==PIN and digest('chart2954.png')==PNG
    doc=(ROOT/'pinned2954.md').read_text(encoding='utf8')
    assert all(t in doc for t in ('needshort = input(false', 'default_qty_value = 100',
                                   'needshort == false ? 0 : lot', 'basePeriod: 1h', 'period: 1d'))
    margin=D('4400.5803936')
    qty=D('2.336')
    open_pnl=D('25952.724064')
    entry_price=margin*10/qty
    mark=entry_price+open_pnl/qty
    assert (entry_price,mark)==(D('18838.101'),D('29948'))
    enter=at('2023-01-13T00:00:00')
    snapshot=at('2023-04-13T00:00:00')
    receipts=[]
    entry_minute=next(r for r in rows('klines','2023-01-13',receipts) if int(r['open_time'])==enter)
    assert D(entry_minute['open']) + D('.001') == entry_price
    eligible=[]
    for r in rows('klines','2023-04-13',receipts):
        stamp=int(r['open_time'])
        if 0<=stamp-snapshot<7_200_000 and D(r['low'])<=mark<=D(r['high']):
            eligible.append(stamp)
    hits=[]
    for r in rows('aggTrades','2023-04-13',receipts):
        stamp=int(r['transact_time'])
        if stamp>=snapshot+7_200_000:
            break
        if stamp>=snapshot and D(r['price'])==mark:
            assert stamp//60_000*60_000 in eligible
            hits.append([stamp,int(r['agg_trade_id']),r['is_buyer_maker'],r['quantity']])
    assert hits and 0<hits[0][0]-snapshot<3_600_000
    closeout=D('-1817.107444')
    fees=D('24.740128461')
    estimate=D('23091.300544357')
    difference=estimate-(closeout+open_pnl-fees)
    report={
        'coverage':[[2954,'Pending - terminal ZigZag position verified, weekly and order settings unresolved',
            'The charted 2.336 BTC final lot, 10x margin model, reported unrealized P&L and original 1m opening price reconcile exactly. The first archived trade at the implied mark occurs after the displayed account time. The original short override, weekly pivot timing and closed trades remain unverified.']],
        'results':[], 'source_md_sha256':PIN, 'publisher_chart_sha256':PNG,
        'publisher_chart':'https://www.fmz.com/upload/asset/195b667574c43be95b7.png',
        'publisher':'https://www.fmz.com/strategy/430572',
        'upstream_public_listing':{
            'author_name':'ROBO_Trading', 'script_title':"Noro's ZZ Strategy v1.0",
            'url':'https://www.tradingview.com/script/6VfA6sTZ-noro-s-zz-strategy-v1-0/',
            'note':'TradingView public directory attributes the matching title and crypto scope. Direct public script page returned HTTP 404.'},
        'model':{'displayed_final_quantity_btc':qty, 'assumed_leverage':10, 'native_margin':margin,
                 'implied_entry_price':entry_price, 'reference_open':entry_minute['open'],
                 'first_january_13_minute_utc':date_of(enter), 'assumed_buy_quote_increment':'0.001',
                 'reported_unrealized_pnl':open_pnl,'implied_mark':mark,
                 'displayed_account_update_utc':date_of(snapshot),
                 'first_public_same_price_utc':date_of(hits[0][0]),
                 'first_public_same_price_attribution_is_ambiguous':True,
                 'public_same_price_trades_in_two_hour_window':len(hits),
                 'first_public_same_price_aggregate_id':hits[0][1],
                 'reported_closed_gross':closeout,'reported_fees':fees,'reported_estimated_return':estimate,
                 'unexplained_account_difference':difference, 'reported_fill_events':11},
        'receipts':receipts,
    }
    f=ROOT/'fmz-native-round90-2954-terminal-lot.json'
    f.write_text(json.dumps(report,default=str,indent=2)+'\n',encoding='utf8',newline='\n')
    print(date_of(hits[0][0]),len(hits),entry_price,mark,difference,digest(f.name))


if __name__=='__main__':
    main()
