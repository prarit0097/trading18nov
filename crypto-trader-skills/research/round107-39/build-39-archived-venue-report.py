import hashlib
import html
import json
import re
from pathlib import Path


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source(path):
    document = Path(path).read_text(encoding='utf-8')
    if '<pre>' in document:
        return html.unescape(re.search(r'<pre>(.*?)</pre>', document, re.S).group(1))
    return re.search(r'```\s*javascript\s*\n(.*?)\n```', document, re.S).group(1)


def normalize(code):
    return '\n'.join(line.rstrip() for line in code.strip().splitlines())


def evidence(path, url):
    return {'url': url, 'bytes': Path(path).stat().st_size, 'sha256': digest(path)}

release = 'https://www.fmz.com/strategy/144257'
control = 'https://www.fmz.com/strategy/149489'
archive = 'https://web.archive.org/web/'
archive_path = 'archive_identity.raw'
control_path = 'comparison149489-archive.raw'
script = normalize(source(archive_path))
control_code = source(control_path)
assert all(marker not in script for marker in ('/*backtest', '"eid"', 'exchanges:', 'GetName(', 'GetLabel('))
assert all(pair in script for pair in ('ETH_BTC', 'ETH_USDT', 'BTC_USDT'))
source_line_count = len(script.splitlines())
assert re.search(r'var hedgeDiff = 0\.0007\b', script)
assert re.search(r'var hedgeAmount = 0\.1\b', script)
assert re.search(r'if \(tickerA\.Buy - tickerBC\.Sell > hedgeDiff', script)
assert re.search(r'if \(tickerBC\.Buy - tickerA\.Sell > hedgeDiff', script)
assert 'Sleep(500)' in script
control_config = re.search(r'(?ms)^/\*backtest\s*\n(.*?)\*/', control_code).group(1)
control_venues = json.loads(re.search(r'(?m)^exchanges: (.+)$', control_config).group(1))
assert [item['eid'] for item in control_venues] == ['OKEX'] * 3
assert [item['currency'] for item in control_venues] == ['BTC_USDT', 'LTC_USDT', 'LTC_BTC']
revisions = json.loads(Path('githistory.raw').read_text(encoding='utf-8'))
assert len(revisions) == 3
file_name = '60%E8%A1%8C%E4%B8%89%E8%A7%92%E5%AF%B9%E5%86%B2%E7%AD%96%E7%95%A5%E6%95%99%E5%AD%A6.md'
revision_evidence = []
for revision in revisions:
    sha = revision['sha']
    path = f'revision-{sha[:7]}.raw'
    assert normalize(source(path)) == script
    revision_evidence.append(dict(evidence(path, f'https://raw.githubusercontent.com/fmzquant/strategies/{sha}/{file_name}'), commit=sha, date=revision['commit']['author']['date']))
fork = json.loads(Path('olderforkhead.raw').read_text(encoding='utf-8'))
fork_name = '60%E8%A1%8C%E4%B8%89%E8%A7%92%E5%AF%B9%E5%86%B2%E7%AD%96%E7%95%A5%EF%BC%88%E6%95%99%E5%AD%A6%EF%BC%89.md'
assert normalize(source('olderfork.raw')) == script
assert digest('revision-7853bb2.raw') == '256e03f1cbd2f4338bda518c9ce5a1c43dab2a5f60d4852b5dca21261d277c3f'
report = {
    'schema': 'fmz.native.strategy-coverage.v1',
    'coverage': {'id': 39, 'historical_market_reruns': 0, 'new_order_attempts': 0},
    'results': [{'id': 39, 'status': 'Pending · original 2019 release verifies generic pair roles', 'reason': 'The full August 22, 2019 archive matches all three later upstream source exports and gives pair roles without venue IDs or an embedded preset. A same-day capture of a different LTC triangle preserves explicit OKEX venue IDs. Original A/B account mapping, applied fees and completed fills remain unverified.'}],
    'source': {
        'release': release,
        'release_date': '2019-04-16',
        'original_archive': evidence(archive_path, f'{archive}20190822122453id_/{release}'),
        'archive_discovery': evidence('waybackretry.raw', 'https://archive.org/wayback/available?url=https%3A%2F%2Fwww.fmz.com%2Fstrategy%2F144257&timestamp=20190501'),
        'normalized_source_lines': source_line_count,
        'normalized_source_sha256': hashlib.sha256(script.encode('utf-8')).hexdigest(),
        'normalization': 'HTML entity decoding, LF line endings and trimming trailing per-line whitespace and outer blank lines.',
        'pair_roles': {'A': 'ETH_BTC', 'B': 'ETH_USDT', 'C': 'BTC_USDT in the same physical spot account as B'},
        'strict_trigger_btc_per_eth': '0.0007', 'amount_eth': '0.1', 'loop_tail_sleep_ms': 500,
        'github_revisions': revision_evidence,
        'older_mirror': dict(evidence('olderfork.raw', f'https://raw.githubusercontent.com/hyxxsfwy/FMZ-Strategies/{fork["sha"]}/{fork_name}'), mirror_head_date=fork['commit']['author']['date']),
    },
    'positive_archive_control': {
        **evidence(control_path, f'{archive}20190822110418id_/{control}'),
        'date': '2019-05-25', 'author': 'shoujing', 'saved_venues': control_venues,
        'scope': 'A same-day FMZ strategy capture preserves a saved exchange list. This is a different single-venue LTC strategy by a different author.'
    },
    'supporting_sources': {
        'contemporaneous_fmz_branded_tutorial': {
            'page': 'https://jingyan.baidu.com/article/91f5db1b69526a1c7e05e340.html', 'dated': '2019-04-20',
            'image': evidence('guide_image.jpg', 'https://exp-picture.cdn.bcebos.com/0fb94656d53da82451360e66306651598440cb77.jpg'),
            'observation': 'Image shows the source excerpt and Copy and Backtest button. No exchange selection or result is visible.'
        },
        'dated_fmz_platform_guide': {
            **evidence('docs_20190417.raw', 'https://raw.githubusercontent.com/wwbustb/fmz-docs/be91049c2a5d436cc9049e1b4228ef474a50077f/doc/getting_started.rst'),
            'observation': 'Lists several supported exchange adapters and explains that saved backtest configuration can be embedded in source. The adapter list does not associate a venue with this release.'
        },
        'author_sibling': {'url': 'https://www.fmz.com/strategy/144406', 'observation': 'The April 17 exchange-named sibling is an OKEX futures calendar spread with two contracts. Its venue does not bind this spot triangle.'},
        'reader_comment': {'url': release, 'observation': 'The later reader error 50011 is consistent with OKX rate limiting. It includes no lane identity and no author configuration.'},
    },
    'remaining_requirements': ['Author/export evidence identifying distinct A/B physical venues, pair adapters and applicable account fees.', 'Enough synchronized historical depth and eligible causal execution to identify all three settled legs and account for shared holdings once.'],
    'prior_market_checks': ['fmz-native-round81-39-triangle-receipt-clock.json', 'round98-39/fmz-native-round100-39-kraken-route-screen.json'],
}
Path('fmz-native-round107-39-archived-venue-boundary.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

