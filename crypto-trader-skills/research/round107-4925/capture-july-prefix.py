"""Recover complete BTC/ETH filter objects from the dated archived response prefix."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

r=Path(sys.argv[1])
routes=[("20220701234111","v3"),("20220701234045","v1")]

def capture(item):
    stamp, version=item
    url=f"https://web.archive.org/web/{stamp}id_/https://api.binance.com/api/{version}/exchangeInfo"
    receipt={"url":url,"timestamp_utc":stamp}
    try:
        with urlopen(Request(url, headers={"User-Agent":"Historical-market-data-verification/1.0"}),timeout=22) as response:
            raw=response.read(10_000_001)
            assert len(raw)<=10_000_000
            receipt.update(http_status=response.status,final_url=response.url,
                headers={k:response.headers[k] for k in ("Content-Type","Content-Length","Content-Range","x-archive-orig-content-length") if k in response.headers},
                bytes=len(raw),sha256=sha256(raw).hexdigest())
        if raw.startswith(b"\x1f\x8b"):
            # Decode only the available prefix even when the whole gzip stream was truncated.
            import zlib
            raw=zlib.decompressobj(zlib.MAX_WBITS | 16).decompress(raw,22_000_000)
        text=raw.decode("utf-8",errors="replace")
        decoder=json.JSONDecoder()
        root_header=re.match(r'\s*\{\s*"timezone"\s*:\s*"UTC"\s*,\s*"serverTime"\s*:\s*(\d+)',text)
        receipt["utc_exchange_header"]=root_header.group(1) if root_header else None
        output={}
        for market in ("BTCUSDT","ETHUSDT"):
            match=re.search(r'\{\s*"symbol"\s*:\s*"' + market + r'"',text)
            if not match:
                continue
            obj,length=decoder.raw_decode(text[match.start():])
            assert obj["symbol"]==market
            output[market]={"record":obj,
                "decoded_object_sha256":sha256(text[match.start():match.start()+length].encode()).hexdigest(),
                "decoded_start_byte":len(text[:match.start()].encode())}
        name=f"exchange-info-{stamp}-decoded.response"
        (r/name).write_bytes(raw)
        receipt.update(decoded_file=name,decoded_sha256=sha256(raw).hexdigest(),
                       markets={symbol:{"status":obj["record"]["status"],"filters":obj["record"]["filters"]}
                                for symbol,obj in output.items()},
                       verified_complete_objects=output)
    except (HTTPError,URLError,TimeoutError,ValueError,OSError,AssertionError,KeyError) as problem:
        receipt.update(error_type=type(problem).__name__,error_status=getattr(problem,"code",None))
    return receipt

with ThreadPoolExecutor(2) as workers:
    out=list(workers.map(capture,routes))
(r/"july-exact-prefix-witnesses.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8",newline="\n")
for x in out:
    print(x["timestamp_utc"],x.get("bytes"),x.get("utc_exchange_header"),list(x.get("markets",{})),x.get("error_type"))
