from collections import Counter
from hashlib import sha256
from pathlib import Path
from bs4 import BeautifulSoup
import json
import re

p = Path(__file__).resolve().parent
index = json.loads((p / 'index-receipts.json').read_bytes())
related = json.loads((p / 'related-index-receipts.json').read_bytes())

def read(name, receipts):
    data = (p / f'{name}.body').read_bytes()
    assert sha256(data).hexdigest() == receipts[name]['sha256']
    return data

def indexed_json(name):
    return json.loads(read(name, index | related))

assert indexed_json('github-repositories')['total_count'] == 0
assert indexed_json('source-archive-origin') == indexed_json('source-archive-origin-alias') == []
assert indexed_json('github-author-gists') == []
account_repos = indexed_json('github-author-alinwo')
assert [(x['full_name'],x['language'],x['fork']) for x in account_repos] == [('alinwo/documentation-examples','C#',True)]
assert related['original-template-public-rest']['status'] == 404
assert b'<!DOCTYPE html>' in read('original-template-public-rest-alt',related)
caller_hashes = {
    'cal':'48ec6ad44c395f91cf906de46a3f3f2e63ee35e112412be624cdb9aeaabbe3e1',
    'turtle':'0df47dfba0dfa4a120f23e5a76ddf1a2d63d8cd8846e2fca904361264f7bd47f',
    'ema':'a550f86ce1ee9a14189a30439887a90d3505939740c49c330aac7e16bb68f95b',
}
archives = {}
for name,receipt in sorted(related.items()):
    if not name.startswith('archive-'):
        continue
    role = name.split('-')[1]
    raw = read(name, related)
    code = BeautifulSoup(raw, 'html.parser').select_one('pre').get_text().strip()
    sha = sha256(code.encode()).hexdigest()
    assert sha == caller_hashes[role]
    assert set(re.findall(r'Futures_OKCoin_\w+',code)) == {'Futures_OKCoin_BSV_USD'}
    assert not re.search(r'function\s+perform_limited_order\s*\(|(?:\$\.)?perform_limited_order\s*=\s*(?:function|\()', code)
    calls = Counter(re.findall(r'\$\.perform_limited_order\s*\(\s*"(buy|sell)"[^;\n]*,\s*true\s*,\s*"futures"\s*,\s*"closesell"',code))
    forced = {'cal':{'sell':12}, 'turtle':{'sell':3}, 'ema':{'buy':3}}[role]
    assert dict(calls) == forced
    archives[name] = {**receipt, 'caller_sha256':sha, 'forced_closesell_first_verbs':forced, 'configuration_keys':['Futures_OKCoin_BSV_USD']}

report = {
    'strategy_ids':[643,4855],
    'status':'pending',
    'new_publisher_captures':archives,
    'unused_index_probes':{name:row for name,row in (index | related).items()
        if name in {'github-repositories','github-author-alinwo','github-author-gists','source-archive-origin','source-archive-origin-alias','original-template-public-rest','original-template-public-rest-alt'}},
    'observation':'Calendar and Turtle have stable BSV-only executable callers across three dated FMZ releases each. Forced closesell carries first argument sell in those releases and buy in the same author’s EMA release. The public executable pages invoke the template by reference.',
    'unresolved':'Obtain original versioned Botvstools implementation or a publisher specification proving order-side dispatch, returned filled quantity, repricing/cancel behavior and forced-close terminal semantics. A compatible authored BTC/ETH preset and attributable settled lifecycle remain needed.',
    'results':[],
}
out=p/'round114-643-4855-botvstools-boundary.json'
out.write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode())
print(sha256(out.read_bytes()).hexdigest(), out)
