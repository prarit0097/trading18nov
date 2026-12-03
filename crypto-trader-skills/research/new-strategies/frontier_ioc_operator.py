"""Separate, attended testnet-only operator. Explicit arm requires a verified new-window receipt."""
import argparse
import asyncio
from decimal import Decimal as D
from hashlib import sha256
import json
import time

from account_preflight import authenticated
from frontier_ioc_evidence import ROOT,SLOT,REG_SHA,STUDY,insist
import frontier_ioc_guard as guard
from ioc_live_study import RegisteredIOC
from ioc_pilot_broker import IOCReceiptEvidence
from pilot_delta_broker import DeltaPilotBroker
from pilot_lifecycle import Pilot,SYMBOLS,exclusive,order_id,signed
from pilot_settlement import VERIFIED,evidence,leg_report,read_receipts
import pilot_supervisor as common


def previous_studies():
    for journal,settlement in ((common.JOURNAL,common.DIRECTORY/"settlement.json"),
                               (common.IOC_JOURNAL,common.IOC_DIRECTORY/"study-status.json")):
        old=common.previous(journal)
        if old:
            insist(old["phase"]=="complete" and settlement.is_file() and
                   json.loads(settlement.read_bytes()).get("status")=="verified","Other experiment requires audited recovery")


class FrontierPilot(RegisteredIOC):
    def bind_study(self,state):
        b=self.broker
        state.update(binding=b.binding,market_input_sha256=b.digest,signal_sides=b.signal_sides)
        insist(guard.cohort(b.account)==(state["binding"],state["id"]) and
               state["version"]==REG_SHA and state["candidate"]==STUDY,"Wrong new study identity")


class FrontierBroker(IOCReceiptEvidence,DeltaPilotBroker):
    def __init__(self,path,bind,batch,digest,code,clock,transport,writes,entries,source,permission):
        self.binding=bind;self.digest=digest;self.signal_sides=dict(zip(SYMBOLS,[1 if c=="L" else -1 for c in code]))
        self.source=source;self.guard=permission;self.send_deadline=0
        insist(guard.cohort(bind["account"])==(bind,batch) and len(code)==4 and
               set(code)<={"L","S"} and len(digest)==64 and all(c in "0123456789abcdef" for c in digest),
               "Unbound experiment or direction")
        super().__init__(path,account=bind["account"],write=writes,permission=(STUDY,REG_SHA) if entries else None,
                         batch_id=batch,transport=transport,clock=clock)

    def snapshot(self,batch):
        insist(batch["binding"]==self.binding and batch["market_input_sha256"]==self.digest and
               batch["id"]==self.batch_id and batch["account"]==self.account and
               (batch["candidate"],batch["version"])==(STUDY,REG_SHA),"Snapshot is not from this study")
        for s,term in batch.get("terms",{}).items():
            insist(signed(term["side"])==self.signal_sides[s],"Changed private entry side")
        for cmd in batch.get("commands",[]):
            if cmd["kind"]=="entry":insist(signed(cmd["side"])==self.signal_sides[cmd["symbol"]],"Changed journal direction")
        return DeltaPilotBroker.snapshot(self,batch)

    async def _dispatch(self,call,*,command,batch):
        async def guard_call(name,args):
            if name=="place_order" and not args.get("reduce_only",False):
                now=self.clock()
                insist(self.permission==(STUDY,REG_SHA) and self.guard(now) and now<self.send_deadline,
                       "Entry permission or market evidence expired before venue call")
            return await call(name,args)
        return await super()._dispatch(guard_call,command=command,batch=batch)

    async def prepare_entry(self,call,batch,cmd,view):
        now=self.clock()
        insist(self.write and self.permission==(STUDY,REG_SHA) and self.guard(now),"Fresh entries held")
        latest=self.source(now);now=self.clock()
        s=cmd["symbol"];terms=batch["terms"];term=terms[s]
        sent={c["symbol"] for c in batch["commands"] if c["kind"]=="entry"}
        pending=set(SYMBOLS)-sent
        insist(s in pending and latest["digest"]==self.digest and batch["binding"]==self.binding and
               latest["code"]=="".join("L" if self.signal_sides[k]>0 else "S" for k in SYMBOLS) and
               cmd["time_in_force"]=="ioc" and cmd["post_only"] is False and cmd["reduce_only"] is False and
               cmd["order_type"]=="limit" and cmd["size"]==3 and cmd["side"]==term["side"] and
               signed(cmd["side"])==self.signal_sides[s] and cmd["limit"]==term["limit"] and
               cmd["bracket_stop_loss_price"]==term["stop"] and cmd["bracket_take_profit_price"]==term["target"] and
               cmd["bracket_stop_trigger_method"]=="mark_price" and
               cmd["dispatch_before"]==cmd["cancel_at"]==batch["expiry"]==SLOT+60,"Different or duplicate entry")
        _,fresh=guard.bounded_quotes(latest,view,now,fixed=terms,pending=pending)
        insist(all(fresh[k]==terms[k] for k in pending),"Pending private price, leverage or sizing changed")
        for k in pending:
            leg=view["legs"][k]
            insist(leg["entry_state"]=="absent" and leg["attributable"] and
                   leg["position"]==leg["filled"]==leg["exited"]==0 and not leg["brackets"],"Unverified unfilled leg")
        for k in sent:
            leg=view["legs"][k]
            insist(leg["entry_state"]=="filled" and leg["filled"]==3 and not leg["exited"] and leg["attributable"] and
                   leg["position"]==3*self.signal_sides[k] and Pilot.protected(batch,k,terms[k],leg),"Previous leg not fully protected")
        self.send_deadline=min(latest["host_deadline"],SLOT+60,view["asof"]+3,*(
            m[k]+3 for m in view["markets"].values() for k in ("exchange_at","received_at","mark_at")))
        return dict(product_id=term["product_id"],size=3,side=term["side"],order_type="limit_order",
                    client_order_id=cmd["id"],time_in_force="ioc",limit_price=term["limit"],reduce_only=False,
                    post_only=False,bracket_stop_loss_price=term["stop"],bracket_take_profit_price=term["target"],
                    bracket_stop_trigger_method="mark_price")


