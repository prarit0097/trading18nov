"""Offline regression cases, using temporary data and existing dated #802 evidence."""
import gzip
from io import BytesIO
import json
import shutil
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

import openlot_802_future_checks as c
import openlot_802_future as writer
import openlot_802_capture as capture
from openlot_802_future import product_receipt


def dated_product(root):
    slot = c.SLOTS[0]
    now = slot + 670
    url = c.BASE["demo"] + "products/BTCUSD"
    raw = b'{"success":true,"result":{"symbol":"BTCUSD","tick_size":"0.1"}}'
    calls = []

    def open_fixture(request, timeout):
        calls.append((request.full_url, timeout))
        return BytesIO(raw)

    try:
        product_receipt(slot, url, root, open_fixture, lambda: slot + 659)
    except ValueError as error:
        assert "before the after-close audit" in str(error)
    else:
        raise AssertionError("accepted an early metadata request")
    assert not calls
    cached = root / (c.digest(url.encode()) + ".gz")
    cached.write_bytes(gzip.compress(b'{"success":true,"result":{"tick_size":"1"}}'))
    value, item = product_receipt(slot, url, root, open_fixture, lambda: now)
    assert calls == [(url, 12)] and value["tick_size"] == "0.1"
    assert c.original_response(slot, now, root, url, item) == value
    assert product_receipt(slot, url, root, open_fixture, lambda: now + 30) == (value, item)
    assert len(calls) == 1 and item["received"] == now
    try:
        c.original_response(slot, now + 1, root, url, dict(item, received=now + 1))
    except ValueError as error:
        assert "dated product receipt differs" in str(error)
    else:
        raise AssertionError("accepted a falsified receipt timestamp")


def test(root):
    dated_product(root)
    cache=root/"urls";cache.mkdir();t=c.SLOTS[0]
    shutil.copyfile(c.ROOT/"openlot_802_protocol.md",root/"openlot_802_protocol.md")
    assert c.verify(t,t,root,cache)["status"]=="scheduled"
    assert c.verify(t,t+660,root,cache)["status"]=="not_captured"
    start=t//86400*86400-172800;end=t-300;receipts=[]
    rows=[dict(time=u,open=1,high=1,low=1,close=1,volume=3) for u in range(start,end,300)]
    def save(symbol,bars):
        url=c.candle_url("production",symbol,"5m",start,end-1)
        raw=json.dumps({"success":True,"result":bars}).encode()
        (cache/(c.digest(url.encode())+".gz")).write_bytes(gzip.compress(raw,mtime=0))
        return dict(url=url,received=t+670,count=len(bars),hash=c.digest(raw))
    for s in c.SYMBOLS:receipts.append(save(s,rows))
    report=dict(slot=t,protocol=c.PIN,status="no_signal",receipts=receipts,actual_orders=0,account_pnl=None)
    out=root/f"openlot_802_future_{t}.json";out.write_text(json.dumps(report))
    assert c.verify(t,t+700,root,cache)["status"]=="verified_no_cross_or_roster"
    receipts[0]=save(c.SYMBOLS[0],rows[:-1]);out.write_text(json.dumps(report))
    q=c.verify(t,t+700,root,cache)
    assert q["status"]=="incomplete_signal_inputs" and q["signal_input_missing"][c.SYMBOLS[0]]["count"]==1
    receipts[0]["hash"]="0"*64;out.write_text(json.dumps(report))
    try:c.verify(t,t+700,root,cache)
    except ValueError as error:assert "SHA differs" in str(error)
    else:raise AssertionError("accepted a bad response hash")
    o=c.D("100");price={t+i:(o,o,o,o,c.D(3)) for i in range(0,601,60)}
    mark=price.copy();mark[t]=(o,c.D(103),c.D(98),o,c.D(0))
    prod={"tick_size":"0.1","contract_value":"0.01"}
    a=c.leg(t,price,mark,prod,1)
    assert a["reason"]=="stop" and a["ambiguous_stop_first"] and a["exit_evidence_clock"]==t+60
    assert a["net"]==-(c.D(6)*(c.FEE+c.DRAG))
    del price[t+60]
    assert c.leg(t,price,mark,prod,1)==dict(status="missing_next_active_minute",clock=t+60,trigger="stop")


