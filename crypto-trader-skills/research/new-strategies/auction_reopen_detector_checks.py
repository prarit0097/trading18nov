"""Offline fixtures for HTTP receipts, time attribution, custody and one-shot semantics."""
import json
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

import auction_reopen_detector as detector

N = detector.SECOND


def stamp(ns):
    return [ns, ns - detector.FIRST*N + 10_000*N]


def ntp_wire(ns):
    value=((ns+2_208_988_800*N)<<32)//N
    return value.to_bytes(8,"big")


def build_probe(minute):
    start=(minute-8)*N
    samples=[]
    for i,server in enumerate(("time.google.com","time.windows.com")):
        sent=start+(i+1)*1_000_000
        # Simulated peer runs 55ms ahead of the host, a 20ms round trip.
        fields=[ntp_wire(sent-N),ntp_wire(sent),ntp_wire(sent+65_000_000),ntp_wire(sent+65_000_000)]
        b=bytes([0x24,1,0,0])+bytes(12)+b"".join(fields)
        samples.append(dict(server=server,reply=b.hex(),origin=fields[1].hex(),
                            response_sha256=detector.sha(b),sent=sent/N,
                            received=(sent+20_000_000)/N,elapsed=.020))
    return dict(begin=stamp(start),finish=stamp(start+30_000_000),samples=samples)


def expected_error(fn,match):
    try:
        fn()
    except (ValueError,FileExistsError) as error:
        assert match in str(error),(match,error)
    else:
        raise AssertionError("unexpectedly accepted: "+match)


def inquiry(directory,grid,symbol,token,delay_ms=100,http=200):
    if token=="mode":
        body=b'{"auction_mode":true,"auction":{"auction_state":"collection"}}'
    elif token=="inactive":
        body=b'{"auction_mode":false}'
    else:
        body=token
    path=directory/f"grid-{grid}-{symbol}.body"
    path.write_bytes(body)
    return dict(sent=stamp(grid*N),received=stamp(grid*N+delay_ms*10**6),http=http,
                url=detector.URLS[symbol],body_sha256=detector.sha(body))


def test_grids(directory):
    g=detector.FIRST
    p=build_probe(g);anchor=stamp((g-20)*N)
    def case(a,b):
        return detector.classify(directory,g,dict(zip(detector.PRODUCTS,(a,b))),p,anchor)
    btc=lambda *v:inquiry(directory,g,"BTC-USD",*v)
    eth=lambda *v:inquiry(directory,g,"ETH-USD",*v)
    x=case(btc("mode",100),eth("mode",400))
    assert x["symbol"]=="BTC-USD" and x["T"]==g+1 and x["D"]==g+119 and x["X"]==g+721
    assert x["receipt_utc_ns"][0]<(g*N+155_000_000)<x["receipt_utc_ns"][1]
    expected_error(lambda:case(btc("mode",100),eth("mode",101)),"ambiguous first")
    expected_error(lambda:case(btc("mode",4945),eth("inactive")),"ambiguous five-second")
    assert case(btc("mode",5200),eth("inactive")) is None
    assert case(btc("inactive"),eth(b"downtime",110,503)) is None
    expected_error(lambda:case(btc(b"rate limit",110,429),eth("inactive")),"HTTP rejection")
    expected_error(lambda:case(btc(b"",110,None),eth("mode")),"local connection")
    expected_error(lambda:case(btc(b'{"unrelated":true}'),eth("inactive")),"book shape")
    expected_error(lambda:detector.classify(directory,g,{},p,anchor),"missing scheduled")
    expected_error(lambda:detector.clock_bounds(p,anchor,stamp((g-8)*N)),"future")
    discontinuity=stamp(g*N);discontinuity[0]+=15_000_000
    expected_error(lambda:detector.clock_bounds(p,anchor,discontinuity),"discontinuity")


