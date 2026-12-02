"""Verify public package metadata/archive probes and dated caller history for #643/#4855."""
from hashlib import sha256
from pathlib import Path
import json, re

ROOT = Path(__file__).resolve().parent
PINS = {
    'wpdm-public-metadata-manifest.json':'8a4bd39c6c82c98f99cb7fb8bf5c0f41b2cfcfa76f07ae2fde16213520f51a8b',
    'wpdm-storage-archive-manifest.json':'7f71ec38f5d2ce8d7228b3a12a8327baa33f3311c915c4864f6afa478fd125b2',
    'pinned-mirror-history-manifest.json':'e82b4e1ae32a89573cc97175c35440da9896036551379447200efa96fa5d8f77',
}

def checked(name,digest,length=None):
    raw=(ROOT/name).read_bytes()
    assert sha256(raw).hexdigest()==digest and (length is None or len(raw)==length), name
    return raw

metadata,storage,histories=[json.loads(checked(name,digest)) for name,digest in PINS.items()]
public = {item['label']:item for item in metadata}
archived = {item['name']:item for item in storage}

def index_payload(row):
    return json.loads(checked(row['file'],row['sha256'],row['bytes']))

for row in metadata+storage:
    if 'file' in row:
        checked(row['file'],row['sha256'],row['bytes'])
assert index_payload(public['archived-wordpress-oembed'])==[]
assert index_payload(public['archived-wordpress-manager-package'])==[]
assert index_payload(archived['wayback-wpdm-storage-archives'])==[]
assert index_payload(archived['wayback-5404-package-add-on'])==[]
assert index_payload(archived['wayback-5404-observed-shortlink'])==[]
assert index_payload(archived['common-crawl-2019-35-wpdm-storage'])['message'].startswith('No Captures found')
assert public['wordpress-public-media']['status']==public['wordpress-publisher-oembed']['status']==404

contents={}
for mirror in histories:
    assert mirror['status']==200
    log=json.loads(checked(mirror['file'],mirror['sha256'],mirror['bytes']))
    assert [x['sha'] for x in log]==[x['sha'] for x in mirror['commits']]
    for revision in mirror['commits']:
        raw=checked(revision['file'],revision['sha256'],revision['bytes'])
        if revision['http_status']==404:
            assert mirror['kind']=='turtle' and b'404: Not Found' in raw
            continue
        assert revision['http_status']==200
        code=max(re.findall(rb'```\s*(?:javascript|js)?\s*(.*?)```',raw,re.S),key=len)
        assert sha256(code).hexdigest()==revision['executable_sha256']
        keys=sorted({x.decode() for x in re.findall(rb'Futures_OKCoin_[A-Z]+_USD',code)})
        assert keys==['Futures_OKCoin_BSV_USD'] and not revision['embedded_helper_definition']
        assert code.count(b'$.perform_limited_order(')==revision['calls_to_helper']
        if mirror['kind']=='calendar':
            assert revision['declared_target']==['bsv'] and revision['calls_to_helper']==36
        else:
            assert revision['calls_to_helper']==10
        key=(mirror['kind'],revision['executable_sha256'])
        item=contents.setdefault(key,{'kind':mirror['kind'],'market_config_keys':keys,
                'explicit_target':revision['declared_target'],'helper_calls':revision['calls_to_helper'],
                'executable_sha256':revision['executable_sha256'],'available_revisions':[]})
        item['available_revisions'].append({'repo':mirror['repo'],'commit':revision['sha'],
                                           'committed_utc':revision['date_utc'],'source_url':revision['source_url']})
assert len(contents)==2

def compact(row):
    return {key:row[key] for key in ('label','name','url','source','status','http_status','indexed_count','error','sha256') if key in row}

report={'strategy_ids':[643,4855],
        'coverage':[
            [643,'Pending — dated BSV caller lineage; original helper and BTC/ETH map unavailable',
             'The 2019 and 2023 available calendar revisions have identical executable code with only BSV settings and target bsv. Public metadata and archive checks surfaced no filename or package body for the original Botvstools. BTC/ETH parameters and an attributable closed cycle remain unverified.'],
            [4855,'Pending — original Turtle Soup template and BTC/ETH preset unavailable',
             'Available 2019 Turtle Soup revisions have identical BSV-only configuration and import the same order-helper name. Public indexes yielded no payload for the separate 5404 package. Exact version linkage, helper behavior and a closed BTC/ETH cycle remain unverified.']],
        'results':[], 'metrics':None, 'closed_replays':0,
        'public_route_receipts':[compact(row) for row in metadata+storage],
        'versioned_caller_programs':list(contents.values()),
        'known_overlap':{'round63_and_round78':'The August 2019 #643 guide and package identification predate Round119. Round119 added an October and December guide capture.',
                         'round95':'The live and archived core WordPress package record were prior controls. Parent-filtered media, oEmbed, WPDM add-on, and the developer-documented download-manager-files archive path are distinct.'},
        'primary_route_references':{'wpdm_2019_storage_path':'https://www.wpdownloadmanager.com/support/search/all%20downloads/page/107/',
                    'wordpress_media':'https://developer.wordpress.org/rest-api/reference/media/',
                    'wpdm_optional_api':'https://imsas.github.io/wpdm-rest-api-docs/'},
        'required':'Proven publisher package containing the matching executable template and BTC/ETH installation settings. An authored BTC/ETH fill and close need causal market and account evidence.',
        'reproduction':'Run python verify_botvstools_round120.py from the retained round120/botvstools scratch directory. It verifies raw input hashes and caller revision source, then regenerates this report.',
        'input_sha256':PINS}
body=(json.dumps(report,indent=2,ensure_ascii=False)+'\n').encode(); out=ROOT/'round120-643-4855-wpdm-and-historical-caller-boundary.json';out.write_bytes(body)
print(out.name,sha256(body).hexdigest())