import hashlib
import json
import re
from decimal import Decimal as D
from pathlib import Path

HERE=Path(__file__).resolve().parent
FUNDING_GAP=D('-299.6005140150005')
STATUS='Pending - native BTC holding periods and funding bounds verified, 4D signal clock differs'
REASON=('The FMZ figure contains four completed position campaigns and a fifth long open. Signed public funding bounded '
        'over those charted dates is compatible with the reported unexplained −299.600514 USDT cash component. '
        'The published Pine version explicitly added lookahead_on to a deprecated PineCoders wrapper. '
        'Across 75 controls per market, none isolates the five native BTC entry dates or resolves native fills and partial exits.')


def file(name): return HERE/name

def read(name): return file(name).read_text(encoding='utf-8')

def load(name): return json.loads(read(name))

def sha(name): return hashlib.file_digest(file(name).open('rb'),'sha256').hexdigest()


src=read('source2823.md')
assert sha('source2823.md')=='61940c7b13cc82627c6f5da3063ad9c4233e6280ef0e688265b49d805ef2fee0'
assert "strategy('CITI Trends A with RSI Candles'" in src and 'Created by @CITIAlgo' in src
version=re.search(r'^//@version=(\d+)',src,re.M)[1]
assert version=='5'
fmz=re.search(r'^f_security\([^\n]+',src,re.M)[0]
assert 'barmerge.lookahead_on' in fmz and 'barstate.isrealtime ? 0 : 1]' in fmz
assert 'setHTF1a = input.int( 4' in src and 'setHTF2a = input.int( 4' in src
assert "setHTF1b = input.timeframe( 'D'" in src and "setHTF2b = input.timeframe( 'D'" in src
assert src.count('strategy.exit ("exit1"')==src.count('strategy.exit ("exit2"')==2
assert 'strategy.initial_capital = 50000' in src
old=read('pc-security.html')
assert 'The non-repainting technique in this publication that relies on bar states is now deprecated' in old
pc_preview=re.search(r'\[pine\](f_security\(_sym, _res, _src, _rep\)[^\n]+?)previousDayClose',old)
if pc_preview:
    pc=pc_preview[1].replace('\\n',' ').strip()
else:
    pc=re.search(r'(f_security\(_sym, _res, _src, _rep\) => security\([^\[\n]+\[_rep or barstate.isrealtime \? 0 : 1\])',old)[1]
assert 'lookahead_on' not in pc and 'barstate.isrealtime' in pc
assert 'f_multipleOfRes' in read('pc-mtf.html') and 'f_resInMinutes' in read('pc-mtf.html')

prior_name='fmz-native-round85-2823-publisher-capital-clock.json'
prior=load(prior_name)
assert prior['native_snapshot']['display_trade_count']==12
assert D(prior['native_snapshot']['unattributed_estimate_minus_visible_components_after_commission_usdt'])==FUNDING_GAP
funding=load('funding2823.json')
assert len(funding['native_cohorts'])==5
assert [q['direction'] for q in funding['native_cohorts']]==['long','short','long','short','long']
assert [q['entry_date_bucket_utc'] for q in funding['native_cohorts']]==['2023-03-21','2023-06-13','2023-06-25','2023-09-13','2023-10-23']
assert [q['close_date_bucket_utc'] for q in funding['native_cohorts'] if 'close_date_bucket_utc' in q]==['2023-05-12','2023-06-21','2023-08-17','2023-10-02']
assert len(funding['archives'])==19 and all(m['native_residual_fit'] for m in funding['funding_sensitivity'])
assert D(funding['last_position']['conditional_fill_price'])==D('29981.401')
assert D(funding['last_position']['conditional_open_pnl_valuation_price'])==D('34290.3')

signals=load('signals2823.json')
compact={}
for asset,cases in signals['archives'].items():
    by_scope={}
    for model in ('historical-wrapper','previous-confirmed-htf'):
        events=[x for x in cases['scenario_results'] if x['period_days']==4 and x['projection_policy']==model]
        assert len(events)==36
        m=max(x['match_native_entry_bucket_exact'] for x in events)
        by_scope[model]={'tests':len(events),'entry_count_range':[min(len(x['open_signals']) for x in events),max(len(x['open_signals']) for x in events)],
                         'max_matching_btc_publisher_dates_exact':m if asset=='BTC' else None}
    fixed=[x for x in cases['scenario_results'] if x['period_days']==1]
    assert len(fixed)==3
    by_scope['authored Fixed TF D']=[{'seed':x['warmup_first_day_utc'],'entry_intents':len(x['open_signals']),'market_close_intents':len(x['market_close_signals'])} for x in fixed]
    compact[asset]=by_scope
