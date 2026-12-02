import concurrent.futures
from datetime import datetime, UTC
from decimal import Decimal
import hashlib
import json
import sys
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

D=Decimal
p=Path(sys.argv[1])
rpc="https://api.routescan.io/v2/network/mainnet/evm/1/etherscan/api"
vault="0x21cfcecacb455da44deff585cff04b6172bb48e6"
buyer="0x5bb3a3a346227212a65a30d75d6f7bdc35c73896"
usdc="0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
jobs={
 "approve_5000":("0xb6ad32a04c3f09aecfa436bef5dd2dfe1815bcf27b11fdf3eeb701da47fdaa17",1688115959),
 "approve_10000":("0xcd92779ebd17c49b8a7b773dfc46a402f069b984e06b3d71f3101b79146e2bc6",1688126675),
 "deposit":("0x8cfe3aa9ce3bacb3c5b9a080f17e8cacfeb7625f1df10d5c6dcc17f0f3f9496b",1688126795),
 "premium":("0xc0601c74a1579b67144e54326af9ab75fc8460be77fbd748d8940aba65204c98",1688127467),
 "initiate":("0xde6710f8be1002d5b1a21b74eeb0ce2066d2c6841dd83289355940670a30ba77",1689344879),
 "payout":("0x85389df556bfa055c05eec991a1463934d90e93a0e0e32fdafc83be500a3908c",1689520055),
}
transfer_topic="0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
approval_topic="0x8c5be1e5ebec7d5bd14f71427d1e84f3dd0314c0f7b2291e5b200ac8c7c3b925"

def request(endpoint,payload=None):
 req=Request(endpoint,data=payload,headers={"User-Agent":"Historical research","Content-Type":"application/json"})
 with urlopen(req,timeout=15) as result:
  return result.read()


def remote(item):
 label,(tx,clock)=item
 close_time=(clock//60)*60000-1
 candle_open=close_time-59999
 receipt_url=rpc+"?"+urlencode({"module":"proxy","action":"eth_getTransactionReceipt","txhash":tx})
 raw=request(receipt_url)
 receipt=json.loads(raw)["result"]
 assert receipt["transactionHash"]==tx and receipt["status"]=="0x1"
 gas=int(receipt["gasUsed"],16)*int(receipt["effectiveGasPrice"],16)
 erc=[]
 for log in receipt["logs"]:
  if log["address"]!=usdc or log["topics"][0] not in (transfer_topic,approval_topic):
   continue
  sender,receiver="0x"+log["topics"][1][-40:],"0x"+log["topics"][2][-40:]
  erc.append({"type":"transfer" if log["topics"][0]==transfer_topic else "approval","from":sender,"to":receiver,"amount":str(D(int(log["data"],16))/10**6)})
 summary={"hash":tx,"block":int(receipt["blockNumber"],16),"block_hash":receipt["blockHash"],"tx_status":"success","tx_from":receipt["from"],"tx_to":receipt["to"],"clock_utc":datetime.fromtimestamp(clock,UTC).isoformat(),"receipt_url":receipt_url,"rpc_response_sha256":hashlib.sha256(raw).hexdigest(),"gas_used":int(receipt["gasUsed"],16),"gas_effective_wei":int(receipt["effectiveGasPrice"],16),"gas_wei":gas,"usdc_logs":erc}
 if label!="premium":
  assert receipt["from"]==buyer
  quote_url="https://data-api.binance.vision/api/v3/klines?"+urlencode({"symbol":"ETHUSDC","interval":"1m","startTime":candle_open-5*60000,"endTime":close_time,"limit":6})
  quote_raw=request(quote_url)
  result=json.loads(quote_raw)
  assert len(result)==6 and result[-1][0]==candle_open and result[-1][6]==close_time, (label,quote_url,result)
  result=[row for row in result if D(row[5])>0 and row[6]<clock*1000]
  assert result, (label,quote_url)
  result=result[-1:]
  quote=D(result[0][4])
  quote_cost=D(gas)*quote/D(10)**18
  summary.update({"price_url":quote_url,"price_sha256":hashlib.sha256(quote_raw).hexdigest(),"price_row":result[0],
                  "closed_mark_usdc":str(quote),"modeled_gas_usdc":str(quote_cost)})
 return label,summary

with concurrent.futures.ThreadPoolExecutor(max_workers=6) as e:
 rows=dict(e.map(remote,jobs.items()))
desc=lambda label,want: [(r['from'],r['to'],D(r['amount'])) for r in rows[label]['usdc_logs'] if r['type']==want]
assert (buyer,vault,D(10_000)) in desc("deposit","transfer")
assert (vault,buyer,D(10_100)) in desc("payout","transfer")
assert sum(amt for _,to,amt in desc("premium","transfer") if to==vault)==100
assert (buyer,vault,D(5_000)) in desc("approve_5000","approval")
assert (buyer,vault,D(10_000)) in desc("approve_10000","approval")
fee=D(0)
cash=10_000
cash_path=[cash]
for label in ("approve_5000","approve_10000","deposit","initiate","payout"):
 cost=D(rows[label]["modeled_gas_usdc"])
 fee+=cost
 cash-=cost
 if label=="payout":
  cash+=D(100)
 cash_path.append(cash)
assert cash==10_000+D(100)-fee
report={"method":"Independent transaction receipts queried at Ethereum mainnet RPC. USDC logs reconcile principal and net withdrawn. Gas is actual; USDC conversion uses completed Binance ETHUSDC minute reference. Capital is valued at principal until confirmed withdrawal for this cash-flow-only path.","rpc":rpc,"principal_usdc":"10000","proceeds_usdc":"10100","gas_usdc":str(fee),"net_usdc":str(D(100)-fee),"cost_only_drawdown_usdc":str(D(10_000)-min(cash_path)),"transactions":rows}
(p/"independent-ribbon-rpc-and-cost.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
print("All receipts and USDC transfers verified",fee,report["net_usdc"],report["cost_only_drawdown_usdc"])
