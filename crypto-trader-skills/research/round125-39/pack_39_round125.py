import hashlib,json,sys
from pathlib import Path

root=Path(sys.argv[1])
def load(n):
    p=root/n
    b=p.read_bytes()
    return json.loads(b),{"file":n,"sha256":hashlib.sha256(b).hexdigest()}
october,oct_receipt=load("october-anchor-receipts.json")
december,dec_receipt=load("round125-39-december-native.json")
assert len(october)==4 and not any(x["genuine_anchor_available"] for x in october)
bst=next(x["target_segment_continuity"] for x in october if x["hour"]==21 and x["symbol"]=="BTCUSDT")
assert bst["forward_id_gaps"]==14 and len(bst["gaps"])==14
assert december["fixed_500ms"]["counts"]["raw_hits"]==december["all_update_receipts"]["counts"]["raw_hits"]==0
wire=sum(p.stat().st_size for p in root.iterdir() if p.suffix in (".zst",".gz"))
assert wire<=60_000_000
result={"id":39,"results":[],"coverage":[[39,"Pending · October books lack anchors and December native route stays below threshold",
 "October 10, 2025 Binance spot BTC/USDT and ETH/USDT hour files have no snapshots, and the BTC/USDT recorder has 14 forward sequence gaps inside the cascade window. The December 1, 2026 anchored native route has zero signals across 10,974 receipt-event checks and 959 fixed ticks. The strict 0.0007 BTC-per-ETH gate and 0.1 ETH size are unchanged."]],
 "source":"https://www.fmz.com/strategy/144257","protocol_sha256":hashlib.sha256((root/"protocol.md").read_bytes()).hexdigest(),
 "inputs":[oct_receipt,dec_receipt],"compressed_retained_bytes":wire,"october_data":"https://www.cryptohftdata.com/docs/rest-orderbook",
 "october_btc_first_gap_utc":bst["first_gap_receipt_utc"],"october_btc_21h17_gaps":[x for x in bst["gaps"] if "T21:17:" in x["receipt_utc"]],
 "december_peak":december["all_update_receipts"]["largest"],"december_native_links":december["native_links"]}
print(json.dumps(result,indent=2))
