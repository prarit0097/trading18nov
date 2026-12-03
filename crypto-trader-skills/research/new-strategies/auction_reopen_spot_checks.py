"""Offline regression cases for the one registered spot witness. All data below are synthetic."""
from decimal import Decimal as D
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json,unittest
import auction_reopen_spot as S


def sample_probe(second,reference):
    wall,mono=reference
    def mono_at(n):return n-wall+mono
    def stamp_n(v):return int((v+2208988800)*(1<<32)).to_bytes(8,"big")
    samples=[]
    for server in ("time.google.com","time.windows.com"):
        sent=second+.125;received=sent+.004
        buf=bytearray(48);buf[0]=36;buf[1]=2
        for i,t in [(16,sent-1),(24,sent),(32,sent+.0015),(40,sent+.002)]:
            buf[i:i+8]=stamp_n(t)
        samples.append(dict(server=server,sent=sent,received=received,elapsed=received-sent,origin=buf[24:32].hex(),
                            response_sha256=sha256(buf).hexdigest(),reply=buf.hex()))
    begin,finish=second*S.NS,second*S.NS+300000000
    return dict(begin=[begin,mono_at(begin)],finish=[finish,mono_at(finish)],samples=samples)


def fixture():
    t=S.START+2;d=t+118;e=t+120;x=e+600;ref=[S.START*S.NS,11*S.NS]
    handoff=S.canonical(dict(version=1,event_id=S.EVENT,protocol_sha256=S.PIN,grid_utc_s=S.START,symbol="BTC-USD",
        receipt_utc_ns=[S.START*S.NS+1350000000,S.START*S.NS+1400000000],observed_monotonic_ns=11*S.NS+1400000000,
        clock_sha256="a"*64,poll_sha256="b"*64,T=t,D=d,E=e,X=x))
    req={"coinbase":dict(type="subscribe",product_ids=["BTC-USD","ETH-USD"],channels=["auctionfeed"]),
         "kraken":dict(method="subscribe",params=dict(channel="ticker",symbol=["BTC/USD","ETH/USD"],event_trigger="bbo"))}
    rr=[]
    def put(ms,ex,k,msg):rr.append(dict(ms=ms,e=ex,kind=k,msg=msg))
    put(t*1000,"all","start",dict(event_id=S.EVENT,reference=ref,requests=req))
    for v in S.VENUES:
        put(t*1000+1,v,"open",{});put(t*1000+2,v,"sent",req[v])
    put(t*1000+3,"coinbase","message",dict(type="subscriptions",channels=[dict(name="auctionfeed",product_ids=["BTC-USD","ETH-USD"])]))
    for s in S.SIZES:
        put(t*1000+4,"kraken","message",dict(method="subscribe",success=True,result=dict(channel="ticker",symbol=s+"/USD")))
    for cut,bid,ask in ((d,"99","100"),(e,"100","101"),(x,"104","105")):
        for s in S.SIZES:
            put(cut*1000-110,"kraken","message",dict(channel="ticker",type="update",data=[
                dict(symbol=s+"/USD",bid=bid,ask=ask,bid_qty=".1",ask_qty=".1")]))
            if cut==d:put(cut*1000-100,"coinbase","message",dict(type="auction",product_id=s+"-USD",
                auction_state="collection",open_price="101",open_size=".10",can_open="yes"))
        put(cut*1000+25,"all","watermark",{})
    put(e*1000+85,"coinbase","message",dict(type="auction",product_id="BTC-USD",auction_state="complete",open_price="102",can_open="yes"))
    def evidence():
        rs=sorted(rr,key=lambda r:r["ms"])
        wire=b"".join(S.canonical(r|{"seq":i,"mono_us":(r["ms"]*10**6-ref[0]+ref[1])//1000})+b"\n" for i,r in enumerate(rs))
        return dict(reference=ref,wire=wire,probes=[sample_probe(d-4,ref),sample_probe(x-5,ref)])
    saved=(d*S.NS+300000000)
    def receipt(raw):return dict(handoff_sha256=S.digest(handoff),witness_sha256=S.digest(raw),
                                 write_complete=[saved,saved-ref[0]+ref[1]])
    return handoff,rr,evidence,receipt,d,e,x


class AuctionSpot(unittest.TestCase):
    def test_durable_single_use_witness(self):
        h,rr,ev,receipt,d,e,x=fixture();data=ev();ctx=S.identity(h)
        with TemporaryDirectory(dir="F:/Trade-research-scratch" if Path("F:/Trade-research-scratch").exists() else None) as tmp:
            base=Path(tmp);folder=base/"capture";folder.mkdir();(base/"detector").mkdir()
            (base/"detector"/"handoff.json").write_bytes(h)
            (folder/"registration.json").write_bytes(S.canonical(ctx|{"reference":data["reference"]}))
            for i,probe in enumerate(data["probes"]):(folder/f"probe-{i}.json").write_bytes(S.canonical(probe))
            (folder/"wire.jsonl").write_bytes(data["wire"])
            stamp=receipt(b"")["write_complete"]
            with patch.object(S,"stamp",return_value=stamp):
                out=S.write_witness(base)
                with self.assertRaises(FileExistsError):S.write_witness(base)
            saved=(folder/"spot-witness.json").read_bytes();ack=json.loads((folder/"spot-witness-receipt.json").read_bytes())
            self.assertEqual(S.verify_seal(h,data,saved,ack),out)
            (base/"STOP").touch()
            with self.assertRaisesRegex(ValueError,"stop"):S.write_witness(base)
    def test_long_returns_short_reverse_and_final(self):
        h,_,ev,receipt,*_=fixture();w=S.decision(h,ev());self.assertEqual((w["status"],w["direction"]),("qualified",1))
        raw=S.canonical(w);score=S.score(h,ev(),raw,receipt(raw))
        self.assertEqual(score["outcome_status"],"scored")
        self.assertEqual(score["arms"]["candidate"],score["arms"]["all_long"])
        self.assertEqual(D(score["arms"]["candidate"]["bounds"]["gross_usd"][0]),D(".099"))
        self.assertEqual(D(score["arms"]["reversed"]["bounds"]["gross_usd"][0]),D("-.165"))
        self.assertEqual(D(score["arms"]["candidate"]["bounds"]["net_17_8bp"][1]),D(".099")-D(".033")*101*D(".00178"))
        self.assertEqual(score["published_auction"]["BTC"]["final_minus_indicative"],["1","1"])
    def test_short_and_side_specific_depth(self):
        h,rr,ev,receipt,d,e,x=fixture()
        for r in rr:
            if r["msg"].get("auction_state")=="collection":r["msg"]["open_price"]="98"
            if r["ms"]==x*1000-110 and r["msg"].get("channel")=="ticker":
                for line in r["msg"]["data"]:line["bid_qty"]=".001"
        w=S.decision(h,ev());self.assertEqual(w["direction"],-1);raw=S.canonical(w)
        score=S.score(h,ev(),raw,receipt(raw))
        self.assertEqual(score["outcome_status"],"partial")
        scored=score["arms"]
        self.assertEqual(scored["candidate"]["status"],"modeled_quote_bounds")
        self.assertEqual(scored["reversed"]["status"],"unpriceable")
        self.assertEqual(scored["all_long"],scored["reversed"])
    def test_no_priced_arms_despite_qualified_direction(self):
        h,rr,ev,receipt,d,e,x=fixture()
        for r in rr:
            if r["ms"] in (e*1000-110,x*1000-110) and r["msg"].get("channel")=="ticker":
                for line in r["msg"]["data"]:
                    line.update(bid_qty=".001",ask_qty=".001")
        witness=S.decision(h,ev());self.assertEqual(witness["status"],"qualified")
        raw=S.canonical(witness);result=S.score(h,ev(),raw,receipt(raw))
        self.assertEqual(result["outcome_status"],"unknown")
        self.assertEqual({arm["status"] for arm in result["arms"].values()},{"unpriceable"})
        self.assertTrue(all("bounds" not in arm for arm in result["arms"].values()))
    def test_exact_hurdle_and_small_auction(self):
        for field,value in (("open_price","100.267"),("open_size",".0299")):
            h,rr,ev,_,*_=fixture()
            for r in rr:
                if r["msg"].get("product_id")=="ETH-USD" and r["msg"].get("auction_state")=="collection":r["msg"][field]=value
            self.assertEqual(S.decision(h,ev())["status"],"veto")
    def test_ambiguous_cut_and_stale_and_ack(self):
        h,rr,ev,_,d,_,_=fixture()
        r=deepcopy(next(r for r in rr if r["msg"].get("product_id")=="ETH-USD"))
        r["ms"]=d*1000;r["msg"]["open_price"]="100";rr.append(r)
        w=S.decision(h,ev());self.assertEqual(w["status"],"veto");self.assertIn("not robust",w["reason"])
        for r in rr:
            if r["msg"].get("product_id")=="ETH-USD" and r["msg"].get("auction_state")=="collection":r["ms"]=d*1000-4000
        self.assertEqual(S.decision(h,ev())["status"],"unknown")
        h,rr,ev,_,d,_,_=fixture();rr[:]=[r for r in rr if r["msg"].get("type")!="subscriptions"]
        self.assertEqual(S.decision(h,ev())["status"],"unknown")
    def test_bounds_not_one_selected_future_quote(self):
        h,rr,ev,receipt,d,e,x=fixture()
        quote=deepcopy(next(r for r in rr if r["ms"]==e*1000-110 and r["msg"]["data"][0]["symbol"]=="BTC/USD"))
        quote["ms"]=e*1000;quote["msg"]["data"][0]["ask"]="102";rr.append(quote)
        w=S.decision(h,ev());raw=S.canonical(w);bounds=S.score(h,ev(),raw,receipt(raw))["arms"]["candidate"]["bounds"]
        self.assertEqual(list(map(D,bounds["gross_usd"])),[D(".096"),D(".099")])
    def test_late_tampered_and_missing_proof(self):
        h,rr,ev,receipt,d,e,x=fixture();w=S.decision(h,ev());raw=S.canonical(w)
        proof=receipt(raw);proof["write_complete"]=[n+3*S.NS for n in proof["write_complete"]]
        with self.assertRaises(ValueError):S.verify_seal(h,ev(),raw,proof)
        wrong=S.canonical(dict(json.loads(h),X=x+1))
        with self.assertRaises(ValueError):S.verify_seal(wrong,ev(),raw,receipt(raw))
        before=ev();before["probes"]=[];self.assertEqual(S.decision(h,before)["status"],"unknown")
        rr[:]=[r for r in rr if r["ms"]<=d*1000];self.assertEqual(S.decision(h,ev())["status"],"unknown")


if __name__=="__main__":unittest.main()
