"""Exercise scheduled registration, missed-clock handling and both levels of the local stop control."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import os
import subprocess
import time

import r6_london_native as c
from r6_london_native_audit import SYMS,phase


def main():
    x=c.public_registration()
    assert len(x["slots"])==18 and len(x["probe_utc"])==20
    assert x["duration_seconds"]==5820 and c.END>c.LAST+60+600 and c.CAP<130
    assert len([s for s in x["slots"] if s%3600 and s//3600==(s+600)//3600])==13
    assert c.checked()<c.BEFORE
    t=100_000;source=int(t*1000)
    def ctl(event,when,**rest):return dict(kind="control",event=event,received_ms=when,**rest)
    start=[ctl("connection_open",t-1000),ctl("subscribed",t-900,channels=[
        dict(name="ob_l1",symbols=list(SYMS)),dict(name="mark_price",symbols=["MARK:"+s for s in SYMS])])]
    updates=[]
    for s in SYMS:
        for k,b in (("book",dict(bid="100",ask="100.1",bid_contracts=3,ask_contracts=4)),("mark",dict(price="100.02"))):
            updates.append(dict(kind=k,symbol=s,received_ms=t-10,exchange_us=source-12_000,publish_us=source-12_000,
                                observation_seq=len(updates)+3,**b))
    last=ctl("heartbeat",t+2)
    good=start+updates+[last]
    assert phase(t,[-1,1],good)["usable"] and not phase(t,None,good)["usable"]
    same_ms=good[:-1]+[ctl("subscription_error",t),last]
    assert not phase(t,[-1,1],same_ms)["usable"]
    earlier=[dict(v,exchange_us=source-4_000_000,publish_us=source-4_000_000) if v.get("symbol")=="ETHUSD" else v for v in good]
    assert not phase(t,[-1,1],earlier)["usable"]
    with TemporaryDirectory() as folder:
        root=Path(folder)
        with patch.multiple(c,LOCAL=root,STATE=root/"checkpoint.json",STOP=root/"stop.request"):
            with patch.object(c,"stop_requested",return_value=True):
                c.record()
            a=json.loads(c.STATE.read_bytes())
            assert a["terminal"]=="quota_or_owner_stop_before_start" and a["recorder_pid"] is None
            assert a["missing_clocks"]==list(c.CLOCKS)
            try:c.control("stop",-999)
            except AssertionError:pass
            else:raise AssertionError("Wrong process accepted")
        script=root/"localtest.cjs";script.write_text(
            "process.on('SIGTERM',()=>process.exit(0));setTimeout(()=>process.exit(3),4000);",encoding="ascii")
        stop=root/"stop.request";stop.write_text("wrong",encoding="ascii")
        child=subprocess.Popen(["node","--require",str(c.ROOT/"r6_london_native_stop.cjs"),str(script),str(root)],
            env=dict(os.environ,R6_NATIVE_TOKEN="good",R6_NATIVE_LOCAL_ROOT=str(root)))
        try:
            time.sleep(.5);assert child.poll() is None
            stop.write_text("good",encoding="ascii");assert child.wait(timeout=3)==0
        finally:
            if child.poll() is None:child.terminate();child.wait()
    print("Verified original 18-clock calendar, 20 preprobe boundaries, 13 funding-compatible clocks, single-use waiting checkpoint and token-bound child shutdown.")


if __name__=="__main__":main()
