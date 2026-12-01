from argparse import ArgumentParser
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import file_digest
import json
from pathlib import Path
from bs4 import BeautifulSoup
from pypdf import PdfReader

D=Decimal
HERE=Path(__file__).resolve().parent
HOSTS=('api.bybit.com','api.bybitglobal.com')
TERMS=HERE.parents[1]/'round84/buy6162/public/issuer-current-terms.pdf'
TERM_URL='https://www.bybit.com/common-static/compliance/legal/BYBIT/bf25b3dc46f6202a02c4f14b54682151.pdf'
EARN='https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/'
PRIOR=HERE.parents[1]/'round84/sell6163/nonpine-round84-bybit-sell-high-6163.json'


def digest(path):
    with path.open('rb') as h: return file_digest(h,'sha256').hexdigest()


def stamp(x):
    return datetime.fromtimestamp(int(x)/1000,timezone.utc).isoformat()


def checks(filename, expanded=False):
    rows=json.loads((HERE/filename).read_bytes())
    for key,r in rows.items():
        found=HERE/(key+'.json' if expanded else key)
        assert digest(found)==r['sha256']
    return rows


def buy_fixture(file):
    p=HERE/file
    text=BeautifulSoup(p.read_bytes(),'html.parser').select('pre')[-1].get_text()
    x,=json.loads(text)['result']['list']
    assert (x['category'],x['baseCoin'],x['quoteCoin'],x['direction'],x['amount'],x['targetPrice']) == ('DualAssets','ETH','USDT','BuyLow','20','2325')
    return x


def documentation():
    order=buy_fixture('api-order.html')
    pos=buy_fixture('api-position.html')
    assert order['orderId']==pos['orderId'] and order['productId']==pos['productId']== '36320'
    assert order['status']=='Success' and order['settlementPrice']=='' and order['settlementAmount']=='0'
    assert pos['status']=='Active' and pos['investCoin']=='USDT'
    doc_trace={'scope':'Public publisher example uses api-testnet.bybit.com; identity fields are checked locally and omitted.',
       'instrument':'ETH-USDT','direction':order['direction'],'product_id':pos['productId'],
       'subscription_coin':pos['investCoin'],'amount':pos['amount'],'target':pos['targetPrice'],
       'status_order':order['status'],'status_position':pos['status'],'order_settlement_price':order['settlementPrice'],
       'order_settlement_amount':order['settlementAmount'],'active_estimate_return_coin':pos['expectReturnCoin'],
       'active_estimate_return_amount':pos['expectReturnAmount'],'fixture_maturity_utc':stamp(pos['settlementTime']),
       'estimated_short_term_rate_e8':order['estimateApyE8'],'selected_offer_rate_e8':order['selectApyE8'],
       'active_position_rate_e8':pos['apyE8'],'role':'Different direction and a pre-settlement fixture; included only as evidence for required fields.'}
    assert digest(TERMS)=='2fc8cb63eb8277a4b6b3d3a07c0bf3fdb7fd7859d799bb64d9429792cf690ecf'
    wording=' '.join(' '.join(page.extract_text().split()) for page in PdfReader(TERMS).pages)
    assert 'Effective Date: 22 July 2026' in wording
    assert '30-minute period immediately preceding 0800 (UTC)' in wording
    assert 'We do not currently charge a separate subscription or redemption fee' in wording
    assert 'any applicable fees to be disclosed' in wording
    return {'fixture':doc_trace,'terms':{'source':TERM_URL,'sha256':digest(TERMS),
           'effective':'2026-07-22','standard_reference':'Issuer determines average spot price over 30 minutes before 08:00 UTC.',
           'published_fee_policy':'Current terms state no separate subscription or redemption charge and reserve the right to publish changes. This is a policy observation, independent of actual credited fee on any ticket.',
           'limits':'The applicable product may use an alternative pricing process under dislocation conditions. A current term version cannot resolve the September 2021 reported payout.'}}


