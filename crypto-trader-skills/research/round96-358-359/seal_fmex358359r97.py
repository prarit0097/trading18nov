import hashlib, json, math, re
from datetime import datetime, UTC
from pathlib import Path

def load(name): return json.loads(Path(name).read_text(encoding='utf-8'))
def sha(name): return hashlib.sha256(Path(name).read_bytes()).hexdigest()
def iso(ms): return datetime.fromtimestamp(ms/1000, UTC).isoformat(timespec='milliseconds')

fixtures = load('fixtures358359r97.json')
observed = load('execution358359r97.json')
scan = load('fmex-source-scan-r97.json')
pin_a = Path('358-pinned.js').read_text(encoding='utf-8')
pin_b = Path('359-pinned.js').read_text(encoding='utf-8')
assert re.search(r'var price = calcDepth\(depth\)', pin_a)
assert all(f'price[{i}]' in pin_a for i in range(4))
assert len(re.findall(r'function calcDepth',pin_a)) == 0
assert pin_b.count('factor*0.5/288') == 3
candidates = []
for entry in scan['deduplicated_candidate_sources']:
    code = Path(entry['file']).read_text(encoding='utf-8')
    assert sha(entry['file']) == entry['sha256']
    m = re.search(r'^function calcDepth\(([^)]*)\)\s*\{(.*?)(?=^function |\n```)', code, re.M | re.S)
    if m:
        returns = [r.strip() for r in re.findall(r'^\s*return (.*)',m[2],re.M)]
        candidates.append({'path':entry['path'],'blob':entry['sha'],'source_sha256':entry['sha256'],
                           'helper_arguments':m[1],'return_expressions':returns})
assert len(candidates)==5 and sorted([len(c['return_expressions']) for c in candidates]) == [0,0,1,1,1]
assert sorted(sum(1 for x in c['return_expressions'] if x.startswith('[')) for c in candidates)==[0,0,0,1,1]
book = fixtures['book']
mkt = book['independent_market_fill']['order']
pos = book['independent_position_update']['position']
maker = book['independent_maker_fill']['data']['results'][0]
taker_rate = mkt['fee'] * mkt['fill_price'] / mkt['quantity']
maker_rate = maker['fee'] * maker['price'] / maker['quantity']
assert math.isclose(taker_rate,0.00045,rel_tol=1e-10)
assert math.isclose(maker_rate,-0.00025,rel_tol=1e-9)
assert math.isclose(pos['realized_pnl'],-pos['taker_fee_rate']/pos['entry_price'],rel_tol=1e-10)
assert mkt['quantity']==1 and mkt['status']=='FULLY_FILLED' and mkt['type']=='MARKET' and mkt['features']==8
assert mkt['fill_price']!=pos['entry_price'] and mkt['created_at']!=pos['updated_at']
assert all(fixtures['issuer_terms_review']['primary_text_present'].values())
nil = {k:None for k in ['verified_closed_trades','win_rate','pre_fee_pnl','after_fee_pnl','rebate_pnl','mining_reward','drawdown']}
base = Path('../../round83/fmex358/fmz-native-round83-358-fmex-fee-reward-lifecycle.json')
scored = {
    'status':'pending_no_score',
    'mode':'offline unchanged-source fault probes, official schema examples and explicitly synthetic depth diagnostic',
    'scope':'FMEX inverse BTCUSD_P only. No source-supported ETH claim. Neither documented exchange snippets nor mock orders are a complete archival tape or a settlement ledger.',
    'prior_score_method_status':'No closed lifecycle inferred from any earlier diagnostic. A source failure is distinct from a working strategy with zero fills.',
    'strategies': [
        {'workbook_id':358,'published':'https://www.fmz.com/strategy/171560','metrics':nil,
         'remaining':['Pinned host/helper lineage requires a documented calcDepth(depth) returning both prices and efficiency slots, and a traceable source for depth, Amount and CoverProfit. Neither older #359 helper supplies the return interface.',
                      'For legacy #358, find the actual order-entry and later exit tape plus attributable fee/rebate and transaction unlock credits. Previous startup replay stopped before confirmed fills.']},
        {'workbook_id':359,'published':'https://www.fmz.com/strategy/171042','metrics':nil,
         'remaining':['Legacy needs at least 11 real levels on each side and separately published settlement, eligibility, and reward allocations.',
                      'Pinned default allocation cannot progress. A deployment-specific Amount setting or original working revision needs actual publication/provenance. An alternate nonzero integer block alone does not prove valid depth coverage or cap enforcement.',
                      'Need chronological full depth, queue/fills and attributed reward snapshot/settlement. One documented snapshot plus update cannot identify random ranks and allocation of any 5-minute cycle.']},
    ],
    'proof': observed,
    'source_scan':{'distinct_title_selected_blobs':len(scan['deduplicated_candidate_sources']),'tree_refs':{k:v['commit'] for k,v in scan['trees'].items()},
                   'helper_candidates':candidates,'limit':'Repository filename keyword candidates only, not a search of every file body or a proof that no private host include existed.'},
    'dates_and_isolated_fee_examples':{
        'book_snapshot':iso(book['initial']['ts']),'book_update':iso(book['update']['ts']),
        'market_fill':{'id':mkt['id'],'created':iso(mkt['created_at']),'update':iso(book['independent_market_fill']['ts']),'size':mkt['quantity'],'price':mkt['fill_price'],'fee_btc':mkt['fee'],'implied_rate':taker_rate},
        'position_example':{'update':iso(pos['updated_at']),'entry':pos['entry_price'],'quantity':pos['quantity'],'realized_pnl_btc':pos['realized_pnl'],'fee_rate':pos['taker_fee_rate'],'coincides_with_entry_fee_only':True},
        'maker_fill':{'created':iso(maker['created_at']),'price':maker['price'],'size':maker['quantity'],'fee_btc':maker['fee'],'implied_rate':maker_rate},
        'attribution':'Separate publisher API examples with differing timestamps/prices. Position realized-PnL example matches its own entry commission and is no proof of a close, transfer or #358/#359 reward. No assumed joins.'},
    'author_rank_policy_comparison':{**fixtures['issuer_terms_review'], 'publication_date':'2020-07-03',
        'source_relation':'Same author explanatory FMZ article, distinct from testnet-account settlement evidence.',
        'cycles_per_day':288,'have_same_rank_weights_in_both_ledgers':True,'rank_factor_sum_per_side':0.5,
        'display_normalization_divided_by_policy_same_rank_and_account_share':0.5,
        'magnitude_scope':'Pure equal-rank/participant-share denominator comparison. Synthetic grid output includes candidates that the replacement threshold never sent. No implication the sample date used July terms, that the displayed rank survived an actual insertion, or that any credit was earned.'},
    'prior_complementary_proof':{'path':str(base),'sha256':sha(base)},
    'input_provenance':{'sources':fixtures['sources'],'issuer_archive':book['issuer_url'],'issuer_html_sha256':book['issuer_html_sha256']},
    'artifact_hashes':{name:sha(name) for name in ['fetch_fmex358359r97.py','fmex-source-scan-r97.json','stage_fmex358359r97.py','fixtures358359r97.json','verify-source358359r97.cjs','execution358359r97.json']},
}
p = Path('fmz-native-round97-358-359-depth-and-reward.json')
p.write_text(json.dumps(scored,indent=2)+'\n',encoding='utf-8')
print(p, sha(p))

