from argparse import ArgumentParser
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, getcontext
from hashlib import file_digest
import json
from pathlib import Path

D=Decimal
getcontext().prec=44
ROOT=Path(__file__).resolve().parent
OLD=ROOT.parents[1]/'round84/knockin6165'
HOSTS=('openapi.okx.com','tr.okx.com','us.okx.com')
MS_HOUR=3_600_000
NOTIONAL=D('100000')
STRIKE=D('81000')
KI=D('63000')
TENOR=28
MID=1000
MASTER='https://www.okx.com/en-gb/help/structured-products-subscription-terms'
TERMS='https://www.okx.com/en-us/help/fixed-coupon-product-terms'
TERMS_AU='https://www.okx.com/en-au/help/fixed-coupon-product-terms-au'
APP='https://www.okx.com/en-sg/learn/singapore-structured-products'
APP_MIRROR='https://www.okx.com/en-eu/learn/singapore-structured-products'
RFQ='https://www.okx.com/docs-v5/en/#block-trading-rest-api-get-public-multi-leg-transactions-of-block-trades'
LAUNCH='https://www.okx.com/en-us/help/okx-otc-structured-products-now-live'


def digest(p):
    with p.open('rb') as b:return file_digest(b,'sha256').hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def ms(s):
    return int(datetime.fromisoformat(s).timestamp())*1000


def utc(t):
    return datetime.fromtimestamp(int(t)/MID,timezone.utc).isoformat()


def marker(px):
    received=NOTIONAL/STRIKE
    eq=received*px
    coupon_per_pp=NOTIONAL*TENOR/(100*D(365))
    return {'mark_price_usdt_per_btc':px,'received_btc_if_converted':received,
            'principal_usdt_equivalent':eq,'principal_pnl_usdt_before_coupon_cost':eq-NOTIONAL,
            'total_coupon_usdt_per_annual_percentage_point':coupon_per_pp,
            'break_even_coupon_simple_apr_percent_excluding_fees':(NOTIONAL-eq)/coupon_per_pp}


def orig_case():
    path=OLD/'nonpine-round84-okx-knockin-6165-benchmarks.json'
    prior=read(path)
    b=prior['benchmark_compliance']['all_prices']
    o=prior['worst_illustrative_USD_maturity_benchmark']
    assert (o['assumed_trade_date'],o['intermediate_public_KI_reference_2026_11_20']['price'],o['public_maturity_option_2026_11_21']['price']) == ('2026-10-24','61677.0862709764613132','58004.2681271767217166')
    entry=D(b[o['assumed_trade_date']]['price']); fixing=D(o['public_maturity_option_2026_11_21']['price'])
    assert fixing<STRIKE and D(o['intermediate_public_KI_reference_2026_11_20']['price'])<=KI
    assert entry==D('80707.2198339690374691')
    relative=(entry*D('.90'),entry*D('.70'))
    input_path=OLD/'input-evidence6165.json'
    prices=read(input_path)['daily_and_targeted_half_hour_enclosures']['BTC-USD']
    assumed=date.fromisoformat(o['assumed_trade_date'])
    reference={}
    for i in range(1,TENOR+1):
        day=(assumed + timedelta(days=i)).isoformat()
        item=prices[day]
        low,hi=map(D,item['product_like_window_or_daily'])
        reference[day]=[low,hi]
    lowest_day=min(reference,key=lambda day:reference[day][0])
    min_guard=reference[lowest_day][0]
    assert lowest_day=='2026-11-21' and min_guard==D('57748.4')>relative[1]
    return {'source_report_sha256':digest(path),'source_market_window_sha256':digest(input_path),
            'synthetic_issue_date':o['assumed_trade_date'],
            'synthetic_expiry_date':date.fromisoformat(o['assumed_trade_date'])+timedelta(days=TENOR),
            'illustration_initial_spot_usd':D('90000'),'illustration_strike_usdt_proxy':STRIKE,'illustration_barrier_usdt_proxy':KI,
            'actual_public_listed_option_entry_benchmark_usd':entry,
            'listed_fixing_before_maturity':o['intermediate_public_KI_reference_2026_11_20'],
            'listed_fixing_at_maturity':o['public_maturity_option_2026_11_21'],
            'absolute_strike_percent_above_public_entry_proxy':(STRIKE/entry-1)*100,
            'base_case_scope':'Nominal illustrative levels only. Public entry benchmark was beneath the absolute strike, so the issuer illustration is not a replication of the depicted 90,000 spot or a verified offered note.',
            'ratio_matched_strike_price_in_USD_proxy':relative[0], 'ratio_matched_KI_barrier_price_in_USD_proxy':relative[1],
            'earliest_own_scope_date_of_minimum_lower_barrier_observation':lowest_day,
            'minimum_all_28_observation_lower_bounds_usd':min_guard,
            'ratio_replay_branch_if_own_listed_reference_applies':'Principal retained in investment currency because no KI occurred under the tighter ratio threshold. Distinct illustrative comparison.',
            'range_coverage':len(reference), 'payout_scope':'Conditional only, no investor note identified.'}


