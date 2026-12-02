import hashlib
import json
from pathlib import Path
import sys

from bs4 import BeautifulSoup


scratch = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent
receipt_file = scratch / 'mining-20-issuer-notice-index.json'
receipt_bytes = receipt_file.read_bytes()
receipts = {row['label']: row for row in json.loads(receipt_bytes)}
for receipt in receipts.values():
    if 'file' in receipt:
        body = (scratch / receipt['file']).read_bytes()
        assert len(body) == receipt['bytes']
        assert hashlib.sha256(body).hexdigest() == receipt['sha256']

index = receipts['fcoin-listing-source']
original = receipts['documented-referendum-live']
snapshot = receipts['documented-referendum-available']
notice_title = '[11-04] FMex Community initiated a referendum on the proposal of FMex Sustainable Mining 2.0'
page = BeautifulSoup((scratch / index['file']).read_bytes(), 'html.parser')
matching_rows = [
    row for row in page.find_all('tr')
    if notice_title in row.get_text(' ', strip=True)
    and row.find('a', href=original['url'])
]
assert len(matching_rows) == 1
assert original['status'] == 404
assert snapshot['index']['archived_snapshots'] == {}
assert snapshot['index']['error']['code'] == 'timeout'
assert all(receipt['error'] == 'ReadTimeout' for label, receipt in receipts.items() if label.endswith('-cdx'))

report = {
    'round': 123,
    'strategy_ids': [10, 11, 358, 359],
    'coverage': [
        [10, 'Pending · mining referendum indexed; position reward credits unverified',
         'The FCoin referendum article is indexed by title and URL. The issuer body, original short-unlock band settings, March 1 conversion and per-order credits remain unverified.'],
        [11, 'Pending · mining referendum indexed; position reward credits unverified',
         'The FCoin referendum article is indexed by title and URL. The issuer body, original long-unlock band settings, March 1 conversion and per-order credits remain unverified.'],
        [358, 'Pending · mining referendum indexed; order lifecycle unverified',
         'The indexed FCoin notice identifies the referendum. The original four-value helper, dated fills and credited reward remain unavailable.'],
        [359, 'Pending · mining referendum indexed; timed cover unverified',
         'The indexed FCoin notice identifies the referendum. The two-price selector was recovered earlier. Executable depth, the timed cover and credited reward remain unavailable.'],
    ],
    'evidence': {
        'disposition': 'pending',
        'observation': 'A third-party FCoin site index links the displayed November 4 referendum title to an exact first-party article URL. The index datum gives the month and day. The 2019 archive window was an explicit lookup hypothesis.',
        'indexed_title': notice_title,
        'index_url': index['url'],
        'index_body_sha256': index['sha256'],
        'issuer_article_url': original['url'],
        'issuer_article_status': original['status'],
        'archive_availability': 'No snapshot returned with an internal availability timeout. Three CDX lookups timed out. Archive existence remains unresolved.',
        'input_receipts': receipt_file.name,
        'input_receipts_sha256': hashlib.sha256(receipt_bytes).hexdigest(),
        'r119_10_11_gap': 'Original band settings, the paired March 1 conversion input, and verified per-order reward credits remain unverified.',
        'r119_358_gap': 'The original four-value depth helper, native executable order lifecycle, timed fills and credited mining reward remain unverified.',
        'r119_359_gap': 'The historical two-price selector is known. Native executable depth, timed cover and credited reward remain unverified.',
        'reproduction': 'Run python verify_round123_fmex.py with Beautiful Soup installed, alongside the preserved captures and receipt JSON.'
    },
    'results': []
}
output = scratch / 'round123-fmex-mining-referendum-index-boundary.json'
encoded = (json.dumps(report, indent=2, ensure_ascii=False) + '\n').encode()
output.write_bytes(encoded)
print(f'{output.name} {hashlib.sha256(encoded).hexdigest()}')