def offers():
    archived=checks('public-product-call-receipts.json',True)
    market=checks('eth-entry-market-6163.json')
    indexed={}
    frames={}
    for kind in ('spot','index'):
        all_values=[json.loads((HERE/f'eth-entry-{kind}-{h}.json').read_bytes())['result']['list'] for h in HOSTS]
        assert all_values[0]==all_values[1]
        raw=next(row for row in all_values[0] if int(row[0])==1796139000000)
        indexed[kind]=[D(raw[3]),D(raw[2])]
        frames[kind]=raw
    rows={}
    for host in HOSTS:
        for duration in ('8h','1d','3d'):
            doc=json.loads((HERE/f'live-eth-{duration}-{host}.json').read_bytes())
            assert doc['retCode']==0
            matches=[r for r in doc['result']['list'] if r['baseCoin']=='ETH' and r['quoteCoin']=='USDT']
            assert len(matches)==2 and {r['isVipProduct'] for r in matches}=={True,False}
            for record in matches:
                assert record['status']=='Available' and record['duration']==duration
                id=record['productId']; file=f'live-quotes-{id}-{host}'
                q=json.loads((HERE/(file+'.json')).read_bytes()); source=q['time']
                quote,=q['result']['list']
                assert q['retCode']==0 and id==quote['productId']
                assert int(record['subscribeStartAt'])<=source<int(record['subscribeEndAt'])<int(record['settlementTime'])<int(record['expectReceiveAt'])
                assert int(record['settlementTime'])//1000%86400==8*3600-1
                assert int(record['expectReceiveAt'])-int(record['settlementTime'])==20*60*1000
                assert quote['sellHighPrice'] and indexed['spot'][0]<=D(quote['currentPrice'])<=indexed['spot'][1]
                assert indexed['index'][0]<=D(quote['currentPrice'])<=indexed['index'][1]
                shared={k:v for k,v in record.items() if k not in ('remainingAmountQuote','remainingAmountBase')}
                remaining={k:record[k] for k in ('remainingAmountQuote','remainingAmountBase')}
                if id in rows:
                    assert rows[id]['published_product_settings']==shared
                else:rows[id]={'published_product_settings':shared,'quote_hosts':{}}
                rows[id]['quote_hosts'][host]={'quote_receipt':archived[file],'remaining_product_quota':remaining,
                    'bybit_server_response_time_utc':stamp(source),'bybit_server_response_time_ms':source,
                    'reference_price':quote['currentPrice'],'quotes_count':len(quote['sellHighPrice']),
                    'sell_high_quotes': quote['sellHighPrice']}
    assert set(rows)=={'164511','164529','164476','164478','164564','164565'}
    assert [sum(x['quote_hosts'][h]['quotes_count'] for x in rows.values()) for h in HOSTS]==[52,52]
    choice=rows['164529']
    rates=[]; margins=[]
    for host in HOSTS:
        q=choice['quote_hosts'][host]; at=D(q['reference_price'])
        selected=min(q['sell_high_quotes'],key=lambda spec:abs(D(spec['selectPrice'])-at))
        key=D(selected['selectPrice']); raw_rate=D(selected['apyE8']); max_size=D(selected['maxInvestmentAmount'])
        quantity=D(choice['published_product_settings']['minPurchaseBaseAmount'])
        assert (key,raw_rate,quantity)==(D('1700'),D('915384631'),D('.009'))
        assert max_size>=quantity and int(selected['expiredAt'])>q['bybit_server_response_time_ms']
        rates.append(raw_rate/10**8); margins.append(max_size)
        q['selected_nearest_strike']=dict(strike_usdt_per_eth=key, distance_from_reference_percent=(key-at)/at*100,
                 rate_api_e8=raw_rate, annualized_rate_percent=100*rates[-1], maximum_base_qty_eth=max_size,
                 quoted_price_expires_utc=stamp(selected['expiredAt']),
                 quote_lifetime_after_server_timestamp_ms=int(selected['expiredAt'])-q['bybit_server_response_time_ms'])
    assert rates[0]==rates[1] and margins[0]!=margins[1]
    projected=quantity*(1+rates[0]*(D(8)/24)/365)
    return {'ordinary_nearest_strike_product_id':'164529','capture_near_atm_slice':choice,
        'unique_eth_usdt_product_ids':sorted(rows),'issuer_maturity_utc':stamp(choice['published_product_settings']['settlementTime']),
        'expected_receipt_utc':stamp(choice['published_product_settings']['expectReceiveAt']),
        'all_product_evidence':rows,'product_and_quote_input_receipts':archived,
        'quote_time_spot_index_context':{'role':'Independent public minute market series verifies that the API reference price is plausible. No product maturity valuation is available at these timestamps.',
             'minute_start_utc':'2026-12-01T15:30:00+00:00','bybit_minute_rows':frames,'market_files':market},
        'conditional_payoff_at_published_minimum_size':{'illustrative_principal_eth':quantity,'term_hour_count':8,
            'assumption':'Offered annualized rate applied on a simple eight-hour fraction at documented 365-day base. Applied accepted rate and settlement can differ.',
            'if_settlement_lt_strike_eth':projected,'if_settlement_ge_strike_usdt':projected*D('1700'),
            'produces_trade_metric':False},
        'bind_scope':'Both documented product and quote endpoints are public. Eligible quote and catalog exposure do not verify acceptance, price application or cash settlement.'}