def markets():
    source=read(ROOT/'market-receipts-6165.json')
    entries={}
    for j,kind in enumerate(('spot','index')):
        panels=[]
        for h in HOSTS:
            name=f'receipt-window-{kind}-{h}.json'; p=ROOT/name
            item=source[name]
            assert item['rows']==88 and item['status']==200 and item['code']=='0' and digest(p)==item['sha256']
            q=read(p)
            assert q['code']=='0'
            panels.append(q['data'])
        assert panels[0]==panels[1]==panels[2]
        rows=sorted(panels[0],key=lambda z:int(z[0]))
        begin=ms('2026-11-21T08:00:00+00:00'); end=ms('2026-11-25T00:00:00+00:00')
        assert [int(r[0]) for r in rows]==list(range(begin,end,MS_HOUR))
        assert all(row[-1]=='1' and D(row[3])<=min(D(row[1]),D(row[4]))<=max(D(row[1]),D(row[4]))<=D(row[2]) for row in rows)
        lowest=min(rows,key=lambda z:D(z[3])); highest=max(rows,key=lambda z:D(z[2]))
        entries[kind]={'closed_hourly_rows':len(rows),'first_hour':rows[0],
                       'final_hour':rows[-1], 'minimum_hour_open_utc':utc(lowest[0]),'maximum_hour_open_utc':utc(highest[0]),
                       'lowest_observed_price':D(lowest[3]),'highest_observed_price':D(highest[2]),
                       'full_time_bounds_utc':[utc(begin),utc(end)]}
        if kind=='spot':
            assert (D(lowest[3]),D(highest[2]),D(rows[0][1]))==(D('57382.1'),D('64600'),D('57996.4'))
            entries['conditional_first_hour_open']=marker(D(rows[0][1]))
            entries['conditional_minimum_spot_mark']=marker(D(lowest[3]))
            entries['conditional_maximum_spot_mark']=marker(D(highest[2]))
    entries['time_model']='Expiry Sat Nov 21 at 08:00 UTC through the end of the second following Monday–Friday UTC weekday. Holiday regime, actual note credit time and guarantee are unspecified. Clause 5.2(10) describes an operational target, so price window is a modeled stress only.'
    entries['value_model']='Market marks on the conditional 1.2345679012 BTC delivered from 100,000/81,000. The price extremes are unsigned hourly highs/lows rather than simulated executable closes. Coupons, fee or sale are not observed.'
    return source,entries


