from pathlib import Path
from types import FunctionType
from collections import Counter,defaultdict
from decimal import Decimal as D
import sys
ROOT=Path(__file__).resolve().parent;SRC=ROOT;sys.path[:0]=[str(SRC),str(SRC.parents[1])]
from reversal_transfer_extract import raw,row,COINS,h
from grid_release import load,seal
from reversal_price import fold
from reversal_price_cap_check import buy_caps
DATES={'august':('2026-08-14',None),'november':('2026-11-14',None)}
def project(markets,source):
    out={}
    for label,block in source['blocks'].items():
        tape,hs=markets[label];clocks=sorted({u for e in block['events'] for u in range(e['t']-60,e['t']+601,60)})
        out[label]=dict(sources=hs,windows={v:{s:[[r[k] for k in ('time','open','high','low','close','volume')] for u in clocks if (r:=tape[v,'1m',s].get(u))] for s in list(COINS)+['MARK:'+s for s in COINS]} for v in ('demo','production')})
    return out
def unpack(pack):
    out={}
    for label,b in pack.items():
        tape=defaultdict(dict)
        for v,m in b['windows'].items():
            for s,items in m.items():tape[v,'1m',s]={r[0]:row(r) for r in items}
        out[label]=(tape,b['sources'])
    return out
def run(source,markets):
    f=FunctionType(fold.__code__,dict(fold.__globals__,BLOCKS=DATES,archives=lambda label,unused:markets[label]))
    terms=load(SRC/'openlot_802_market.json.gz')['products'];out={}
    for label,b in source['blocks'].items():
        z=f(label,b,terms);tape=markets[label][0];source_events={e['t']:next(iter(e['anchors'].values()))['side'] for e in b['events']};caps={}
        for venue,data in z['venues'].items():
            cases=[]
            for r in data['arms']['candidate']['events']:
                t=r['t'];x=r['standalone'];side=source_events[t]
                if x['status']!='modeled':cases.append(dict(t=t,side=side,status=x['status']));continue
                if side<0:cases.append(dict(t=t,side=side,status='sell_limit_unknown',net=x['net'],stress=x['stress']));continue
                limits=buy_caps(t,venue,tape,terms[venue]);failed={}
                for s,leg in x['legs'].items():
                    op=D(str(leg['entry']));lo=D(str(tape[venue,'1m',s][t]['low']))
                    if op>limits[s]:failed[s]=dict(entry=str(op),cap=str(limits[s]),low=str(lo),no_compatible_print=lo>limits[s])
                cases.append(dict(t=t,side=side,status='incompatible_open' if failed else 'compatible_buy_open',failures=failed,net=x['net'],stress=x['stress']))
            caps[venue]=cases
        z['caps']=caps;out[label]=z
        for venue,b0 in z['venues'].items():
            a=b0['arms']['candidate'];print(label,venue,z['counts'],a['standalone'],a['account']['terminal_net'],Counter(x['status'] for x in caps[venue]),flush=True)
    return out
if __name__ == '__main__':
    source_path = SRC / 'reversal_transfer_source.json.gz'
    input_path = SRC / 'reversal_transfer_inputs.json.gz'
    source, pack = load(source_path), load(input_path)
    expected = load(SRC / 'reversal_transfer_results.json.gz')
    assert expected['source'] == h(source_path.read_bytes())
    assert expected['inputs'] == h(input_path.read_bytes())
    protocol = (SRC / 'reversal_transfer_protocol.md').read_bytes().replace(b'\r\n', b'\n')
    assert protocol.endswith(b'\n')
    assert expected['protocol'] == h(protocol[:-1] + b'\r\n')
    for name, digest in {
        'reversal_price.py': 'a35785aff1a2fc892cb4e986fa2aa0eb603bf5f6d0eccbade4d791656547348c',
        'reversal_price_cap_check.py': '358d2dcb1db340cb9fd6eb4904ba65002400b2e03c66c8ce15d900f2b27fcddf',
    }.items():
        assert h((SRC / name).read_bytes().replace(b'\r\n', b'\n')) == digest
    if '--raw' in sys.argv:
        markets, conflicts = raw()
        assert conflicts == expected['conflicts'] == 0
        assert project(markets, source) == pack
    else:
        markets = unpack(pack)
    assert run(source, markets) == expected['blocks']
    print('Original protection, controls, caps and chronological accounts reproduced.')