def test_handoff(directory):
    g=detector.FIRST;pair=build_probe(g);anchor=stamp((g-20)*N)
    detector.seal(directory/"registration.json",dict(event_id=detector.EVENT,protocol_sha256=detector.PIN,start=anchor))
    calibration=detector.seal(directory/f"clock-{g}.json",pair)
    def save_grid(t,active):
        values={symbol:inquiry(directory,t,symbol,"mode" if active and i==0 else "inactive",100+i*250)
                for i,symbol in enumerate(detector.PRODUCTS)}
        poll=detector.seal(directory/f"grid-{t}.json",dict(grid=t,clock_sha256=calibration,receipts=values))
        return values,poll
    save_grid(g,False);receipts,poll=save_grid(g+30,True)
    h=detector.classify(directory,g+30,receipts,pair,anchor)
    h.update(clock_sha256=calibration,poll_sha256=poll)
    detector.seal(directory/"handoff.json",h)
    wording="Synthetic staged reopening; no prices."
    announcement={"id":detector.EVENT,"status":"in_progress","scheduled_for":"2026-12-05T15:00:00Z",
                  "scheduled_until":"2026-12-05T19:00:00Z","incident_updates":[{"id":"4bxv10f0vqdq","body":wording}]}
    for name,sec in (("notice-start",g-15),("notice-latch",g+31)):
        body=json.dumps({"scheduled_maintenances":[announcement]}).encode()
        digest=detector.seal(directory/(name+".body"),body)
        detector.seal(directory/(name+".json"),dict(url=detector.NOTICE,http=200,body_sha256=digest,
                                                    sent=stamp(sec*N),received=stamp(sec*N+10**7)))
    with patch.object(detector,"NOTICE_POST",detector.sha(wording.encode())):
        assert detector.verify_handoff(directory)==h
        expected_error(lambda:detector.seal(directory/"handoff.json",{"T":0}),"")
        (directory/"STOP").touch()
        expected_error(lambda:detector.verify_handoff(directory),"owner stop")
        (directory/"STOP").unlink()
        (directory/f"grid-{g}-BTC-USD.body").write_bytes(b"tampered")
        expected_error(lambda:detector.verify_handoff(directory),"body hash")


def test_notice():
    # Verify source handling with a real saved announcement where it is already available.
    saved=Path("F:/Trade-research-scratch/auction-reopen/scheduled-maintenances_upcoming.json")
    if saved.exists():
        b=saved.read_bytes();detector.check_notice(b)
        obj=json.loads(b);event=obj["scheduled_maintenances"][0]
        event["incident_updates"].append(dict(id="new",body="Maintenance has been postponed."))
        expected_error(lambda:detector.check_notice(json.dumps(obj).encode()),"altered timing")
        event["scheduled_until"]="2026-12-05T22:00:00+00:00"
        expected_error(lambda:detector.check_notice(json.dumps(obj).encode()),"window changed")


def test_parallel_http(directory):
    barrier=threading.Barrier(2)
    def reply(url,sent):
        barrier.wait(timeout=2)
        active=url==detector.URLS["BTC-USD"]
        body=(b'{"auction_mode":true,"auction":{"auction_state":"collection"}}' if active else b"unavailable")
        return dict(sent=sent,received=[sent[0]+50_000_000,sent[1]+50_000_000],http=200 if active else 503),body
    with patch.object(detector,"stamp",return_value=stamp(detector.FIRST*N)),patch.object(detector,"fetch",side_effect=reply):
        records=detector.gather(directory,detector.FIRST)
    picked=detector.classify(directory,detector.FIRST,records,build_probe(detector.FIRST),stamp((detector.FIRST-20)*N))
    assert picked["symbol"]=="BTC-USD"
    assert records["ETH-USD"]["http"]==503 and (directory/f"grid-{detector.FIRST}-ETH-USD.body").read_bytes()==b"unavailable"
    # A completed 3xx or 401 must never be parsed as an authenticated or redirected book.
    records["BTC-USD"]["http"]=302
    expected_error(lambda:detector.classify(directory,detector.FIRST,records,build_probe(detector.FIRST),stamp((detector.FIRST-20)*N)),
                   "HTTP rejection")


def main():
    alternate=Path("F:/Trade-research-scratch")
    with tempfile.TemporaryDirectory(dir=alternate if alternate.is_dir() else None) as scratch:
        root=Path(scratch);test_grids(root)
        another=root/"custody";another.mkdir();test_handoff(another)
        parallel=root/"parallel";parallel.mkdir();test_parallel_http(parallel)
        with patch.object(detector.time,"time",return_value=detector.FIRST+2):
            expected_error(lambda:detector.run(root/"late"),"outside one-shot")
        assert not (root/"late").exists()
    test_notice()
    print("Offline detector fixtures passed: causal clocks, HTTP/down/late/ambiguous, "
          "size-independent latch, complete two-grid replay, immutable records and STOP. No network.")


if __name__=="__main__":
    main()
