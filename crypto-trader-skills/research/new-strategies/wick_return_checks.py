import sys,json,gzip,math
from pathlib import Path
from hashlib import sha256
from collections import Counter,defaultdict
SRC=Path(__file__).resolve().parent;sys.path[:0]=[str(SRC),str(SRC.parents[1])]
from holdout_calendar import utc_date
from btc_print_check_replay import leg
def load(p):return json.loads(gzip.decompress(p.read_bytes()))
def verify():
 result=SRC/"wick_return_results.json.gz";plots_file=SRC/"wick_return_native.json.gz"
 assert sha256(result.read_bytes()).hexdigest()=="8857230407e223ea836244ae0b52d3323b644ff11313239f486a03ca9a265269"
 assert sha256(plots_file.read_bytes()).hexdigest()=="3966fca138c054fe0c7d5296476e525e551b3a920bc23b9afeac2eec0e02a184"
 z=load(result);native=load(plots_file);assert z["source"]==native["source"]
 doc=(SRC/"wick_return_protocol.md").read_bytes().replace(b"\r\n",b"\n")
 assert sha256(doc[:-1]+b"\r\n").hexdigest()==z["protocol"]
 terms=load(SRC/'openlot_802_market.json.gz')['products'];legs=0;allplots=0;tested=0
 for label,b in z['blocks'].items():
    m=defaultdict(lambda:defaultdict(dict))
    for n,h in b['archive_hashes'].items():
        f=SRC/n;assert sha256(f.read_bytes()).hexdigest()==h
        for page in load(f):
            target=m['demo' if '_demo_' in n else 'production'][page['symbol']]
            for r in page['rows']:assert target.setdefault(r[0],r)==r
    plots={s:{t:(lo,hi) for t,lo,hi in rows} for s,rows in native['states'][label].items()}
    recorded={e['t']:e for e in b['events']};counts=Counter();allplots+=sum(len(v) for v in plots.values())
    start=utc_date('2026-07-11' if label=='july' else '2026-11-22')
    for t in range(start+259200,start+864000,300):
        if t%3600 not in (300,1200,2100):continue
        k=t-1200;items={};unknown=False
        for s,v in plots.items():
            low,high=v.get(k,(None,None))
            if low is None and high is None:unknown=True;continue
            priorlo,priorhi=v.get(k-900,(None,None));new=1 if low is not None else -1
            old=-1 if priorhi is not None else 1
            if new==old:continue
            ss=priorlo if old==1 else priorhi
            a=[r for i in range(k,k+900,60) if (r:=m['demo'][s].get(i)) and r[5]>0]
            assert a and ss is not None
            w=(min(q[3] for q in a) if old==1 else max(q[2] for q in a));close=a[-1][4]
            items[s]=(old,ss,w,close)
        if unknown:assert t not in recorded;counts['unknown_source']+=1;continue
        if not items:assert t not in recorded;counts['no_wick_flip']+=1;continue
        e=recorded[t];assert set(e['anchors'])==set(items)
        for s,(old,ss,w,c) in items.items():
            q=e['anchors'][s];assert (q['wick'],q['close'],q['fade'])==(w,c,old) and math.isclose(q['stop'],ss,rel_tol=1e-9) and (old*(c-ss)>0)==q['reject']
            assert old*(ss-w)>0;tested+=1
        ds={x[0] for x in items.values()};rejs=[side*(c-ss)>0 for side,ss,w,c in items.values()]
        state=('close_confirmed_or_equal' if not any(rejs) else 'mixed_close_support' if not all(rejs) else 'opposed_anchors' if len(ds)>1 else 'qualified' if any(old*(c-w)>.001335*(c+w) for old,ss,w,c in items.values()) else 'small_wick')
        assert e['verdict']==state;counts[state]+=1
    assert counts==b['counts'] and sum(counts.values())==504
    for typ in ('gated','all_original'):
        for v,arms in b['models'][typ].items():
            for arm,account in arms.items():
                for e in account['events']:
                    if e['standalone']['status']!='modeled':continue
                    t=e['t'];anchor=next(iter(recorded[t]['anchors'].values()));ds=anchor['fade'] if typ=='gated' else anchor['original']
                    side=1 if arm=='all_long' else ds if arm=='candidate' else -ds;vals=[]
                    for s in ('BTCUSD','ETHUSD','SOLUSD','XRPUSD'):
                        status,p=leg(m[v],terms[v][s],s,t,side);assert status=='modeled';vals.append(p['net']);legs+=1
                    assert math.isclose(sum(vals),e['standalone']['net'],abs_tol=1e-9)
 print(dict(source_plot_rows=allplots,scheduled=1008,original_flips_on_known_clocks=tested,priced_leg_checks=legs))
if __name__=='__main__':verify()
