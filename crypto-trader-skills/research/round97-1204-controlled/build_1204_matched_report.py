from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import json

BASE=Path(__file__).resolve().parent
D=lambda x:Decimal(str(x))
def read(name):
    return json.loads((BASE/name).read_bytes())
def digest(name):
    return sha256((BASE/name).read_bytes()).hexdigest()

run=read('independent-matched1204.json')
wire=read('independent-wire1204.json')
plan=read('predeclared1204.json')
assert digest('predeclared1204.json')=='798b5301020b0ab2c6eb0e8d80c097da2c7f7c9d0f2c7450eb3aa52f863ffc79'
assert run['raw_repeat_sha256']==digest('matched1204.json.gz')==digest('matched-repeat1204.json.gz')
assert digest('runtime-input1204.json.gz')=='2765ed35c5ca90f1929d16e7127e51f67ef408465068fb626465301ed61f280c'
case,= (r for r in run['cases'] if r.get('exact_flat'))
assert case['max_hedge_eth']==2 and case['latency_us']==40000
assert D(case['terminal_eth'])==D(case['terminal_btc'])==0 and case['final_active_order_count']==0
assert case['hedge_orders'][-1]['arrived_us']==wire['btcdai']['submission_us']
assert case['hedge_orders'][0]['arrived_us']==wire['ethbtc']['submission_us']
gross,fees,net=(D(case[k]) for k in ('gross_dai','fee_dai_equivalent','net_dai_after_modeled_fees_before_residue_mark'))
assert gross-fees==net and net>0
result={
    'id':1204,
    'group':'FMZ Buy-only matched-size triangle / 40ms in-sample sensitivity',
    'period':'2022-07-01 00:29:28.000–00:29:29.280 UTC',
    'market':'Binance spot ETHDAI / ETHBTC / BTCDAI',
    'quote_currency':'DAI',
    'exit':'Original hedge sells exact 2 ETH and 0.10685 BTC; zero outstanding ETH/BTC inventory.',
    'interval':'40 ms modeled exchange-call latency, volume and BBO event replay',
    'trades':1, 'unsettled':0,
    'gross_wins':1, 'fee_wins':1, 'net_wins':1,
    'gross':float(gross), 'fees':float(fees), 'after_fees':float(net), 'net':float(net),
    'execution':0, 'funding':0, 'gross_dd':0, 'fee_dd':0, 'net_dd':0, 'net_dd_pct':0,
    'realized_gross':float(gross),'realized_after_fees':float(net),'realized_net':float(net),
}
paths=['README.md','predeclared1204.json','stage_1204_matched.py','replay_1204_matched.cjs',
       'fetch_1204_bnb.py','bnb-fee-input1204.json','verify_1204_matched.py','independent-matched1204.json',
       'fetch_1204_wire.py','wire-input1204.json','verify_1204_wire.py','independent-wire1204.json',
       'build_1204_matched_report.py']
report={
    'id':1204,
    'title':'Triangular arbitrage from small-asset order-book spreads',
    'status':'tested_bounded_in_sample_source_configuration',
    'coverage':[[1204,'Tested \u00b7 one dated Binance triangle, author-configured sizing sensitivity',
                 'Exactly one flat 40 ms replay of the unchanged public Buy-only source and matched two-ETH hedge cap. The 20 ms primary and all other active cells retain inventory. Predeclared grid refers to an already examined July clip. The single positive close does not estimate future win probability or original author-account outcomes.']],
    'results':[result],
    'source_link':'https://www.fmz.com/strategy/365407',
    'source_markdown_sha256':'3643778b0d91207ff548bb25b594067a545fa298245f0fd3027f1acdfe59fb36',
    'source_javascript_sha256':'63a3109b8be1f6c7d04adeaed86a0592c1143d856462fbd3e8a689506dfe3aba',
    'frozen_baseline':'Round96 fmz-native-round96-1204-maker-btc-dust.json',
    'frozen_baseline_sha256':plan['frozen_r96_report_sha256'],
    'archive_stage_sha256':digest('runtime-input1204.json.gz'),
    'repeat_runtime_sha256':run['raw_repeat_sha256'],
    'fixed_experiment':plan,
    'independent_six_cell_results_and_test_control':run,
    'raw_stream_crosscheck':wire,
    'fees_and_capital':{
        'starting_DAI_quote_capital':'11034.40',
        'separately_funded_modeled_BNB':'0.1',
        'starting_BNB_DAI_value':'22.24 at the latest causal public BNBDAI price',
        'actual_author_fee_schedule':'not observed',
        'booked_simulated_DAI_wallet_change_before_fee_asset':'9.517653',
        'modeled_DAI_equivalent_BNB_debit':'4.93646746125',
        'economics_note':'DAI-equivalent fees use the original 0.075% rate and causal public conversion proxy. The model values commission at its recorded accrual time. Historical Binance exact commission conversion averages and an actual author account are unavailable.',
        'drawdown_scope':'Workbook closed drawdowns are zero because there is one profitable flat closure. Separate depth-walk mark drawdown uses 29 causal quote/fill times, an 11034.40 DAI quote-capital denominator, and fees in DAI-equivalent. Separately reserved BNB is excluded from the marked denominator. Price impact and data age remain model assumptions.',
    },
    'sources':{
        'binance_spot_precision_notice':'https://www.binance.com/zh-CN/support/announcement/detail/6925d618ab6b47e2936cc4614eaad64b',
        'fmz_precision_reference':'https://www.fmz.com/bbs-topic/5447',
        'binance_dated_bnb_discount':'https://www.binance.com/en/support/announcement/detail/844f0bae047d4be4903303cb743734e1',
        'binance_fee_currency':'https://www.binance.com/en-NZ/support/faq/detail/115000583311/',
        'binance_official_prints':'https://github.com/binance/binance-public-data',
        'archived_binance_market_data':'https://docs.tardis.dev/historical-data-details/binance',
    },
    'file_proofs':{name:digest(name) for name in paths}
}
dest=BASE/'fmz-native-round97-1204-matched-hedge.json'
dest.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf8',newline='\n')
print(dest.name,digest(dest.name), '1 flat modeled close, 5 active non-flat cases, Test control')