def rfq(src):
    names=('public-block-openapi.okx.com.json','public-block-tr.okx.com.json')
    panes=[]
    for n in names:
        file=ROOT/n
        assert digest(file)==src[n]['sha256'] and src[n]['rows']==100 and src[n]['status']==200
        panes.append(read(file)['data'])
    assert panes[0]==panes[1]
    legs=Counter()
    expected_fields=['instId','px','side','sz','tradeId']
    for row in panes[0]:
        assert set(row)=={'blockTdId','groupId','legs','strategy','inverse','cTime'}
        for leg in row['legs']:
            assert sorted(leg)==expected_fields and leg['instId'].endswith(('-C','-P'))
            legs['-'.join(leg['instId'].split('-')[:2])]+=1
    assert sum(legs.values())==139
    clocks=[int(row['cTime']) for row in panes[0]]
    return {'published_api_documentation':RFQ,'public_blocks_in_identical_regional_sample':100,
            'first_and_last_reported_block_execution_utc':[utc(min(clocks)),utc(max(clocks))],
            'sample_legs':sum(legs.values()),'listed_option_legs_by_market':dict(sorted(legs.items())),
            'visible_leg_fields':expected_fields,
            'scope':'Bounded public RFQ tape sample. Optional listed block hedges are single/multiple leg records and do not link FCN order terms, coupon schedule or wallet credits. This sample does not establish absence across historical dates.'}


def main():
    cli=ArgumentParser(); cli.add_argument('--output',type=Path,default=ROOT/'nonpine-round98-okx-knockin-6165-receipt-clock.json'); dest=cli.parse_args().output
    case=orig_case(); sources,stress=markets(); boundary=rfq(sources)
    singapore={'issuer_date':'2026-10-22','first_party':APP,'locale_mirror':APP_MIRROR,
       'access':'October Singapore expansion describes eligible accredited investors or users with derivative access, and in-app live terms and subscription. The cited article says the products are unavailable via the web platform.',
       'settlement_missing':'No issued order terms, funding posting or credit for a named note in the checked app announcement.'}
    legal={'master_terms':MASTER,'specific_terms':TERMS,'australian_terms':TERMS_AU,
           'platform_and_bilateral_order_boundary':'Master §4.3 requires OKX to send its confirmation before negotiated OTC is legally binding. Interim market terms are indicative. In-app status, when available for that route, is described as a reference.',
           'operational_delivery_clock':'Product terms §5.2(10) target settlement on coupon date or within two business days of expiry/termination, without a specific time guarantee.'}
    output={'schema_version':1,'id':6165,'title':'OKX knock-in fixed coupon note',
      'coverage':[[6165,'Pending · public OKX OTC booking boundary and dated post-fixing delivery sensitivity verified',
        'OKX Singapore documents restricted app-product access and the OTC master requires separately issued confirmation. A 100-trade public RFQ sample contains only listed BTC/ETH option legs. Three issuer endpoints agree on 88 complete BTC spot/index hours after the prior adverse expiry; the illustrative conversion marks 70,842.10–79,753.09 USDT before coupons, without linked note acceptance, charges or actual credit.']],
      'results':[],'metrics':{'complete_public_hourly_rows_per_series':88,'public_rfqs_inspected':100,'qualifying_terminal_notes':0},
      'publisher_app_availability':singapore,'issuer_admission_and_credit_clock':legal,
      'listed_block_tape_boundary':boundary,'conditional_prior_absolute_vs_ratio_context':case,
      'conditional_post_fixing_mark_stress':stress,'market_input_receipts':sources,
      'remaining_requirement':'Same issuer-confirmed note order with exact dates, underlying reference and sampling, strike/barrier, rate/amount, actual principal and coupon credit times and currencies, and fees.',
      'refs':[APP,APP_MIRROR,MASTER,TERMS,TERMS_AU,LAUNCH,RFQ,'https://www.okx.com/docs-v5/en/#rest-api-market-data-get-candlesticks-history']}
    dest.write_bytes((json.dumps(output,ensure_ascii=False,indent=2,default=str)+'\n').encode())
    print(dest.name,digest(dest))
    print(stress['conditional_minimum_spot_mark']);print(stress['conditional_maximum_spot_mark'])


if __name__=='__main__':main()
