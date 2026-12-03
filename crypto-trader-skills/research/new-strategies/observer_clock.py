"""Measure the observer clock via ordinary NTP client requests; never set time."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
import socket
import struct
import sys
import time

SERVERS=("time.cloudflare.com","time.google.com","time.windows.com")
EPOCH=2208988800
UNIT=2**32
HERE=Path(__file__).resolve().parent
OUTPUT=HERE/"observer_clock_results.json"


def stamp(raw):
    secs,frac=struct.unpack("!II",raw)
    return secs-EPOCH+frac/UNIT


def classify(row):
    if "reply" not in row:
        return dict(state=row["error"])
    raw=bytes.fromhex(row["reply"])
    if len(raw)<48:
        return dict(state="short_packet")
    if raw[0]&7!=4 or (raw[0]>>3)&7 not in (3,4) or raw[0]>>6==3 or not 1<=raw[1]<=15:
        return dict(state="server_unsynchronized_or_rejected")
    if raw[24:32].hex()!=row["origin"] or not any(raw[32:40]) or not any(raw[40:48]):
        return dict(state="timestamp_mismatch")
    t1,t4=stamp(raw[24:32]),row["received"]
    t2,t3=stamp(raw[32:40]),stamp(raw[40:48])
    delay=(t4-t1)-(t3-t2)
    if t3<t2 or delay<0 or abs(t4-t1-row["elapsed"])>.01:
        return dict(state="time_inconsistent")
    root_delay,disp=struct.unpack("!iI",raw[4:12])
    extra=max(0,root_delay/131072)+disp/65536
    low,high=(t3-t4-extra)*1000,(t2-t1+extra)*1000
    return dict(state="measured",stratum=raw[1],delay_ms=1000*delay,offset_ms=500*((t2-t1)+(t3-t4)),
                lower_ms=low,upper_ms=high)


def sample(server):
    row=dict(server=server)
    try:
        address=socket.getaddrinfo(server,123,socket.AF_INET,socket.SOCK_DGRAM)[0][-1]
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.settimeout(3)
            sock.connect(address)
            request=bytearray(48)
            request[0]=0x23
            before=time.monotonic()
            ticks=time.time_ns()
            secs,ns=divmod(ticks,10**9)
            request[40:48]=struct.pack("!II",secs+EPOCH,ns*UNIT//10**9)
            row.update(origin=request[40:48].hex(),sent=ticks/10**9)
            sock.send(request)
            payload=sock.recv(512)
            row.update(received=time.time(),elapsed=time.monotonic()-before,reply=payload[:48].hex(),
                       response_sha256=sha256(payload).hexdigest())
    except (OSError,TimeoutError) as error:
        row["error"]=type(error).__name__
    return row


def summary(rounds):
    assert len(rounds)==3 and all([r["server"] for r in rd]==list(SERVERS) for rd in rounds)
    by_server={}
    for i,server in enumerate(SERVERS):
        observations=[classify(rd[i]) for rd in rounds]
        valid=[r for r in observations if r["state"]=="measured"]
        by_server[server]=dict(samples=observations,interval_ms=
            [max(v["lower_ms"] for v in valid),min(v["upper_ms"] for v in valid)] if valid else None)
    available=[r["interval_ms"] for r in by_server.values() if r["interval_ms"]]
    overlap=[max(v[0] for v in available),min(v[1] for v in available)] if available else None
    return dict(by_server=by_server,overlap_ms=overlap,consistent=overlap[0]<=overlap[1] if overlap else None)


if __name__=="__main__":
    if "--capture" in sys.argv and not OUTPUT.exists():
        rounds=[]
        with ThreadPoolExecutor(3) as pool:
            for i in range(3):
                if i:time.sleep(16)
                rounds.append(list(pool.map(sample,SERVERS)))
        data=dict(rounds=rounds,results=summary(rounds))
        with OUTPUT.open("x",encoding="utf8",newline="\n") as out:
            json.dump(data,out,sort_keys=True,indent=2,allow_nan=False)
            out.write("\n")
    saved=json.loads(OUTPUT.read_bytes())
    assert summary(saved["rounds"])==saved["results"]
    print(json.dumps(saved["results"],sort_keys=True))
