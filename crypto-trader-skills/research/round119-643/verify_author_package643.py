"""Regenerate the compact #643 boundary from the previously collected public receipts."""
from hashlib import sha256
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent
INPUTS = {
    '643-guide-cdx.json': '6c84acefd2850c5ce470f0a994c46a6a6d72bb3ec74d32103e6bcc7d54ab6794',
    'dated-calendar-replay-manifest.json': 'c668ae076abfefd8eb29e33b2e4a35f8c2a03424cc46afb50b519d148ded94a6',
    'wpdm23363-request-manifest.json': '2e2063d4f430ace8a3ff644b512393e12be3553365f56b9c062eb6c994649394',
}


def checked(name, digest, length=None):
    data = (ROOT / name).read_bytes()
    assert sha256(data).hexdigest() == digest, name
    assert length is None or len(data) == length, name
    return data


index, guides, requests = [json.loads(checked(name, digest)) for name, digest in INPUTS.items()]
assert {row[1] for row in index[1:]} == {row['archive_timestamp'] for row in guides}
assert len(guides) == 3
for row in guides:
    assert row['status'] == 200 and 'wpdmdl=23363' in row['download_routes'][0]
    raw = checked(f"alinwo-calendar-{row['archive_timestamp']}.html", row['body_sha256'], row['body_bytes'])
    for field in (b'Botvstools', b'jiacha_monitor', b'hulie_monitor', b'ok_future_target', b'5.62 KB'):
        assert field in raw

outcomes = {row['name']: row for row in requests}
landing = outcomes['wpdm23363-archived-dec-landing']
assert landing['status'] == 200 and '20210510055639id_' in landing['url']
for label in ('wpdm23363-archived-aug-download', 'wpdm23363-archived-dec-download', 'wpdm23363-current-exact-package'):
    row = outcomes[label]
    assert row['status'] == 404 and row['content_type'] == 'text/html'
for row in requests:
    assert not checked(row['file'], row['sha256'], row['bytes']).startswith(b'PK\x03\x04')
landing_body = checked(landing['file'], landing['sha256'], landing['bytes'])
assert b'2019-07-17T14:18:41+00:00' in landing_body and b'5.62 KB' in landing_body and b'wpdmdl=23363' in landing_body

report = {
    'id': 643,
    'title': 'Dated author guide and Botvstools package boundary',
    'coverage': [[643, 'Pending — original Botvstools package identified',
                  'Three 2019 author captures confirm that the main strategy requires a separate Botvstools template and identify ZIP 23363. The archived landing page dates the 5.62 KB package to July 17, 2019. Two dated ZIP requests and the current package request returned HTML 404. The numeric contract targets, helper body, and attributable historical close remain unverified.']],
    'results': [],
    'closed_replays': 0,
    'metrics': None,
    'guide_capture_receipts': [{key: row[key] for key in ('archive_timestamp','url','body_sha256')} for row in guides],
    'package': {'id': 23363, 'created_and_last_updated': '2019-07-17', 'archive_size': '5.62 KB',
                'guide_fields': ['jiacha_monitor','hulie_monitor','ok_future_target'],
                'architecture': 'Save Botvstools as an FMZ template and select it as the main strategy dependency.',
                'request_receipts': [{key: row[key] for key in ('name','url','status','file','sha256','bytes')} for row in requests]},
    'input_sha256': INPUTS,
    'reproduction': 'Run python verify_author_package643.py from the existing round119/helper643 scratch folder. The script checks the retained guide and request bodies against the three pinned manifests, then regenerates this report. The release needs only this report and the verifier.',
}
body = (json.dumps(report, indent=2, ensure_ascii=False) + '\n').encode()
output = ROOT / 'round119-643-author-package-boundary.json'
output.write_bytes(body)
print(output.name, sha256(body).hexdigest())