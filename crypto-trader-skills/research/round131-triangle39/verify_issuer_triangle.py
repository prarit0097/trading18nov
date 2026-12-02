from bisect import bisect_right
from collections import Counter
from datetime import datetime,timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import gzip,heapq,itertools,json
p=Path(__file__).resolve().parent
start,end=1760130840000,1760131800000
gate=D(".0007")
def utc(t):
    return datetime.fromtimestamp(t/1000,timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")
def loadj(name):
    return json.loads((p/name).read_bytes())
def hashfile(name):
    return sha256((p/name).read_bytes()).hexdigest()
class Book:
    def __init__(self):
        self.bids={}; self.asks={}; self.bh=[]; self.ah=[]
    def update(self,side,price,qty):
        book,heap,mult=(self.bids,self.bh,-1) if side=="bid" else (self.asks,self.ah,1)
        if qty<=0:
            book.pop(price,None)
        else:
            if price not in book:
                heapq.heappush(heap,mult*price)
            book[price]=qty
    def top(self):
        while self.bh and -self.bh[0] not in self.bids: heapq.heappop(self.bh)
        while self.ah and self.ah[0] not in self.asks: heapq.heappop(self.ah)
        bid,ask=-self.bh[0],self.ah[0]
        return bid,ask,self.bids[bid],self.asks[ask]
def gate_books(market,short):
    receipt=loadj(f"gate-issuer-{market}-anchor-to-target.json")
    assert hashfile(receipt["slice_file"])==receipt["slice_sha256"]
    witnesses=[]
    snaps=[]
    count=Counter()
    with gzip.open(p/f"gate-{short}-slice.gz","rt") as stream:
        prior=0
        for line in stream:
            r=json.loads(line)
            a,b=D(r["asks"][0][0]),D(r["bids"][0][0])
            assert b<a and 0<=r["current"]-r["update"]
            if prior>r["current"]: count["snapshot_archive_adjacent_time_reversals"]+=1
            prior=r["current"]
            row=(r["current"],r["update"],r["id"],b,a,D(r["bids"][0][1]),D(r["asks"][0][1]))
            if row[0]<end+5000:
                snaps.append(row)
    snaps.sort(key=lambda row: row[:3])
    latest_by_id={row[2]:row for row in snaps}
    book=Book()
    native=[]
    seq=None
    def compare(uid):
        if uid not in latest_by_id:return
        count["matching_id_snapshot"]+=1
        match=latest_by_id[uid]
        top=book.top()
        if top==match[3:]:count["same_id_full_bbo_match"]+=1
        elif top[:2]==match[3:5]:count["same_id_price_only_match"]+=1
        else:
            count["same_id_price_mismatch"]+=1
            if len(witnesses)<3:witnesses.append({"id":uid,"snapshot":[str(x) for x in match[3:]],"replayed":[str(x) for x in top]})
    with gzip.open(p/receipt["slice_file"],"rt") as stream:
        for clock,group in itertools.groupby(stream,key=lambda line:line.split(",",1)[0]):
            t=int(D(clock)*1000)
            for line in group:
                _,s,action,price,size,first,merged=line.strip().split(",")
                bidask="bid" if s=="2" else "ask"
                shelf=book.bids if s=="2" else book.asks
                price,amt=D(price),D(size)
                first,merged=int(first),int(merged)
                if action=="set":
                    assert seq in (None,first) and merged==0
                    seq=first
                    book.update(bidask,price,amt)
                    count["initial_snapshot_levels"]+=1
                else:
                    if first != seq+1: count["sequence_gaps"]+=1
                    qty=shelf.get(price,D(0))+(amt if action=="make" else -amt)
                    if qty<0: count["negative_sizes"]+=1
                    book.update(bidask,price,qty)
                    count[action]+=1
                    seq=first+merged-1
                    compare(seq)
            bid,ask,bqty,aqty=book.top()
            if bid>=ask:count["crossed_states"]+=1
            elif start-6000<=t<end+5000:native.append((t+100,t,seq,bid,ask,bqty,aqty))
    return snaps,native,{"metrics":dict(count),"mismatch_examples":witnesses,"stream_sha256":receipt["sha256"],
                         "archive_url":receipt["url"],"raw_path":receipt["slice_file"],"raw_sha256":receipt["slice_sha256"],
                         "snapshot_stream_sha256":hashfile(f"gate-{short}-slice.gz")}
def bybit_books():
    receipt=loadj("bybit-issuer-anchored-window.json")
    assert receipt["native_updates_id_difference_counts"]=={"1":325071}
    assert hashfile(receipt["target_raw_file"])==receipt["target_raw_sha256"]
    initial=receipt["derived_prefix_anchor"]
    book=Book()
    for side in ("bid","ask"):
        for px,qty in initial[side+"s"]:
            book.update(side,D(px),D(qty))
    seq=initial["sequence_id"]
    states=[(initial["ts"],initial["cts"],seq,*book.top())]
    with gzip.open(p/receipt["target_raw_file"],"rt") as stream:
        for line in stream:
            row=json.loads(line)
            assert row["type"]=="delta" and row["data"]["u"]==seq+1
            seq=row["data"]["u"]
            for side,native_side in (("bid","b"),("ask","a")):
                for px,qty in row["data"][native_side]:
                    book.update(side,D(px),D(qty))
            assert book.top()[0]<book.top()[1]
            states.append((row["ts"],row["cts"],seq,*book.top()))
    return states, receipt
def measure(inputs,times):
    stamps=[[r[0] for r in area] for area in inputs]
    all_ages=[0,0,0]
    clocks_ages=[0,0,0]
    observations,strict,fresh,depth_hits,missing=0,0,0,0,0
    peak=None
    first=None
    gaps=[]
    for t in times:
        indexes=[bisect_right(area,t)-1 for area in stamps]
        if min(indexes)<0:
            missing+=1
            continue
        a,b,c=[rows[i] for rows,i in zip(inputs,indexes)]
        observations+=1
        ages=[t-row[0] for row in (a,b,c)]
        venue_ages=[t-row[1] for row in (a,b,c)]
        all_ages=list(map(max,zip(all_ages,ages)))
        clocks_ages=list(map(max,zip(clocks_ages,venue_ages)))
        if max(ages+venue_ages)<=5000:
            fresh+=1
        else:
            if len(gaps)<10:gaps.append([utc(t),ages,venue_ages])
        sides=(("sell direct",a[3]-b[4]/c[3],a[5]>=D(".1") and b[6]>=D(".1") and c[5]>=D(".1")*b[4]/c[3]),
               ("buy direct",b[3]/c[4]-a[4],a[6]>=D(".1") and b[5]>=D(".1") and c[6]>=D(".1")*b[3]/c[4]))
        for side,margin,sized in sides:
            if margin>gate:
                strict+=1
                depth_hits+=sized
                if first is None:first=(t,side,margin,sized,a,b,c)
            if peak is None or margin>peak[2]:peak=(t,side,margin,sized,a,b,c)
    def show(x):
        if x is None:return None
        t,side,margin,sized,*area=x
        return {"time_utc":utc(t),"direction":side,"gap_btc_per_eth":str(margin),"displayed_size_sufficient_at_current_best_levels":sized,
                 "inputs":[{"availability_utc":utc(q[0]),"native_event_utc":utc(q[1]),"sequence":q[2],"bid":str(q[3]),"ask":str(q[4]),"bid_size":str(q[5]),"ask_size":str(q[6])} for q in area]}
    return {"complete_checks":observations,"missing_quote_checks":missing,"fresh_all_clocks_within_5s":fresh,"first_possible_stale_checks":gaps,
            "max_venue_publication_asof_age_ms":all_ages,"max_engine_clock_asof_age_ms":clocks_ages,
            "strict_threshold_hits":strict,"strict_hits_with_initial_displayed_size":depth_hits,"maximum":show(peak),"first_strict_threshold_hit":show(first)}
a,arec=bybit_books()
bs,b,brep=gate_books("ETH_USDT","eth")
cs,c,crep=gate_books("BTC_USDT","btc")
route={}
for label,lanes in (("issuer_snapshot", (a,bs,cs)),("delta_candidate",(a,b,c))):
    route[label]={"500ms":measure(lanes,range(start,end,500)),
                  "every_publication_clock":measure(lanes,sorted(set(q[0] for lane in lanes for q in lane if start<=q[0]<end)))}
pkg={"strategy_id":39,"results":[],"clock_start_utc":utc(start),"clock_end_exclusive_utc":utc(end),"strict_gate_btc_per_eth":str(gate),
     "size_eth":"0.1","market_order_route":["Bybit ETH/BTC","Gate ETH/USDT","Gate BTC/USDT"],
     "clock_method":"Causal by venue-recorded publication timestamps, as capture receipt clocks are unavailable. Bybit ts and cts. Gate snapshots use current and update. Gate delta diagnostic makes a 100ms bucket visible after another 100ms. The five-second freshness figures are reported for both source clocks.",
     "gate_issuers":{"ETH_USDT":brep,"BTC_USDT":crep},"bybit_issuer":{"native_source_snapshot":arec["native_source_snapshot"],"source":arec["issuer_zip"],"update_sequence_differences":arec["native_updates_id_difference_counts"],"target_raw_sha256":arec["target_raw_sha256"]},"route":route}
report=p/"round131-39-gate-bybit-cascade.json"
report.write_text(json.dumps(pkg,indent=2)+"\n", encoding="utf-8")
print(report,hashfile(report.name))
for k,v in pkg["gate_issuers"].items(): print(k,v["metrics"],v["mismatch_examples"])
for k,modes in route.items():
    for mode,row in modes.items():
        print(k,mode,{x:row[x] for x in row if x not in ("maximum","first_possible_stale_checks")},row["maximum"])

tick_lanes=(a,bs,cs)
columns=["asof_ms","availability_ms","native_ms","seq","bid","ask","bid_size","ask_size"]
sample_rows=[]
available=[[r[0] for r in area] for area in tick_lanes]
for cut in range(start,end,500):
    indexes=[bisect_right(clock,cut)-1 for clock in available]
    assert min(indexes)>=0
    sample_rows.append([cut,*[[row[0],row[1],row[2],*[str(v) for v in row[3:]]] for row in (lane[idx] for lane,idx in zip(tick_lanes,indexes))]])
ticks=p/"round131-39-gate-bybit-ticks.json"
ticks.write_text(json.dumps({"markets":pkg["market_order_route"],"columns":{"outer":["decision_ms","A","B","C"],"each_input":columns[1:]},"rows":sample_rows},separators=(",",":"))+"\n")
print(ticks,hashfile(ticks.name),len(sample_rows))

def skew_envelope(lanes,millis):
    availability=[[r[0] for r in row] for row in lanes]
    counts=Counter()
    best=None
    for cut in range(start,end,500):
        ranges=[]
        for row,clock in zip(lanes,availability,strict=True):
            left=bisect_right(clock,cut)-1
            right=bisect_right(clock,cut+millis)
            assert left>=0 and left<right
            ranges.append(row[left:right])
        ax,bx,cx=ranges
        variants=(
          ("sell direct",max(ax,key=lambda r:r[3]),min(bx,key=lambda r:r[4]),max(cx,key=lambda r:r[3])),
          ("buy direct",min(ax,key=lambda r:r[4]),max(bx,key=lambda r:r[3]),min(cx,key=lambda r:r[4])))
        for side,qa,qb,qc in variants:
            delta=qa[3]-qb[4]/qc[3] if side=="sell direct" else qb[3]/qc[4]-qa[4]
            counts["checks"]+=1
            if delta>gate:counts["exceeds_threshold"]+=1
            if best is None or delta>best[0]:
                best=(delta,cut,side,qa,qb,qc)
    delta,cut,side,*feeds=best
    return {"offset_ms":millis,"ticks":counts["checks"]//2,"signed_envelopes_checked":counts["checks"],"signed_envelopes_exceeding_threshold":counts["exceeds_threshold"],
            "max_envelope":{"upper_bound_gap_btc_per_eth":str(delta),"time_utc":utc(cut),"direction":side,
                 "independent_extrema":[{"publication_utc":utc(q[0]),"engine_utc":utc(q[1]),"seq":q[2],
                                        "bid":str(q[3]),"ask":str(q[4])} for q in feeds]}}
source=p/"39.md"
import re
raw=source.read_bytes()
source_sha=sha256(raw).hexdigest()
js_sha=sha256(re.search(rb'\x60\x60\x60\s*javascript\r?\n([\s\S]+?)\r?\n\x60\x60\x60',raw).group(1)).hexdigest()
assert source_sha=="256e03f1cbd2f4338bda518c9ce5a1c43dab2a5f60d4852b5dca21261d277c3f"
assert js_sha=="4c2936af9f24c6ab6402eefb7bc1bbf15707cbc1fb142fd460646c1e0c521da9"
feed_files=["gate-eth-slice.gz","gate-btc-slice.gz","bybit-issuer-anchored-window.json",
            "bybit-issuer-anchored-window.jsonl.gz",ticks.name,report.name]
buy_b=max(D(row[2][4])*D(".1") for row in sample_rows)
buy_a=max(D(row[1][4])*D(".1") for row in sample_rows)
buy_c=max(D(row[1][4])*D(row[3][4])*D(".1") for row in sample_rows)
sell_c=max(D(row[2][4])/D(row[3][3])*D(".1") for row in sample_rows)
assert buy_b<500 and buy_c<500 and buy_a<D(".03") and sell_c<D(".03")
envelopes={"source_md_sha256":source_sha,"source_js_sha256":js_sha,
           "market_files_sha256":{f:hashfile(f) for f in feed_files},
           "snapshot_feed":skew_envelope((a,bs,cs),250),"gate_delta_diagnostic":skew_envelope((a,b,c),250),
           "method":"For every source poll, take the current as-of state and all issuer-published states through t+250ms inclusive. Maximize A bid and C bid and minimize B ask independently for sell-direct; maximize B bid and minimize C ask and A ask independently for buy-direct. Each extremum can come from a different time. This deliberately upper-bounds combinations of the observed archived states. It assumes no unseen states between published Gate snapshots. The Gate delta diagnostic has occasional independent snapshot mismatches.",
           "funded_fixture_amount_bounds":{"maximum_A_BTC_buy":str(buy_a),"maximum_B_USDT_buy":str(buy_b),
                                           "maximum_C_BTC_sell":str(sell_c),"maximum_C_USDT_buy":str(buy_c),
                                           "method":"Price extrema and source multiplier bound all hypothetical leg amounts across the 1,920 ticks. Every original balance threshold, if satisfied, covers the corresponding raw amount, before fees. The sample does not identify real balances."}}
env_path=p/"round131-39-gate-bybit-250ms-envelope.json"
env_path.write_text(json.dumps(envelopes,indent=2)+"\n")
print(env_path,hashfile(env_path.name),envelopes["snapshot_feed"],envelopes["gate_delta_diagnostic"],envelopes["funded_fixture_amount_bounds"])