def test_retryable_publication(root):
    root.mkdir()
    t = c.SLOTS[0]
    archive = root / "urls"
    registration = root / "openlot_802_protocol.md"
    shutil.copyfile(c.ROOT / "openlot_802_protocol.md", registration)
    start, end = t//86400*86400-172800, t-300
    rows = [dict(time=u,open=1,high=1,low=1,close=1,volume=3) for u in range(start,end,300)]
    body = json.dumps({"success":True,"result":rows}).encode()

    def offline_get(url):
        (archive / (c.digest(url.encode()) + ".gz")).write_bytes(gzip.compress(body,mtime=0))
        return rows, c.digest(body)

    result = root / f"openlot_802_future_{t}.json"
    with patch.multiple(writer, ROOT=root, CACHE=archive, REG=registration, get=offline_get), patch.object(writer.time, "time", return_value=t+660):
        with patch.object(capture.os, "fsync", side_effect=OSError("simulated full filesystem")):
            try:
                writer.study(t, t+660)
            except OSError:
                pass
            else:
                raise AssertionError("publication did not surface flush failure")
        assert not result.exists()
        assert {p.name for p in root.iterdir()} == {"urls","openlot_802_protocol.md"}
        published = writer.study(t, t+660)
        before = result.read_bytes()
        assert published["status"] == "no_signal"
        writer.publish_once(result, published | {"status":"different"})
        with patch.object(writer, "get", side_effect=AssertionError("unexpected duplicate request")):
            assert writer.study(t, t+670) == published
        assert result.read_bytes() == before
    assert c.verify(t, t+660, root, archive)["status"] == "verified_no_cross_or_roster"


def test_incomplete_capture(root, empty):
    root.mkdir()
    t=c.SLOTS[0]; start=t//86400*86400-172800; end=t-300
    source=root/"urls"; registration=root/"openlot_802_protocol.md"
    shutil.copyfile(c.ROOT/"openlot_802_protocol.md",registration)
    grid=list(range(start,end,300))
    expected={}
    def offline_get(url):
        symbol=next(s for s in c.SYMBOLS if "symbol="+s+"&" in url)
        times=[] if empty else grid[1:] if symbol==c.SYMBOLS[0] else grid
        absent=sorted(set(grid)-set(times))
        if absent:expected[symbol]=dict(count=len(absent),first=absent[0],last=absent[-1])
        rows=[dict(time=u,open=1,high=1,low=1,close=1,volume=3) for u in times]
        raw=json.dumps(dict(success=True,result=rows)).encode()
        (source/(c.digest(url.encode())+".gz")).write_bytes(gzip.compress(raw,mtime=0))
        return rows,c.digest(raw)
    with patch.multiple(writer,ROOT=root,CACHE=source,REG=registration,get=offline_get), patch.object(writer.time,"time",return_value=t+660):
        result=writer.study(t,t+660)
        assert result["status"]=="incomplete_signal_inputs",result["status"]
        assert result["signal_input_missing"]==expected and len(result["receipts"])==5
        assert "proposal" not in result and "standalone" not in result
        assert c.verify(t,t+661,root,source)["signal_input_missing"]==expected
        assert c.verify(t,t+661,root,source)["status"]=="incomplete_signal_inputs"
        with patch.object(writer,"get",side_effect=AssertionError("changed first evidence")):
            assert writer.study(t,t+670)==result


