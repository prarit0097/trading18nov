from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit,urlunsplit
from zipfile import ZipFile
import csv,gzip,io,json,re,requests,sys

root=Path(sys.argv[1])
index=json.loads((root/"public-index.json").read_bytes())
start=1782864000000
end=start+720000
guard=end+60000

def select(module):
    r=requests.get(index[module]["canonical_index"],timeout=12)
    r.raise_for_status()
    name=index[module]["objects"][0]["name"]
    chosen,=(x for outer in r.json()["data"] for part in outer["details"] for x in part["groupDetails"] if x["filename"]==name)
    path=urlsplit(chosen["url"])
    assert path.path==index[module]["objects"][0]["object_path"]
    assert path.hostname in ("qp-pri-hk.oss-cn-hongkong.aliyuncs.com","static.okx.com","static.coinall.ltd")
    return urlunsplit(("https",path.netloc,path.path,path.query,""))

def extract_book():
    h=sha256()
    class Prefix:
        bytes=0
        def read(self,n):
            max_bytes=16_000_000
            assert n>=0 and self.bytes+n<=max_bytes
            block=response.raw.read(n)
            self.bytes+=len(block)
            h.update(block)
            return block
    quotes=[]
    latest=0
    regressions=0
    header=[]
    with requests.get(select("6"),timeout=(8,15),stream=True) as response:
        if not response.ok:
            raise RuntimeError(f"Book request HTTP {response.status_code}")
        prefix=Prefix()
        with gzip.GzipFile(fileobj=prefix) as unz:
            rows=csv.reader(io.TextIOWrapper(unz,encoding="utf-8-sig",newline=""))
            header=next(rows)
            assert header[:8]==["timeMs","exchTimeMs","bid_1_px","bid_1_qty","bid_1_ordCnt","ask_1_px","ask_1_qty","ask_1_ordCnt"]
            indices=[header.index(f"{side}_{level}_{kind}") for level in range(1,4) for side in ("bid","ask") for kind in ("px","qty")]
            reached=False
            for row in rows:
                assert row[-1]=="BTC-USDT.OK"
                archived,native=map(int,row[:2])
                assert archived>=start and native>=start-1000
                if archived<latest:
                    regressions+=1
                latest=archived
                if archived>guard:
                    reached=True
                    break
                values=[row[i] for i in indices]
                px=list(map(float,values[::2]))
                assert 0<px[4]<px[2]<px[0]<=px[1]<px[3]<px[5] and min(map(float,values[1::2]))>0
                quotes.append([max(archived,native),archived,native,*values])
                assert len(quotes)<150000
        assert reached and quotes and quotes[0][1]<start+2000
        result={"etag":response.headers.get("ETag"),"wire_prefix_bytes":prefix.bytes,"wire_prefix_sha256":h.hexdigest(),
                "archive_rows_extracted":len(quotes),"prefix_archive_time_regressions":regressions,
                "guard_clock_seen":latest,"availability":"later of archived and exchange time"}
    quotes.sort(key=lambda x:tuple(x[:3]))
    data=(json.dumps(quotes,separators=(",",":"))+"\n").encode()
    (root/"selected-book.json").write_bytes(data)
    return result|{"selected_sha256":sha256(data).hexdigest()}

def extract_trades():
    with requests.get(select("1"),timeout=(8,15),stream=True) as response:
        if not response.ok:
            raise RuntimeError(f"Trades request HTTP {response.status_code}")
        raw=bytearray()
        for chunk in response.iter_content(131072):
            raw.extend(chunk)
            assert len(raw)<9_000_000
    trades=[]
    with ZipFile(io.BytesIO(raw)) as zipfile:
        shape=zipfile.namelist()
        [filename]=shape
        with zipfile.open(filename) as stream:
            reader=csv.DictReader(io.TextIOWrapper(stream,encoding="utf-8-sig"))
            header=reader.fieldnames
            obj=next(reader)
            (root/"trades-schema.json").write_text(json.dumps({"columns":header,"sample":obj},indent=2),encoding="utf-8")
            print("Trade schema",header,flush=True)
        assert zipfile.testzip() is None
    (root/"issuer-trades.zip").write_bytes(raw)
    return {"filename":filename,"sha256":sha256(raw).hexdigest(),"bytes":len(raw),"columns":header}

results={}
for name,method in (("trades",extract_trades),("book",extract_book)):
    try:
        results[name]=method()
        print(name,results[name],flush=True)
    except requests.RequestException as error:
        results[name]={"failure":type(error).__name__}
        print(name,results[name],flush=True)
(root/"capture-receipts.json").write_text(json.dumps(results,indent=2)+"\n",encoding="utf-8")
