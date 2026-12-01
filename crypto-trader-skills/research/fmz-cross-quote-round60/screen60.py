"""Find source-compatible cross-quote scenarios using a launch-time native FX fixing."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import file_digest, sha256
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import csv
import gzip
import json

ROOT=Path(__file__).parent
ROUND57=ROOT.parent.parent/"round57"/"fmz30"
ROUND58=ROOT.parent.parent/"round58"/"triangle39"
TAPES=(("okex","ETH-BTC"),("huobi","ETHUSDT"),("huobi","BTCUSDT"))
DATES=("2021-03-01","2021-06-01","2021-09-01")
FIX=100000000
STEP=500000
SECONDS=86400
URL="https://datasets.tardis.dev/v1/{venue}/{kind}/{day}/{symbol}.csv.gz"


def digest(file):
    with file.open("rb") as content:
        return file_digest(content,"sha256").hexdigest()


def originals():
    expectations={1256:"f437bd962ff64185788fc4fc6ccd84c91d44c3589c5a37f17dd600b4c785a44c",
                  1257:"b7544f4ec17e81ad8e4f269619f64df488a0d165283c7e890209fe7cdff56f58"}
    result={}
    for key,want in expectations.items():
        md=(ROOT/f"{key}.md").read_bytes()
        html=(ROOT/f"author{key}.html").read_bytes()
        doc=md.decode().split("\x60\x60\x60 javascript\n",1)[1].split("\n\x60\x60\x60",1)[0]
        script=html.decode().split(".streamController.enqueue(",1)[1]
        raw,_=json.JSONDecoder().raw_decode(script)
        choices=json.loads(raw)
        assert doc in choices and sha256(doc.encode()).hexdigest()==want
        values=json.loads(next(x for x in choices if isinstance(x,str) and x.startswith('[["keepBalanceCyc",')))
        params={}
        for name, _, _, value in values:
            if name.startswith("$$$__cmd__$$$"):
                continue
            if isinstance(value,str) and value.startswith("$$$__list__$$$"):
                value=0
            params[name.split("@")[0]]=value
        assert params["rateA"]==params["rateB"]==1 and params["keepBalanceCyc"]==300
        assert params["diffAsPercentage"] is True and params["minHedgeAmount"]==.005
        assert params["hedgeDiffPercentage"]==.04 if key==1257 else params["hedgeDiffPercentageA2B"]==4
        result[key]={"source":doc,"source_sha256":want,"default_params":params,
                     "author_html_sha256":sha256(html).hexdigest(),"pinned_markdown_sha256":sha256(md).hexdigest()}
    return result


def fetch(entry):
    day,venue,symbol,kind=entry
    file=ROOT/f"{day}-{venue}-{symbol}-{kind}.csv.gz"
    if day=="2021-09-01" and kind=="quotes":
        if (venue,symbol)==("huobi","BTCUSDT"):
            file=ROUND57/"huobi-quotes.csv.gz"
        else:
            file=ROUND58/file.name
    url=URL.format(venue=venue,kind=kind,day=day.replace("-","/"),symbol=symbol)
    if not file.exists():
        part=file.with_suffix(".part")
        try:
            with urlopen(Request(url,headers={"User-Agent":"offline-hedge-research/1.0"}),timeout=60) as response, part.open("wb") as output:
                for data in iter(lambda: response.read(1048576),b""):
                    output.write(data)
            with gzip.open(part,"rb") as r:
                assert r.readline().startswith(b"exchange,symbol")
            part.replace(file)
        except HTTPError as error:
            return entry,None,{"url":url,"status":error.code}
        except (URLError,OSError) as error:
            return entry,None,{"url":url,"status":str(error)}
    return entry,file,{"url":url,"file":file.name,"status":200,"bytes":file.stat().st_size,"sha256":digest(file)}


def price(x):
    whole,dot,tail=x.partition(b".")
    if (not tail or tail.isdigit()) and whole.isdigit() and len(tail)<=8:
        return int(whole)*FIX+(int(tail.ljust(8,b"0")) if dot else 0)
    exact=Decimal(x.decode())*FIX
    assert exact==exact.to_integral_value(),x
    return int(exact)


def market_quotes(item):
    spec,file,meta=item
    day,venue,symbol,kind=spec
    assert kind=="quotes"
    if not file:
        return spec,None,meta
    t0=int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp())*1000000
    end=t0+SECONDS*1000000
    timer,prior,current,frames=t0,0,None,[]
    count=Counter()
    with gzip.open(file,"rb") as data:
        assert data.readline().strip().split(b",")==[
            b"exchange",b"symbol",b"timestamp",b"local_timestamp",b"ask_amount",
            b"ask_price",b"bid_price",b"bid_amount"]
        natives=(venue.encode(),symbol.encode())
        for line in data:
            line=line.strip()
            if not line:
                count["blank_nonrecords"]+=1
                continue
            v,s,x,t,aq,a,b,bq=line.split(b",")
            assert (v,s)==natives
            instant=int(t)
            assert instant>=prior
            prior=instant
            while timer < min(instant,end):
                frames.append(current)
                timer+=STEP
            count["rows"]+=1
            if a and b and 0<price(b)<=price(a):
                current=[instant,price(b),price(a),bq.decode(),aq.decode(),int(x)]
            else:
                count["invalid_quote"]+=1
                current=None
        while timer < end:
            frames.append(current)
            timer+=STEP
    assert len(frames)==172800
    return spec,frames,{**meta,**count}


def inspect(day,series):
    origin=int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp())*1000000
    if any(v is None for v in series):
        return {"status":"missing market input"}
    count, maxima, examples=Counter(),{},{}
    start=None
    for i,(a,b,fx) in enumerate(zip(*series,strict=True)):
        if not (a and b and fx):
            continue
        cut=origin+i*STEP
        ages=[cut-v[0] for v in (a,b,fx)]
        assert min(ages)>=0
        if start is None:
            start=(cut,fx)
            seed=(fx[1]+fx[2])/(2*FIX)
        count["usable"]+=1
        midpoint=(fx[1]+fx[2])/(2*FIX)
        state={"static":seed,"spot":midpoint}
        for kind,rate in state.items():
            sell_a,buy_a=a[1]*rate,a[2]*rate
            sell_b,buy_b=b[1],b[2]
            trigger=(sell_a+buy_a+sell_b+buy_b)*.01
            for key,delta,q1,q2 in (("sell_A",sell_a-buy_b,a[3],b[4]),("sell_B",sell_b-buy_a,b[3],a[4])):
                ratio=delta/(25*trigger)
                label=f"{kind}_{key}"
                if label not in maxima or maxima[label]["gap_pct"]<ratio:
                    maxima[label]={"gap_pct":ratio,"gap_USDT":delta/FIX,"time_us":cut,"ages_us":ages}
                if delta>trigger and min(Decimal(q1),Decimal(q2))>=Decimal(".005"):
                    count[label]+=1
                    if max(ages)<=1000000:
                        count[label+"_all_age_1s"]+=1
                        examples.setdefault(label,{"time_us":cut,"ages_us":ages,"a":a,"b":b,"fx":fx,
                                                   "gap_USDT":delta/FIX,"gap_pct":ratio,"rate":rate})
    return {"status":"scanned","fx_anchor":{"capture":start[1],"cut_us":start[0],"mid_quote":seed},
            "counts":count,"max_gap":maxima,"fresh_witnesses":examples}


def main():
    sources={k:{a:v for a,v in meta.items() if a!="source"} for k,meta in originals().items()}
    results,data={},{}
    with ThreadPoolExecutor(4) as workers:
        for day in DATES:
            jobs=[(day,*spec,"quotes") for spec in TAPES]
            spectra=[]
            for spec,tape,meta in workers.map(market_quotes,workers.map(fetch,jobs)):
                data["/".join(spec)]=meta
                spectra.append(tape)
            results[day]=inspect(day,spectra)
            print(day,results[day].get("counts"),results[day].get("fx_anchor"),flush=True)
            artifact={"publisher":sources,"dates":DATES,"markets":TAPES,"inputs":data,
                      "fixed_vs_current_conversion":results}
            (ROOT/"rate-screen60.json").write_text(json.dumps(artifact,indent=2)+"\n",encoding="utf8",newline="\n")

if __name__=="__main__":
    main()
