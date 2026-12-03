import gzip,json
from pathlib import Path
from decimal import Decimal as D
from collections import Counter
from hashlib import sha256
ROOT=Path(__file__).resolve().parent
def verify():
 p=ROOT/'reversal_price_source.json.gz'
 raw=p.read_bytes();assert sha256(raw).hexdigest()=="ca0590472fdeaf0c6a8584cc2f33f3a96cbd06144d3de88de565e5f500373622"
 z=json.loads(gzip.decompress(raw))
 def digest(path):return sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
 assert digest(ROOT/'reversal_price_protocol.md')==z['source_hashes']['protocol']
 assert digest(ROOT.parent/'delta_pinets_worker.mjs')==z['source_hashes']['original_worker']
 assert z['source_hashes']['original']=="4cfcd67fe729dbb792aba49d34e4f20b96edf31a2fd2244848f64bf31cbb1d1b"
 total=casecount=0;terms={}
 for tag,period in z['blocks'].items():
    for name,h in period['archives'].items():assert sha256((ROOT/name).read_bytes()).hexdigest()==h
    clocks=period['clocks'];snap=period['snapshots'];events={e['t']:e['anchors'] for e in period['events']}
    assert len(clocks)==len({x['t'] for x in clocks})==504 and all(x['t']%3600 in (300,1200,2100) for x in clocks)
    tally=Counter();anchors=Counter();dups=Counter();zero_source=0
    for clock in clocks:
        t=clock['t'];rows=clock['source'];signs=set();identified={};missing=False
        for sym,x in rows.items():
            if 'missing' in x:missing=True;continue
            old_key=x['before'];new_key=x['after'];pre=snap[old_key];post=snap[new_key]
            oldgroup,i=old_key.rsplit('/',1);group,j=new_key.rsplit('/',1)
            assert oldgroup==group and group.startswith(sym+'-') and int(i)+1==int(j)
            l=sum((D(str(k[1])) for k in pre['open']),D(0));r=sum((D(str(k[1])) for k in post['open']),D(0))
            assert l==D(x['inventory_before']) and r==D(x['inventory_after'])
            assert all(k[-1]<t-1200 for k in pre['open']) and all(k[-1]<=t-1200 for k in post['open'])
            if x['vol']==0:zero_source+=1
            side=(r>0)-(r<0)
            names={-1:{'Short1','Short2'},1:{'Long1','Long2'}}.get(side,set())
            named=[k for k in post['open']+post['lastClosed'] if k[-1]==t-1200 and k[0] in names and side*k[1]>0]
            flip=l*r<0 and len(named)>0 and any(side*k[1]>0 for k in post['open'])
            assert flip==(x['status']=='reversal')
            if flip:
                signs.add(side)
                qty=sum(abs(D(str(k[1]))) for k in named);basis=sum(D(str(k[2]))*abs(D(str(k[1]))) for k in named)/qty
                identified[sym]=side,basis,{k[0] for k in named};dups[len(named)]+=1
        code='missing_source' if missing else 'opposed_anchors' if len(signs)==2 else 'signal' if signs else 'no_reversal'
        assert clock['verdict']==code;tally[code]+=1
        if code=='signal':
            assert set(identified)==set(events[t])
            for sym,(side,basis,names) in identified.items():
                a=events[t][sym];assert side==a['side'] and basis==D(a['reference']) and names==set(a['names'])
                anchors[(sym,side)]+=1
        else:assert t not in events
    assert tally==period['counts'];total+=len(clocks);casecount+=len(snap);terms[tag]=[dict(tally),dict(anchors),dict(dups),zero_source]
 print(sh(p.read_bytes()),dict(clocks=total,unique_prefixes=casecount,periods=terms))
def sh(b):return sha256(b).hexdigest()
if __name__=='__main__':verify()
