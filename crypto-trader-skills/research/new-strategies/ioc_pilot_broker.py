"""Authenticated read-only normalizer for the isolated R6 prospective IOC study.

No order can be sent through this class. The passive pilot's normalized role,
time-in-force and partial-fill assumptions are replaced for signed IOC legs.
"""
import asyncio
from copy import deepcopy
from pathlib import Path
import time

from ioc_pilot import RULE, RULE_HASH, observed_signal, registration, stable_batch_id
from pilot_delta_broker import DeltaPilotBroker, PinnedMCP, demo, integer, market, result, wallet_identity
from pilot_lifecycle import number, require, signed


def batch_identity(binding,digest):
    require(binding==registration(binding["account"],binding["slot"]) and type(digest) is str
            and len(digest)==64 and all(c in "0123456789abcdef" for c in digest),"Invalid R6 receipt identity")
    return stable_batch_id(binding)


class IOCReceiptEvidence:
    """Shared signed IOC evidence validation; this mixin contains no transport or dispatch."""
    def bind_signal(self,row,*,asof):
        require(row["market_input_sha256"]==self.digest,"Public receipt digest mismatch")
        observed_signal(row,self.binding,asof)
        self.signal_sides=dict(row["findings"][RULE]["sides"])

    def snapshot(self,batch):
        require(batch["id"]==self.batch_id and batch["account"]==self.account and batch["candidate"]==RULE
                and batch["version"]==RULE_HASH and batch["binding"]==self.binding
                and batch["market_input_sha256"]==self.digest,"Wrong IOC batch or private journal")
        sides=getattr(self,"signal_sides",None)
        require(sides and all(v["side"]==("buy" if sides[s]==1 else "sell") for s,v in batch.get("terms",{}).items())
                and all(c["side"]==("buy" if sides[c["symbol"]]==1 else "sell")
                        for c in batch["commands"] if c["kind"]=="entry"),"Unbound or substituted signal direction")
        return super().snapshot(batch)

    async def market_snapshot(self,call,symbol):
        async def book_and_time():
            book=await result(call,"get_orderbook",dict(symbol=symbol,depth=1))
            return book,self.clock()
        m,(b,received)=await asyncio.gather(market(call,symbol),book_and_time())
        require(b["symbol"]==symbol and len(b["buy"])==len(b["sell"])==1,"Missing top-of-book receipt")
        bid,ask=b["buy"][0],b["sell"][0]
        m.update(bid=bid["price"],ask=ask["price"],bid_size=integer(bid["size"]),ask_size=integer(ask["size"]),
                 mark_at=m["timestamp"],exchange_at=b["last_updated_at"]/1e6,received_at=received)
        m["timestamp"]=min(m["mark_at"],m["exchange_at"],received)
        return m

    @staticmethod
    def validate_entry_order(o,c):
        require(c["post_only"] is False and c["time_in_force"]=="ioc" and
                o["order_type"]=="limit_order" and o["time_in_force"]=="ioc" and
                o.get("post_only") is not True and number(o["limit_price"])==number(c["limit"]) and
                number(o["bracket_stop_loss_price"])==number(c["bracket_stop_loss_price"]) and
                number(o["bracket_take_profit_price"])==number(c["bracket_take_profit_price"]) and
                (o.get("meta_data") or {}).get("bracket_stop_trigger_method",
                    o.get("bracket_stop_trigger_method"))=="mark_price","Different attached IOC entry")

    @staticmethod
    def validate_entry_fill(f,entry,pid):
        require(integer(f["size"])>0 and f["role"]=="taker" and f["product_id"]==pid and
                f["side"]==entry["side"] and number(f["price"])>0 and
                signed(entry["side"])*(number(f["price"])-number(entry["limit_price"]))<=0,
                "Different signed IOC fill or price exceeds approved cap")

    def _owned(self,batch,markets,positions,opened,closed,fills):
        # Some venue representations use closed for a terminal IOC with a
        # remaining quantity. Record cancelled-remainder semantics so the
        # passive coordinator cannot accidentally classify that leg as full.
        entries={c["id"] for c in batch["commands"] if c["kind"]=="entry"}
        normalized=[dict(o,state="cancelled") if o.get("client_order_id") in entries and
                    o["state"]=="closed" and integer(o["unfilled_size"])>0 else o for o in closed]
        return super()._owned(batch,markets,positions,opened,normalized,fills)


class IOCPrivateReader(IOCReceiptEvidence,DeltaPilotBroker):
    def __init__(self, receipts, *, binding, digest, public_receipt=None, transport=None, clock=time.time, timeout=14):
        self.binding=deepcopy(binding)
        self.digest=digest
        batch=batch_identity(binding,digest)
        require(public_receipt is not None,"Original prospective R6 receipt required")
        self.bind_signal(public_receipt,asof=public_receipt["observed_at"] if Path(receipts).is_file() else clock())
        active=transport or PinnedMCP()
        async def identity(call):
            await demo(call)
            require(wallet_identity(await result(call,"get_wallet_balances",{}))==binding["account"],
                    "Wrong private demo account")
        async def check():
            return await asyncio.wait_for(active.run(identity),timeout)
        asyncio.run(check())
        super().__init__(receipts,account=binding["account"],write=False,
            batch_id=batch,transport=active,clock=clock,timeout=timeout)

    async def prepare_entry(self,*args,**kwargs):
        raise ValueError("Read-only IOC audit")

    def dispatch(self,command):
        raise ValueError("Read-only IOC audit")

    async def _dispatch(self,*args,**kwargs):
        raise ValueError("Read-only IOC audit")
