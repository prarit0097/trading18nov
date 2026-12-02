import bisect
import csv
import datetime as dt
import hashlib
import io
import json
import re
import sys
import zipfile
from decimal import Decimal
from pathlib import Path

from verify_santos_listing_1384 import SOURCE_SHA, capture, clock, cut, read_native, sha

root = Path(sys.argv[1])
pinned = Path(sys.argv[2]).read_bytes()
assert sha(pinned)==SOURCE_SHA
sealed = root/"round122-santos1384-native-boundary.json"
primary = json.loads(sealed.read_bytes())
receipts = {x["name"]:x for x in primary["capture_receipts"]}
trades, books, _, _, _ = read_native(root, receipts)
receive = [t for t, _ in trades]
code = re.search(r"``` python\n(.*?)\n```", pinned.decode("utf8").replace("\r\n","\n"), re.S)[1]

class Horizon(Exception):
    pass

class Broker:
    def __init__(self, throws):
        self.throws = throws
        self.now = books[0][0]
        self.ended = False
        self.sells = []
    def GetAccount(self):
        return {"Stocks":0}
    def GetCurrency(self):
        return "SANTOS_USDT"
    def SetPrecision(self, *params):
        assert params == (1,0)
    def GetTicker(self):
        idx = bisect.bisect_right(receive,self.now)-1
        return {"Last": Decimal(trades[idx][1]["p"])}
    def Buy(self, *_):
        self.now += 400_000
    def Sell(self, _, qty):
        self.sells.append({"at":clock(self.now),"base_qty":int(qty)})
        if self.throws:
            raise RuntimeError("Modeled response throws")
        return None
    def Sleep(self, millis):
        self.now += millis * 10_000
        if self.now > cut("2021-12-01T11:00:30.5000000Z"):
            raise Horizon()

def run(throws):
    broker = Broker(throws)
    env = {"exchange":broker, "XX":Decimal(200), "Log":lambda *args:None, "Sleep":broker.Sleep}
    exec(compile(code,"pinned issued strategy","exec"),env)
    completed = False
    try:
        env["main"]()
        completed = True
    except Horizon:
        pass
    return {"code_returned":completed, "modeled_sell_request_count":len(broker.sells), "sample":broker.sells[:4]}

null, throws = run(False),run(True)
assert null["code_returned"] and null["modeled_sell_request_count"] == 1
assert not throws["code_returned"] and throws["modeled_sell_request_count"] > 1
assert null["sample"][0] == throws["sample"][0]
op = root/"opusdt"
m = {x["name"]:x for x in json.loads((op/"op-market-receipts.json").read_bytes())}
for name in ("op-historical-info","binance-spot-june1-info"):
    assert json.loads(capture(op,m,name))==[]
assert capture(op,m,"op-native-479")==b""
native = {}
for line in capture(op,m,"op-native-480").splitlines():
    if not line:
        continue
    t,b = line.split(b" ",1)
    x = json.loads(b)["data"]
    k = x.get("e","bookTicker")
    native.setdefault(k,{"receive_utc":t.decode(),"data":x})
assert "depthSnapshot" not in native and native["trade"]["data"]["t"]==2191
raw = capture(op,m,"op-trades")
assert sha(raw)==capture(op,m,"op-trades-checksum").decode().split()[0]
with zipfile.ZipFile(io.BytesIO(raw)) as z, z.open(z.namelist()[0]) as data:
    first = next(csv.reader(io.TextIOWrapper(data,encoding="utf8")))
assert first[:3]==["0","1.44000000","6.95000000"]
assert int(first[4])==1654070400000
record = {
    "strategy_id":1384,
    "primary_report_sha256":sha(sealed.read_bytes()),
    "sell_control_flow": {
        "nonthrowing_null_return":null,"throwing_response":throws,
        "model_horizon_utc":"2021-12-01T11:00:30.5000000Z",
        "finding":"A nonthrowing return ends the strategy without fill confirmation. The catch also handles Sell exceptions. The gated 30 ms retry loop can submit repeatedly if the Sell call throws. These are supplied local exchange responses and no fills or exchange responses are attributed."
    },
    "alternative_opening_coverage":{
        "market":"OPUSDT", "first_day_utc":"2022-06-01", "source":"https://www.binance.com/en/support/announcement/detail/e16f9c0d30834449bc5b25c39ca80846",
        "scheduled_open":"2022-06-01T08:00:00Z",
        "issuer_trade_zero":{"event_utc":dt.datetime.fromtimestamp(int(first[4])/1000,dt.timezone.utc).isoformat(),"price":first[1],"quantity":first[2]},
        "first_public_native_trade":{"receive_utc":native["trade"]["receive_utc"],"trade_id":2191,"price":native["trade"]["data"]["p"]},
        "first_public_native_bbo":{"receive_utc":native["bookTicker"]["receive_utc"],"data":native["bookTicker"]["data"]},
        "qualification":"Public venue tape confirms the opening, while the native provider misses the first 2,191 IDs and the opening book anchor. No OP playback was scored.",
        "receipts":list(m.values()),
    },
}
print(json.dumps(record,indent=2))