def test_interrupted_candle_cache(root):
    root.mkdir()
    url = c.candle_url("production", c.SYMBOLS[0], "5m", 1, 2)
    cached = root / (c.digest(url.encode())+".gz")
    raw = b'{"success":true,"result":[1]}'
    request = lambda *args, **kwargs: BytesIO(raw)
    with patch.multiple(capture, CACHE=root, urlopen=request), patch.object(capture.time, "sleep"):
        with patch.object(capture.os, "fsync", side_effect=OSError("interrupted cache write")):
            assert capture.get(url) == (None, "OSError")
        assert not cached.exists() and not list(root.iterdir())
        assert capture.get(url) == ([1], c.digest(raw))
        assert gzip.decompress(cached.read_bytes()) == raw
        # An existing incomplete receipt remains evidence of failure, not new market data.
        truncated = cached.read_bytes()[:8]
        cached.write_bytes(truncated)
        with patch.object(capture, "urlopen", side_effect=AssertionError("unexpected replacement")):
            assert capture.get(url) == (None, "EOFError")
        assert cached.read_bytes() == truncated

        cached.unlink()
        winner = b'{"success":true,"result":[2]}'
        def publish_peer(temporary, target):
            assert gzip.decompress(temporary.read_bytes()) == raw
            assert target == cached
            target.write_bytes(gzip.compress(winner,mtime=0))
            raise FileExistsError
        with patch.object(capture.os, "link", side_effect=publish_peer):
            assert capture.get(url) == ([2], c.digest(winner))
        assert gzip.decompress(cached.read_bytes()) == winner and list(root.iterdir()) == [cached]


def test_execution_coverage():
    slot = c.SLOTS[0]
    clocks = range(slot-60,slot+601,60)
    price = {u:(c.D(100),)*4+(c.D(3),) for u in clocks}
    mark = {u:(c.D(100),)*4+(None,) for u in range(slot,slot+600,60)}
    zero = price[slot][:4]+(c.D(0),)
    two = price[slot][:4]+(c.D(2),)
    a = {**price,slot-60:zero,slot:two,slot+60:zero}
    del a[slot+600]
    b = price.copy()
    del b[slot-60]
    marks = mark.copy()
    del marks[slot+120]
    first, second = c.SYMBOLS[:2]
    report = c.execution_coverage(slot, {
        first:a, second:b, "MARK:"+first:marks, "MARK:"+second:mark
    }, (first,second))
    assert report[first] == {
        "planning_volume":"0",
        "missing_trade_minutes":[slot+600],
        "trade_minutes_below_three":[[slot,"2"],[slot+60,"0"]],
        "missing_protective_mark_minutes":[slot+120],
    }
    assert report[second] == {
        "planning_volume":None,
        "missing_trade_minutes":[slot-60],
        "trade_minutes_below_three":[],
        "missing_protective_mark_minutes":[],
    }


def test_trade_admission_labels():
    slot = c.SLOTS[0]
    symbol = c.SYMBOLS[0]
    valid = (c.D(100),)*4+(c.D(3),)
    zero = valid[:4]+(c.D(0),)
    thin = valid[:4]+(c.D(2),)
    absent_prior = {symbol:{slot:valid}}
    zero_prior = {symbol:{slot-60:zero,slot:valid}}
    active_prior = {symbol:{slot-60:valid,slot:thin}}
    ready = {symbol:{slot-60:valid,slot:valid}}
    for source in (absent_prior,zero_prior):
        c.check_trade_admission(slot,source,(symbol,),"inactive_planning_minute")
    c.check_trade_admission(slot,active_prior,(symbol,),"missing_entry_volume")
    c.check_trade_admission(slot,active_prior,(symbol,),"planning_reserve_veto")
    c.check_trade_admission(slot,ready,(symbol,),"opening_reserve_veto")
    for source, status in ((absent_prior,"planning_veto"),(ready,"inactive_planning_minute"),
                           (ready,"missing_entry_volume"),(active_prior,"opening_reserve_veto")):
        try:
            c.check_trade_admission(slot,source,(symbol,),status)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted a label contradicted by observed trade bars")