assert compact['BTC']['historical-wrapper']['max_matching_btc_publisher_dates_exact']==3
assert compact['BTC']['previous-confirmed-htf']['max_matching_btc_publisher_dates_exact']==1

out={
    'schema_version':1,'strategy_id':2823,'title':'FMZ #2823 publisher trade windows, funding bounds and higher-timeframe clock',
    'coverage':[[2823,STATUS,REASON]],'results':[],'metrics':{'win_rate':None,'gross_pnl':None,'net_pnl':None,'drawdown':None},
    'source_lineage':{'catalogued_sha256':sha('source2823.md'),'fmz_publisher':'https://www.fmz.com/strategy/430974',
       'author_credit_from_source':'@CITIAlgo','code_title':'CITI Trends A with RSI Candles','upstream_complete_copy_recovered':False,
       'cited_mtf_framework':{'url':'https://www.tradingview.com/script/90mqACUV-MTF-Selection-Framework-PineCoders-FAQ/','sha256':sha('pc-mtf.html')},
       'upstream_barmerge_helper':{'url':'https://www.tradingview.com/script/00jFIl5w-security-revisited-PineCoders/','sha256':sha('pc-security.html'),
          'comparison':'PineCoders public FAQ shows the earlier wrapper relying on default lookahead_off. FMZ copy explicitly applies lookahead_on with an unshifted source for historical bars and one outside chart-bar shift. PineCoders deprecated their own earlier form. This is verified helper lineage, and does not prove the full CITIAlgo snapshot or original run settings.'}},
    'original_publisher_provenance':{'image_url':'https://www.fmz.com/upload/asset/18285e488624cd6f8d5.png','image_sha256':sha('publisher2823.png'),
       'prior_round85_report_sha256':sha(prior_name),'native_snapshot':prior['native_snapshot'],'independently_bound_terminal_clock':prior['terminal_clock']},
    'native_dates_and_cash_models':funding,
    'funding_scope':'Use the screenshot label quantities for all exposure bands. Choose exchange assessment inclusion based on unknown entry and close timestamps within each daily bucket, and bound mark prices with adjacent official one-minute bars. For the visibly reduced first short, consider no reduction and one to three 5%-of-remaining reductions applied at the June 15 proxy boundary. This set of scenarios establishes compatibility with signed funding, without identifying exact debit, position quantities, posting time or fill costs.',
    'signal_research':{'summary':compact,'evidence_sha256':sha('signals2823.json'),'design':signals['scope'],
       'limitation':'Neither tested order-intent clock is the original FMZ engine. These tests do not resolve the nested expression runtime merged series, live-versus-history state, repeated partial order amendments, or execution on the exact next lower-level tick. The documented fixed D option is causal under the declared one-day delay, pending separate lifecycle validation.'},
    'close_policy_source':'Default target is 1% on 5% of position and hard stop is disabled. Both directions reuse exit1 and exit2 IDs. The figure shows 12 trade events and one residual long. Its short band contains a quantity step, but it does not supply an order/partial/transfer/funding ledger that can prove the identity of individual events.',
    'remaining_requirement':'Obtain original complete host source, settings and trace of requested timeframe data, all orders, charges and equity to score the original native run. Alternatively validate a separately documented causal fixed-D configuration with a source-faithful broker and real price-time evidence, and label it independently.',
    'references':['https://www.pinecoders.com/faq_and_code/',
       'https://www.tradingview.com/pine-script-docs/v5/concepts/other-timeframes-and-data/',
       'https://www.fmz.com/doc/9293','https://www.fmz.com/user-guide/backtesting-system/backtest-configuration-and-saving',
       'https://data.binance.vision/?prefix=data/futures/um/monthly/']
}
name='fmz-native-round89-2823-clock-funding.json'
file(name).write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(name,sha(name))
