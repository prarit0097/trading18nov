import json
from decimal import Decimal as D

from replay5982 import GROUP, OLDER, PINS, ROOT, hash_file, prior


NAME = 'nonpine-round78-hummingbot-pmmister-5982'
DAY = '2026-11-01'


def read(name):
    return json.loads((ROOT / name).read_bytes())


def write(name, doc):
    (ROOT / name).write_text(json.dumps(doc,indent=2)+'\n',encoding='utf8')


def main():
    checked = read('verified5982.json')
    assert hash_file(ROOT / 'verified5982.json') == hash_file(ROOT / 'verified5982-repeat.json')
    btc, eth = read('BTC-source5982.json'), read('ETH-source5982.json')
    baseline_path = OLDER / 'nonpine-round65-hummingbot-pmmister-5982.json'
    baseline = json.loads(baseline_path.read_bytes())
    gross, fee, net = (D(checked['realized_matched'][key]) for key in ('gross_usdt','fees_usdt','net_usdt'))
    assert gross-fee == net and btc['terminal']['status']=='TAKE_PROFIT' and eth['terminal']['status']=='POSITION_HOLD'
    row = {'id':5982, 'group':'Hummingbot V2 PMMister / Binance BTC budget alternate',
           'market':'Binance BTC-USDT spot', 'quote_currency':'USDT',
           'period':'2026-11-01 01:52:46–01:54:14 UTC',
           'exit':'Original maker take-profit closes the fee-adjusted 0.00011 BTC connector lot before the position-hold deadline.',
           'interval':'1 s controller/executor clock, 25 ms modeled placement and cancellation',
           'trades':1,'unsettled':0,'gross_wins':int(gross>0),'fee_wins':int(net>0),'net_wins':int(net>0),
           'gross':float(gross),'fees':float(fee),'after_fees':float(net),'net':float(net),'execution':0,'funding':0,
           'gross_dd':float(max(0,-gross)),'fee_dd':float(max(0,-net)),'net_dd':float(max(0,-net)),'net_dd_pct':float(max(0,-net)/200),
           'realized_gross':float(gross),'realized_after_fees':float(net),'realized_net':float(net)}
    coverage = [[5982,'Tested · BTC maker entry and native executor take-profit',
                 'Original PMMister and PositionExecutor behavior with explicit numeric inputs and the prior admissible 200-USDT budget. '
                 'A signed Binance BTC open/TP pair completes and is scored. ETH opens but transitions to POSITION_HOLD; no ETH close metric. '
                 'Original omitted configuration is still invalid and 100-USDT level admission remains rejected.']]
    notes = {
        'default_obstruction': 'The preserved Round 65 report reproduced omitted string fields causing a TypeError. Providing numerically equivalent inputs still produces a nominal 5 USDT order under inherited 100 USDT total, below the exchange min-notional after quantity rounding. This run neither changes nor generalizes that result.',
        'admissible_fixture': 'Specify the same original levels and numeric-equivalent explicit string inputs that trigger normalization. Use the prior documented 2× control, 200 USDT total spot quote and no initial base. The nominal level budget is 10 USDT. Binance BTC-USDT is authored. Apply the same configuration to ETH-USDT only to check supported BTC/ETH historical behavior.',
        'preserved_decisions': 'Maintains 10% portfolio allocation, 0.05% spread per maker side, LONG direction, 30 s refresh and original drift tolerance, 60 s cooldown, 120 s effectivization, maker open and maker 0.01% take-profit. Global TP/SL and per-position time limit remain as source defaults. The leverage field has no spot budget effect.',
        'admission': 'Exact controller methods and validated executor configurations call pinned exchange order-create and Decimal quantizer methods in a fixture. Archival exchangeInfo captures bracket the market date with identical BTC and ETH filters. Both new levels and BTC TP pass the native lot/min-notional rules.',
        'clock': 'One-second UTC default controller and executor updates, causal capture receipt for decision snapshots, modeled 25 ms placement/cancellation lag. Public native top of book before placement checks both post-only limits. Exact live producer scheduling, network acknowledgments, hidden queue, and private fill allocation are unmeasured.',
        'BTC_boundary': 'Chronological launch at 00:00:01 UTC and stop after the first source-terminated paid TP. The selected bid was 77,684.58 for 0.00012 BTC, and the source take-profit ask was 77,692.34 for 0.00011 BTC after subtracting base-denominated fees and flooring. Two signed trades strictly through their respective limits support sufficient modeled fills 70.500 seconds apart. Both were independently matched to Binance’s official archive checksum and native raw trade stream.',
        'ETH_boundary': 'On the same date, with the same timing and 200-USDT budget, two signed seller fills complete the maker buy of 0.0044 ETH. The source cancels its TP at the position effectivization gate and holds the entry. This establishes eligibility and its hold branch, with no realized ETH close result.',
        'fee_and_profit': 'Binance standard spot maker schema at 10 bps for each leg with no assumed discounts. Entry model fee is deducted from BTC and exit fee from USDT. The fee-adjusted lot closes 0.00011 BTC. The workbook allocates opening cost per net acquired unit to that lot. The source standalone fee total counts the full entry, including the part accounted in residual inventory, and is preserved in the proof.',
        'residual': '0.00000988 BTC remains below one configured Binance BTC lot. Residual P&L is separately marked from causal BBO. Closed drawdown measures only the matched TP cycle against its 200-USDT fixture seed. No claim of representative strategy performance or acquisition at the simulated private IDs.',
    }
    archives = {
        'BTC_refs':{
            'quotes':{'sha256':btc['quote_archive_sha256'],'url':'https://datasets.tardis.dev/v1/binance/quotes/2026/11/01/BTCUSDT.csv.gz'},
            'trades':{'sha256':btc['print_archive_sha256'],'url':'https://datasets.tardis.dev/v1/binance/trades/2026/11/01/BTCUSDT.csv.gz'},
            'book5':{'sha256':checked['native_book_sha'],'url':'https://datasets.tardis.dev/v1/binance/book_snapshot_5/2026/11/01/BTCUSDT.csv.gz'},
            'exchange_owned_zip':{'sha256':checked['official_trade_zip_sha'],'url':'https://data.binance.vision/data/spot/daily/trades/BTCUSDT/BTCUSDT-trades-2026-11-01.zip'},
            'native_wire':{'sha256':checked['raw_native_sha'],'url':'https://api.tardis.dev/v1/data-feeds/binance?from=2026-11-01&offset=112&sliceSize=10&filters=%5B%7B%22channel%22%3A%22trade%22%2C%22symbols%22%3A%5B%22btcusdt%22%5D%7D%2C%7B%22channel%22%3A%22depth%22%2C%22symbols%22%3A%5B%22btcusdt%22%5D%7D%5D',
                           'request_header':'Accept-Encoding: gzip'},
        },
        'ETH_refs':{
            'quotes':{'sha256':eth['quote_archive_sha256'],'url':'https://datasets.tardis.dev/v1/binance/quotes/2026/11/01/ETHUSDT.csv.gz'},
            'trades':{'sha256':eth['print_archive_sha256'],'url':'https://datasets.tardis.dev/v1/binance/trades/2026/11/01/ETHUSDT.csv.gz'},
        },
    }
    report = {'schema':'nonpine-verified-native-evidence-v1','coverage':coverage,'results':[row],'source_commit':prior.COMMIT,
              'original_R65_receipt':{'filename':baseline_path.name,'sha256':hash_file(baseline_path),'coverage':baseline['coverage']},
              'immutable_sources':baseline['pinned_source'],'archive_filters':baseline['archive_filters'],'historical_scope':notes,
              'proof':checked,'ETH_model_only':{'terminal':eth['terminal'],'wallet':eth['wallet'],'opening_qty':str(sum(D(x['quantity']) for x in eth['fills'])),
                                               'orders_and_cancels':eth['actions'][-5:]},
              'archives':archives,'reproduction':{'file_sha256':{f:hash_file(ROOT/f) for f in [
                  'replay5982.py','verify5982.py','report5982.py','BTC-source5982.json','BTC-source5982-repeat.json','ETH-source5982.json',
                  'verified5982.json','verified5982-repeat.json','executors_info.py']},
                  'commands':['py -3.13 replay5982.py BTC','py -3.13 replay5982.py BTC BTC-source5982-repeat.json','py -3.13 replay5982.py ETH',
                              'py -3.13 verify5982.py','py -3.13 verify5982.py verified5982-repeat.json','py -3.13 report5982.py']}}
    write(NAME+'.json',report)
    write(NAME+'-workbook.json',{'coverage':coverage,'results':[row],'source_report':NAME+'.json'})
    print('Sealed',NAME,'BTC net',net,'ETH',eth['terminal']['status'])


if __name__=='__main__':
    main()
