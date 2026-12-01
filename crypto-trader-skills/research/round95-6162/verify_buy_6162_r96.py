import argparse
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP, ROUND_DOWN
from hashlib import file_digest
import json
from pathlib import Path

from compare_spot_6162 import evidence, klines, stamp

D=Decimal
ROOT=Path(__file__).resolve().parent
GUIDE='https://www.bybit.com/en/help-center/article/How-to-Get-Started-With-Dual-Asset'
GLOBAL='https://www.bybitglobal.com/en/help-center/article/How-to-Get-Started-With-Dual-Asset'
FAQ='https://www.bybit.com/en/help-center/article/FAQ-Dual-Asset'
PROD_DOC='https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/product-info'
ORDER_DOC='https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/order'
POSITION_DOC='https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/position'
CASH=D('100')
STRIKE=D('61000')


def digest(path):
    with path.open('rb') as obj: return file_digest(obj,'sha256').hexdigest()


def inspect_receipts():
    proofs={}
    for name in ('july-market-manifest.json','raw-visual-spot-receipts.json'):
        data=json.loads((ROOT/name).read_bytes())
        for path,receipt in data.items():
            file=ROOT/path
            assert receipt['status']==200 and file.stat().st_size==receipt['bytes'] and digest(file)==receipt['sha256']
        proofs[name]=data
    expected={'03':'3d1ea917018986f6e56e51c87dd633402c0418bf700a7a0aff97e753eb265fb5',
              '05':'31f0e69e61f70175b708daefe390326c1435a6f09143446766d0a58d932f31eb',
              '06':'57bb9e1fc25d5f5d64595291fa5bdadfdd8fb09fcdb11d8f4b63563f292e42c2',
              '07':'19d2c640f09d30954379fd9953af588c2637ee833b9d364c523e8959f18c45be',
              '08':'3f9d7ddfd02023ea8467c9948f5cc9f4bfbc80e14f4b11f4fb27ba0e4dab20bc',
              '09':'7fa8356bf6b922814660f0722e434ee24054d47584a488103089b5d6563f2bf2'}
    img_proof=proofs['raw-visual-spot-receipts.json']
    page_receipt=json.loads((ROOT/'issuer-guide-metadata.json').read_bytes())
    web=page_receipt['help-global-en']
    assert web['canonical']==GUIDE and digest(ROOT/'help-global-en.html')==web['sha']
    my=page_receipt['help-zhmy']
    assert web['images'][1:]==my['images'][1:]
    for num,wanted in expected.items():
        proof=img_proof[f'official-figure-{num}.png']
        assert proof['sha256']==wanted and proof['url']==web['images'][int(num)]
    return proofs, expected, {'guide':web['url'],'canonical':web['canonical'],'sha256':web['sha'],
        'second_language_mirror':my['url'],'image_source_urls_match_on_both_pages':len(web['images'])-1}


def terms(market):
    # Manual transcription from issuer image 08, checked against image 09 and source checkout figures.
    rows=[]
    for accepted_by,order_by,apr in [('2026-07-09T02:40:55+00:00','2026-07-09T02:40:54+00:00','107.71'),
                                    ('2026-07-09T03:15:34+00:00','2026-07-09T03:15:33+00:00','119.25')]:
        assert (datetime.fromisoformat(accepted_by)-datetime.fromisoformat(order_by)).total_seconds()==1
        proceeds=CASH*(1+D(apr)/100/365)
        rows.append({'illustrated_pair':'BTC-USDT','direction':'Buy Low','target_price_usdt_per_btc':STRIKE,
                     'illustrated_principal_usdt':CASH,'investment_term_days':1,'funding_source_in_history':'UTA',
                     'visible_holdings_order_time_utc':accepted_by,'visible_history_order_time_utc':order_by,
                     'visible_holdings_booked_apr_pct':D(apr), 'history_settlement_price':'--', 'history_to_account':'--',
                     'settled_credit_observed':False,'conditional_income_usdt':proceeds-CASH,
                     'conditional_total_usdt':proceeds,'conditional_btc_if_other_branch':proceeds/STRIKE})
    total=sum(x['conditional_total_usdt'] for x in rows)
    assert total.quantize(D('.01'),rounding=ROUND_HALF_UP)==D('200.62')
    wide=market['windows']['07:27:00-08:03:00']
    assert wide['signed_spot']['raw_low']==wide['spot']['low']==D('63913.5')
    assert wide['signed_spot']['raw_high']==wide['spot']['high']==D('64045.7')
    assert wide['index']['low']==D('63907.42') and wide['index']['high']==D('64037.22')
    assert min(wide['signed_spot']['raw_low'],wide['spot']['low'],wide['index']['low'])>STRIKE
    open_at=stamp('2026-07-09','03:13:00')
    chart=klines('july-second-order','index')[open_at]
    preview=D('61835.39')
    assert chart[2]<=preview<=chart[1]
    return {'production_backend_authenticity':'Public first-party tutorial images, shown held subscriptions. CDN hostname is testnet.bybit.com and alone cannot identify the depicted account environment. No unique backend order ID is visible.',
            'visual_scope':'Two held positions, two lookalike history rows with one-second earlier clocks, one success popup matched to the later position at minute resolution. Same identifier unverified.',
            'illustrated_purchase_sequence':{'unfilled_checkout_at_03_13_apr_pct':D('126.17'), 'final_confirmation_prompt_apr_pct':D('116.96'),
              'successful_order_modal_estimated_apr_pct':D('119.13'),'later_holdings_apr_pct':D('119.25'),
              'bybit_public_first_party_index_range_03_13': [chart[2],chart[1]],'checkout_displayed_index':preview},
            'declared_later_case_maturity_utc':'2026-07-10T07:59:00+00:00',
            'declared_later_case_estimated_return_time_utc':'2026-07-10T08:29:00+00:00',
            'earlier_case_maturity_basis':'Same July 9 one-day BTC Buy Low product and strike; its settlement column is clipped in holdings. July 10 is the product-rule inference, not an independently legible timestamp for this row.',
            'independent_maturity_branch_under_published_market_method':'USDT, for both reconstructed cases and both nominal UTC window conventions',
            'recorded_active_total_principal_usd':'200.00','recorded_active_total_estimated_proceeds_usd':'200.62',
            'combined_conditional_payout_usdt':total,'rows':rows}