def test_full_synthetic_signal(root):
    root.mkdir()
    slot = c.SLOTS[0]
    asof = slot+660
    archive = root/"urls"
    registration = root/"openlot_802_protocol.md"
    shutil.copyfile(c.ROOT/"openlot_802_protocol.md", registration)
    terms = json.loads(gzip.decompress((c.ROOT/"openlot_802_market.json.gz").read_bytes()))["products"]
    start = slot//86400*86400-172800
    cut = slot-300

    def payload(url):
        parsed = urlsplit(url)
        venue = "demo" if url.startswith(c.BASE["demo"]) else "production"
        symbol = parsed.path.rsplit("/",1)[-1]
        if "/products/" in parsed.path:
            return terms[venue][symbol]
        params = parse_qs(parsed.query)
        symbol = params["symbol"][0].removeprefix("MARK:")
        if params["resolution"] == ["5m"]:
            prices = {u:100+i for i,u in enumerate(range(start,cut,300))}
            prices[cut-300] = 10
        else:
            mid = float(c.D(terms[venue][symbol]["tick_size"])*10000)
            prices = dict.fromkeys(range(slot-60,slot+601,60),mid)
        return [dict(time=u,open=p,high=p,low=p,close=p,volume=3) for u,p in prices.items()]

    def response(url):
        return json.dumps(dict(success=True,result=payload(url))).encode()

    def candles_offline(url):
        raw = response(url)
        (archive/(c.digest(url.encode())+".gz")).write_bytes(gzip.compress(raw,mtime=0))
        return json.loads(raw)["result"],c.digest(raw)

    original_product_receipt = writer.product_receipt
    def products_offline(t,url):
        opener = lambda request, timeout: BytesIO(response(request.full_url))
        return original_product_receipt(t,url,archive,opener,lambda:asof)

    with patch.multiple(writer, ROOT=root, CACHE=archive, REG=registration,
                        get=candles_offline, product_receipt=products_offline), patch.object(writer.time,"time",return_value=asof):
        published = writer.study(slot,asof)
    assert published["status"] == "signal" and len(published["proposal"]["sides"]) == 4
    report = c.verify(slot,asof,root,archive)
    assert report["status"] == "verified_signal"
    assert report["verified_raw_receipts"] == 29 and report["dated_product_responses"] == 8
    assert report["verified_priced_legs"] == 24 and report["actual_fill"] is None


def archive():
    data=json.loads(gzip.decompress((c.ROOT/"openlot_802_market.json.gz").read_bytes()))
    ref=json.loads(gzip.decompress((c.ROOT/"openlot_802_results.json.gz").read_bytes()))
    sources={s:{u:(c.D(0),c.D(0),c.D(0),c.D(str(p)),c.D(str(v))) for u,p,v in values}
             for s,values in data["signal_5m"].items()}
    checked=admissions=legs=0
    for block in ref["blocks"].values():
        offers={q["t"]:q["sides"] for q in block["offers"]}
        for offer in block["offers"]:
            assert c.selection(sources,block["start"]-172800,offer["t"]-300)==offer["sides"]
            checked+=1
        for venue,arms in block["venues"].items():
            market={s:{u:tuple(c.D(str(v)) if v is not None else None for v in data) for u,*data in rows}
                    for s,rows in data["execution_1m"][venue].items()}
            for arm,results in arms.items():
                for e in results["events"]:
                    t=e["t"]
                    c.check_trade_admission(t,market,offers[t],e["standalone"]["status"])
                    admissions+=1
                    for kind in ("account","standalone"):
                        settled=e[kind]
                        if settled["status"]!="modeled":continue
                        total=c.D(0)
                        for s,row in settled["legs"].items():
                            side=1 if arm=="all_long" else offers[t][s]*(1 if arm=="candidate" else -1)
                            built=c.leg(t,market[s],market["MARK:"+s],data["products"][venue][s],side)
                            assert all(c.same(row[k],v) for k,v in built.items())
                            total+=built["net"];legs+=1
                        assert c.same(settled["net"],total)
    assert (checked,admissions,legs)==(146,876,956)
    return dict(rosters=checked,admissions=admissions,costed_leg_occurrences=legs)


if __name__=="__main__":
    alt=Path("F:/Trade-research-scratch")
    with tempfile.TemporaryDirectory(dir=alt if alt.is_dir() else None) as d:
        test(Path(d))
        test_retryable_publication(Path(d) / "atomic")
        test_incomplete_capture(Path(d)/"empty",True)
        test_incomplete_capture(Path(d)/"partial",False)
        test_interrupted_candle_cache(Path(d)/"interrupted")
        test_full_synthetic_signal(Path(d)/"signal")
    test_execution_coverage()
    test_trade_admission_labels()
    print("No network. Full synthetic signal and 29 receipts verified. Scheduled, absent, dated product receipt, retryable atomic publication and candle cache, fully observed flat, empty/partial immutable signal receipts, execution coverage and admission evidence, hash, ambiguous bracket, costs,",
          "and missing exit fixtures pass. Original historical checks matched:",archive())