async def settle(call,batch,receipts):
    insist(batch["phase"]=="complete" and guard.cohort(batch["account"])==(batch["binding"],batch["id"]) and
           (batch["candidate"],batch["version"])==(STUDY,REG_SHA),"Unverified settlement identity")
    attempts,children=read_receipts(receipts,batch["account"])
    counts={};intents=set()
    for cmd in batch["commands"]:
        s,k=cmd["symbol"],cmd["kind"];n=counts.get((s,k),0)
        insist(s in SYMBOLS and cmd["environment"]=="india_testnet" and cmd["batch"]==batch["id"] and
               cmd["account"]==batch["account"] and cmd["product_id"]==batch["terms"][s]["product_id"] and
               cmd["id"]==order_id(batch["id"],k,s,n),"Unowned settlement command")
        counts[s,k]=n+1;intents.add(cmd["id"])
    insist(set(attempts)<=intents,"Foreign attempt in study journal")
    private=await evidence(call,batch)
    legs={s:leg_report(s,batch,attempts,children,private,ioc=True) for s in SYMBOLS}
    insist(all(r["status"] in VERIFIED for r in legs.values()),"Unresolved fills or wallet postings")
    settled=[r for r in legs.values() if r["status"]=="settled"]
    return dict(status="verified",study=STUDY,legs=legs,verified_roundtrips=len(settled),
                net_usd=str(sum(D(r["net_usd"]) for r in settled)) if settled else None)


def execute(connection,mode,*,clock=time.time,source=guard.original_view,permission=guard.quota_and_holds):
    insist(mode in ("preview","arm","recover"),"Unknown operator mode")
    if mode!="recover":insist(SLOT+35<clock()<SLOT+60,"Outside the fresh private window")
    account=connection.request(common.identity);bind,batch=guard.cohort(account)
    root=guard.PRIVATE;root.mkdir(parents=True,exist_ok=True)
    journal=root/"lifecycle.sqlite";receipts=root/"receipts.sqlite"
    with exclusive(common.ACCOUNT_MUTEX):
        state=common.previous(journal)
        if state:
            insist(state["binding"]==bind and state["id"]==batch and state["account"]==account and
                   (state["candidate"],state["version"])==(STUDY,REG_SHA),"Foreign prior study owner")
            digest=state["market_input_sha256"]
            code="".join("L" if state["signal_sides"][s]==1 else "S" for s in SYMBOLS)
            if mode=="preview":return {"status":"existing_study","phase":state["phase"]}
        else:
            if mode=="recover":return {"status":"no_existing_study"}
            previous_studies()
            if mode=="arm":insist(permission(clock()),"Study stopped or quota reserve")
            current=source(clock());digest=current["digest"];code=current["code"]
        if not state or state["phase"]!="complete":
            fresh=mode=="arm" and state is None
            broker=FrontierBroker(receipts,bind,batch,digest,code,clock,connection,mode!="preview",fresh,source,permission)
            if state is None:
                seed=dict(binding=bind,market_input_sha256=digest,start=int(clock()),commands=[],account=account,
                          id=batch,candidate=STUDY,version=REG_SHA)
                view=broker.snapshot(seed)
                insist(view["account"]==account and all(leg["attributable"] and leg["entry_state"]=="absent" and
                       leg["position"]==leg["exited"]==leg["filled"]==0 and not leg["brackets"] for leg in view["legs"].values()),
                       "Existing private holdings or open orders")
                current=source(clock());insist(current["digest"]==digest and current["code"]==code,"Changed source")
                quotes,_=guard.bounded_quotes(current,view,clock())
                if mode=="preview":return {"status":"private_preview_passed","code":code}
            pilot=FrontierPilot(journal,broker,account=account,permission=broker.permission,clock=clock)
            state=state or pilot.start(batch,STUDY,REG_SHA,quotes,int(clock()),expires_at=SLOT+60)
            state=common.supervise(pilot,state,allow_entries=fresh,clock=clock)
        result=connection.request(lambda call:settle(call,state,receipts),timeout=40)
        dest=root/"settlement.json"
        if dest.exists():insist(json.loads(dest.read_bytes())==result,"Previously verified settlement differs")
        else:
            tmp=dest.with_suffix(".tmp");tmp.write_text(json.dumps(result,sort_keys=True),encoding="utf8");tmp.replace(dest)
        return result


async def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode",choices=["preview","arm","recover"],default="preview",nargs="?")
    args=ap.parse_args()
    async def run(call):
        return await asyncio.to_thread(execute,common.Connected(call,asyncio.get_running_loop()),args.mode)
    try:result=await authenticated(run)
    except Exception as e:
        print(json.dumps(dict(status="not_verified",reason_type=type(e).__name__)));return
    print(json.dumps({k:v for k,v in result.items() if k!="legs"},sort_keys=True))


if __name__=="__main__":asyncio.run(main())