def mnt_controls():
    examples=[('2026-02-27T08:20:15+00:00','2026-02-28','mnt-feb28','0.6186','Sell High'),
              ('2026-03-02T12:10:58+00:00','2026-03-03','mnt-mar03','0.6669','Sell High'),
              ('2026-03-03T08:23:17+00:00','2026-03-04','mnt-mar04','0.6813','Buy Low')]
    outcomes=[]
    common=None
    for started,maturity,label,native,side in examples:
        m=evidence('MNTUSDT',maturity,label)
        hit=[]
        for window in ('07:29:00-07:59:00','07:30:00-08:00:00'):
            routes=m['windows'][window]
            for feed,stats in routes.items():
                for f,v in stats.items():
                    if 'mean' not in f and 'vwap' not in f and 'twap' not in f and 'arithmetic' not in f:
                        continue
                    for mode in (ROUND_HALF_UP,ROUND_DOWN):
                        if v.quantize(D('.0001'),rounding=mode)==D(native):
                            hit.append((window,feed,f,mode))
        common=set(hit) if common is None else common.intersection(hit)
        outcomes.append({'illustrated_order_time':started,'side':side,'pair':'MNT-USDT',
            'visible_spot_fixing':native,'assumed_next_day_08_utc_for_control':maturity,
            'candidate_models_matching_at_four_decimals':hit,'market_diagnostic':m})
    assert len(outcomes)==3
    return {'scope':'Separate MNT visual history rows, three nonblank prices. Their exact maturity timestamps are clipped. The next date 08:00 UTC is a diagnostic hypothesis. Shared clock and rounding matches are reported as candidates and cannot identify the issuer oracle independently.',
            'common_estimator_clock_rounding_candidates':sorted(common),'rows':outcomes}


def main():
    args=argparse.ArgumentParser()
    args.add_argument('--output',type=Path,default=ROOT/'nonpine-round96-bybit-buy-low-6162.json')
    target=args.parse_args().output
    receipts,assets,web=inspect_receipts()
    market=evidence('BTCUSDT','2026-07-10','july-maturity')
    assert market['complete_minutes']==36
    assert market['raw_ohlc_identical_minutes']==17
    payout=terms(market)
    mnt=mnt_controls()
    doc={
       'schema_version':1, 'id':6162, 'title':'Bybit Dual Asset Buy Low',
       'coverage':[[6162,'Pending · two issuer-illustrated BTC orders and July maturity payout bounds verified',
          'Official holdings and history show two 100-USDT BTC Buy Low subscriptions at strike 61,000 with accepted displayed APRs 107.71% and 119.25%. All public July 10 fixing-window spot and index prices remain above strike and the model reproduces the pictured estimated combined 200.62. BTC history rows have empty settlement and receiving-account fields. Backend order/credit and exact fixing remain unverified.']],
       'results':[], 'metrics':{'issuer_illustrated_btc_held_positions':2,'exact_btc_terminal_wallet_credits':0,'qualifying_btc_scored_results':0},
       'quote_scope':payout, 'maturity_market_evidence':market,
       'underlying_stream_scope':'Official market candles from two hostnames match. The complete raw spot print range independently recovers the same 36-minute extrema. Full minute raw OHLC agrees on 17 of 36 only, so sampling formulas remain candidate diagnostics. Every recorded sample is far above strike.',
       'oracle_control_other_asset':mnt,'official_guide_image_scope':web,'manual_transcription_asset_sha256':assets,
       'retained_dependencies': ['One BTC terminal order identity matching instrument, accepted displayed amount/APR and term',
         'The actual product-level fixing and receiving account field', 'Credited principal/interest, asset, fees, and wallet posting or equally precise issuer authentication'],
       'source_links':[GUIDE,GLOBAL,FAQ,PROD_DOC,ORDER_DOC,POSITION_DOC,'https://public.bybit.com/spot/BTCUSDT/'],
       'inputs':receipts}
    target.write_bytes((json.dumps(doc,ensure_ascii=False,indent=2,default=str)+'\n').encode())
    print(target.name,digest(target))
    print('Calculated conditional USDT totals:',[x['conditional_total_usdt'] for x in payout['rows']])
    print('MNT alternative common recipes:',mnt['common_estimator_clock_rounding_candidates'])


if __name__=='__main__':
    main()