def public_page_audit():
    files=json.loads((HERE/'issuer-discovery-6163.json').read_bytes())
    images=json.loads((HERE/'unique-issuer-image-receipts-6163.json').read_bytes())
    catalogs=json.loads((HERE/'official-offer-captures6163.json').read_bytes())
    source,language=[],{}
    for k,meta in files.items():
        if not k.startswith('guide-') or not meta.get('images'):continue
        assert digest(HERE/meta['filename'])==meta['sha256']
        language[k]={'url':meta['url'],'capture_sha256':meta['sha256'],'image_count':len(meta['images']),
                     'same_order_image_uri_set_as_en':meta['images'][1:]==files['guide-en']['images'][1:]}
    for k,meta in catalogs.items():
        if not k.startswith('archive-') or meta.get('status')!=200:continue
        assert digest(HERE/meta['file'])==meta['sha256']
        source.append({'source':meta['final'],'sha256':meta['sha256'],'visible_table_row_counts':[r['rows'] for r in meta['candidate_tables']],
                       'qualifying_dated_eth_sell_high_order_found':False})
    assert len(source)==9
    old=images['guide-vi-VN-09']
    j=json.loads((HERE.parents[1]/'round96/buy6162/issuer-image-ocr-receipts.json').read_bytes())
    for i in range(1,10):
        assert images[f'guide-vi-VN-{i:02d}']['sha256']==j[f'help-global-en-figure-{i:02d}']['sha256']
    assert digest(PRIOR)=='580ee13dd28cba8f8cedef7d3c9f7869fa532c81517522bf533cbaddb3045947'
    return {'issuer_guide_locales_checked':language,'distinct_locale_asset_urls_byte_match_english_market_figures':9,
            'checked_history_image_on_differing_media_domain':old['url'],'public_offer_snapshots':source,
            'historical_existing_evidence_sha256':digest(PRIOR),
            'scope':'September 2021 report of about 91 USDT, December 2023 BTC and 2026 MNT illustrations remain distinct from matched Ethereum Sell High terminal evidence.'}


def main():
    arg=ArgumentParser();arg.add_argument('--output',type=Path,default=HERE/'nonpine-round97-bybit-sell-high-6163.json'); dest=arg.parse_args().output
    market=offers(); docs=documentation(); pages=public_page_audit()
    doc={'schema_version':1,'id':6163,'title':'Bybit ETH Dual Asset Sell High',
         'coverage':[[6163,'Pending · verified native ETH Sell High offer and near-ATM strike; completed credit missing',
            'Two Bybit production domains returned six ETH-USDT products and 52 SellHigh quotes per hostname. Ordinary 8-hour product 164529 matched 1,700 strike and exact apyE8 915384631 around 1,697.10 spot. Quote and product clocks are verified; no accepted order or terminal settlement receipt exists in the bounded public evidence. Reviewed guides repeat unrelated BTC and MNT examples; the public exact ETH fixture is BuyLow and pre-settlement.']],
         'results':[],'metrics':{'verified_public_eth_usdt_products':6,'issuer_sell_high_quotes_per_host':52,'matching_closed_eth_credits':0},
         'captured_offer_evidence':market,'issuer_documentation':docs,'record_search':pages,
         'remaining_requirement':'Bybit ETH Sell High confirmed order under an exact fee/term regime, the official settlement price/currency, terminal proceeds and attributable wallet credit.',
         'references':[EARN+'product-info',EARN+'product-quote',EARN+'order',EARN+'position',TERM_URL,
            'https://www.bybit.com/en/help-center/article/How-to-Get-Started-With-Dual-Asset',
            'https://www.bybit.com/en/help-center/article/FAQ-Dual-Asset']}
    dest.write_bytes((json.dumps(doc,indent=2,ensure_ascii=False,default=str)+'\n').encode())
    print(dest.name,digest(dest))
    print('Validated both public ETH quote snapshots and the different-direction official fixture, no terminal order evidence.')


if __name__=='__main__':
    main()

