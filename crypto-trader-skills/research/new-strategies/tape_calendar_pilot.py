"""Bounded public timestamp-only inventory. Offline verification is the default."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from hashlib import sha256
from time import sleep
from urllib.error import HTTPError,URLError
from urllib.parse import urlencode
from urllib.request import Request,urlopen
import json
from tape_calendar_coverage import ROOT,SYMBOLS,epoch

SPEC="61cc9d426b6c455af22fab9616762253fc30f169f69f22f5da4b7339e621e4f6"
SELECTION="55444488fb10c8d61e0edcfa6f82d848f38cc94d52c835a635d29528517cff9e"
OUT=ROOT/"tape_calendar_pilot.json"
API="https://cdn-ind.testnet.deltaex.org/v2/history/candles?"
DAY=86400


def ha(p):return sha256(p.read_bytes().replace(b"\r\n",b"\n")).hexdigest()


def check(job):
    symbol,res,start,end=job
    url=API+urlencode(dict(symbol=symbol,resolution=res,start=start,end=end))
    q=dict(symbol=symbol,resolution=res,start=start,end=end,url=url)
    for attempt in range(2):
        q["attempts"]=attempt+1;q["received_utc"]=datetime.now(timezone.utc).isoformat()
        try:
            with urlopen(Request(url,headers={"User-Agent":"PublicCoverageOnly/1.0"}),timeout=10) as response:
                raw=response.read(1_000_000)
                assert response.read(1)==b""
                q["http"]=response.status
            q["sha256"]=sha256(raw).hexdigest();obj=json.loads(raw)
            if obj.get("success") is not True or not isinstance(obj.get("result"),list):
                return dict(q,status="source_error")
            stamps=sorted(r["time"] for r in obj["result"])
            assert all(type(t) is int and start<=t<=end for t in stamps) and len(stamps)==len(set(stamps))
            step=60 if res=="1m" else DAY
            assert all((t-start)%step==0 for t in stamps)
            return dict(q,status="ok",count=len(stamps),indices=[(t-start)//step for t in stamps])
        except HTTPError as e:
            q["http"]=e.code
            if e.code not in (429,500,502,503,504):break
        except (ValueError,AssertionError,KeyError,TypeError):
            q["error"]="invalid_response";break
        except (TimeoutError, OSError,URLError) as e:
            q["error"]=type(e).__name__
        if not attempt:sleep(1)
    return dict(q,status="source_error")


def do(pairs):
    with ThreadPoolExecutor(3) as pool:return list(pool.map(check,pairs))


def study():
    spec=ROOT/'tape_calendar_pilot_protocol.md';sel=ROOT/'tape_calendar_candidates.json'
    assert ha(spec)==SPEC and ha(sel)==SELECTION
    candidates=json.loads(sel.read_bytes())['selected'];windows={}
    for candidate in candidates:
        date=candidate['first'];start=epoch(date)
        minute_dates=[start+j*DAY for j in (0,5,9)]
        jobs=[("BTCUSD","1d",start,start+10*DAY-1)]+[("BTCUSD","1m",d,d+DAY-1) for d in minute_dates]
        rows=do(jobs)
        positive=[r['start'] for r in rows[1:] if r['status']=='ok' and r['count']]
        if not positive and rows[0]['status']=='ok' and rows[0]['count']:
            candidate_day=start+DAY*rows[0]['indices'][0]
            if candidate_day not in minute_dates:
                extra=check(("BTCUSD","1m",candidate_day,candidate_day+DAY-1));rows.append(extra)
                if extra['status']=='ok' and extra['count']:positive.append(candidate_day)
        if positive:
            target=min(positive)
            names=[s for s in SYMBOLS if s!="BTCUSD"]+["MARK:"+s for s in SYMBOLS]
            rows.extend(do([(s,"1m",target,target+DAY-1) for s in names]))
        state="observed_data" if positive else "source_error" if any(r['status']!='ok' for r in rows) else "no_sampled_one_minute_data"
        windows[date]=dict(first=date,last=candidate['last'],state=state,rows=rows)
    return dict(protocol=SPEC,selection=SELECTION,windows=windows)


def verify(a):
    assert a['protocol']==SPEC and a['selection']==SELECTION
    assert ha(ROOT/'tape_calendar_pilot_protocol.md')==SPEC and ha(ROOT/'tape_calendar_candidates.json')==SELECTION
    for cand in json.loads((ROOT/'tape_calendar_candidates.json').read_bytes())['selected']:
        w=a['windows'][cand['first']];d=epoch(cand['first']);rows=w['rows']
        assert rows[0]['start']==d and rows[0]['end']==d+10*DAY-1 and rows[0]['resolution']=='1d'
        assert [r['start'] for r in rows[1:4]]==[d,d+5*DAY,d+9*DAY]
        for r in rows:
            assert r['url']==API+urlencode(dict(symbol=r['symbol'],resolution=r['resolution'],start=r['start'],end=r['end']))
            if r['status']=='ok':
                assert r['http']==200 and len(r['sha256'])==64
                assert r['count']==len(r['indices'])==len(set(r['indices']))
        if all(r.get('count')==0 and r['status']=='ok' for r in rows):
            assert len(rows)==4 and w['state']=='no_sampled_one_minute_data'
            # Reconstruct the original empty wire body and compare every digest.
            empty=sha256(b'{"success":true,"result":[]}').hexdigest()
            assert all(r['sha256']==empty for r in rows)
        print(w['first'],w['last'],w['state'],[(r['resolution'],r['status'],r.get('count')) for r in rows])

if __name__=='__main__':
    p=ArgumentParser();p.add_argument('--capture',action='store_true');args=p.parse_args()
    if args.capture:
        assert not OUT.exists()
        a=study();verify(a);OUT.write_text(json.dumps(a,sort_keys=True,indent=2)+'\n',encoding='utf8')
    verify(json.loads(OUT.read_bytes()))
