"""One price-capped testnet execution study of the registered R6 divergence signal."""
import argparse
import asyncio
from decimal import Decimal as D
import json
import time

from account_preflight import HOLDS, authenticated
from ioc_pilot import RULE, RULE_HASH, plan, price_cap, registration, stable_batch_id
from ioc_pilot_broker import IOCReceiptEvidence, batch_identity
from pilot_delta_broker import DeltaPilotBroker
from pilot_lifecycle import Pilot, SYMBOLS, exclusive, number, order_id, require, signed
from pilot_settlement import VERIFIED, evidence, leg_report, read_receipts
import pilot_supervisor as common
from round6_enrollment import unpack

RECEIPTS=common.IOC_DIRECTORY/"receipts.sqlite"


class RegisteredIOC(Pilot):
    seconds_from_slot_to_expiry=60

    def bind_study(self,state):
        state.update(binding=self.broker.binding,market_input_sha256=self.broker.digest,
                     signal_sides=dict(self.broker.signal_sides))
        require(state["id"]==stable_batch_id(state["binding"]) and state["version"]==RULE_HASH
                and state["candidate"]==RULE,"Wrong IOC enrollment")

    @staticmethod
    def eligible_price(side,limit,bid,ask,market,now):
        tick=number(market["tick"])
        if not all(0<=float(now)-market[k]<=3 for k in ("exchange_at","received_at","mark_at")):
            return False
        if market["exchange_at"]>market["received_at"] or bid==ask:
            return False
        cap=price_cap(signed(side),bid,ask,tick)
        size=number(market["ask_size" if side=="buy" else "bid_size"])
        return size>=3 and (ask<=limit<=cap if side=="buy" else cap<=limit<=bid)

    def decide(self,state,view,now):
        command=super().decide(state,view,now)
        if command and command["kind"]=="entry":
            prior={c["symbol"] for c in state["commands"] if c["kind"]=="entry"}
            if any(view["legs"][s]["entry_state"]!="filled" for s in prior):
                return None
            command.update(time_in_force="ioc",post_only=False)
        return command


class ArmedIOC(IOCReceiptEvidence,DeltaPilotBroker):
    def __init__(self,receipts,*,binding,digest,transport,allow_entries,clock=time.time,source=unpack):
        self.binding,self.digest,self.source=binding,digest,source
        batch=batch_identity(binding,digest)
        super().__init__(receipts,account=binding["account"],batch_id=batch,write=True,transport=transport,
                         clock=clock,permission=(RULE,RULE_HASH) if allow_entries else None)

    async def prepare_entry(self,call,batch,c,view):
        now=self.clock()
        signal=self.source(self.binding,now)
        s=c["symbol"];term=batch["terms"][s]
        require(signal["digest"]==self.digest and batch["binding"]==self.binding and
                self.permission==(RULE,RULE_HASH) and not (common.IOC_DIRECTORY/"ENTRY_HOLD").exists()
                and all(h.is_file() for h in HOLDS) and c["time_in_force"]=="ioc" and c["post_only"] is False
                and c["reduce_only"] is False and c["order_type"]=="limit" and c["size"]==3
                and c["side"]==term["side"] and signed(c["side"])==signal["sides"][s]
                and c["limit"]==term["limit"] and c["bracket_stop_loss_price"]==term["stop"]
                and c["bracket_take_profit_price"]==term["target"] and c["bracket_stop_trigger_method"]=="mark_price"
                and c["dispatch_before"]==c["cancel_at"]==batch["expiry"] and now<batch["expiry"],
                "Expired, held or different IOC experiment")
        require(not view["foreign_activity"] and view["daily_postings_linked"] and 0<=now-view["asof"]<=3,
                "Fresh account reconciliation required")
        submitted={cmd["symbol"] for cmd in batch["commands"] if cmd["kind"]=="entry"}
        require(s not in submitted,"Duplicate IOC entry")
        pending=set(SYMBOLS)-submitted
        for sym in pending:
            leg=view["legs"][sym]
            require(leg["entry_state"]=="absent" and not leg["position"] and leg["attributable"] and
                    RegisteredIOC.terms(batch["quotes"][sym],view["markets"][sym],now)==batch["terms"][sym],
                    "Pending IOC terms or ownership changed")
        for sym in submitted:
            leg=view["legs"][sym]
            require(leg["entry_state"]=="filled" and leg["filled"]==3 and not leg["exited"] and leg["attributable"]
                    and leg["position"]==signed(batch["terms"][sym]["side"])*3
                    and Pilot.protected(batch,sym,batch["terms"][sym],leg),"Earlier IOC leg not fully protected")
        require(sum(number(batch["terms"][x]["margin"]) for x in pending)<=number(view["available"])*D(".8")
                and number(view["daily_loss"])+sum(number(t["risk"]) for t in batch["terms"].values())<=30,
                "Live combined margin or risk veto")
        return dict(product_id=term["product_id"],size=3,side=term["side"],order_type="limit_order",
                    client_order_id=c["id"],limit_price=term["limit"],post_only=False,reduce_only=False,
                    time_in_force="ioc",bracket_stop_loss_price=term["stop"],
                    bracket_take_profit_price=term["target"],bracket_stop_trigger_method="mark_price")


def initial(broker,signal,clock):
    binding=broker.binding
    seed=dict(id=broker.batch_id,account=broker.account,candidate=RULE,version=RULE_HASH,start=int(clock()),
              binding=binding,market_input_sha256=broker.digest,commands=[])
    view=broker.snapshot(seed)
    markets={s:dict(m,symbol=s,tick_size=m["tick"],taker_commission_rate=m["taker_fee"]) for s,m in view["markets"].items()}
    empty=not view["foreign_activity"] and all(l["attributable"] and l["entry_state"]=="absent" and
        l["filled"]==l["exited"]==l["position"]==0 and not l["brackets"] for l in view["legs"].values())
    facts=dict(account=view["account"],environment=view["environment"],asof=view["asof"],complete=view["complete"],
               flat_and_order_free=empty,verified_daily_postings=view["daily_postings_linked"],
               legacy_holds=all(p.is_file() for p in HOLDS),day_loss=view["daily_loss"],available=view["available"])
    proposal=plan(binding,signal["features"],signal["bars"],signal["received"],markets,facts,clock())
    quotes={}
    for s,t in proposal["terms"].items():
        book=signal["books"][s]; sign=signal["sides"][s];tick=markets[s]["tick_size"]
        original_cap=price_cap(sign,book["bid"],book["ask"],tick)
        require(signed(t["side"])==sign and t["client_order_id"]==order_id(seed["id"],"entry",s,0) and
                sign*(number(t["cap"])-original_cap)<=0,"Would chase beyond original price cap")
        quotes[s]=dict(symbol=s,side=t["side"],limit=t["cap"],contracts=3,scheduled_slot=binding["slot"],
                       asof=int(view["asof"]))
    return quotes


async def settled(call,batch):
    require(batch["phase"]=="complete" and batch_identity(batch["binding"],batch["market_input_sha256"])==batch["id"]
            and batch["version"]==RULE_HASH and batch["candidate"]==RULE,"Unknown enrollment")
    attempts,children=read_receipts(RECEIPTS,batch["account"])
    intents=set()
    counts={}
    for c in batch["commands"]:
        s,k=c["symbol"],c["kind"]
        n=counts.get((s,k),0)
        require(s in SYMBOLS and c["environment"]=="india_testnet" and c["batch"]==batch["id"]
                and c["account"]==batch["account"] and c["product_id"]==batch["terms"][s]["product_id"]
                and c["id"]==order_id(batch["id"],k,s,n),"Unregistered action")
        counts[s,k]=n+1;intents.add(c["id"])
    require(set(attempts)<=intents,"Unregistered IOC attempt")
    private=await evidence(call,batch)
    result={s:leg_report(s,batch,attempts,children,private,ioc=True) for s in SYMBOLS}
    require(all(r["status"] in VERIFIED for r in result.values()),"Wallet reconciliation pending")
    rows=[r for r in result.values() if r["status"]=="settled"]
    return dict(status="verified",family=RULE,legs=result,verified_roundtrips=len(rows),
                net_usd=str(sum(number(r["net_usd"]) for r in rows)) if rows else None)


def execute(connection,slot,mode,clock=time.time,source=unpack,allow_margin=False):
    from ioc_margin import account_guard, preview as margin_review, adjust_locked
    owner=connection.request(common.identity)
    common.IOC_DIRECTORY.mkdir(parents=True,exist_ok=True)
    with account_guard() as lease:
        state=common.previous(common.IOC_JOURNAL)
        if state:
            binding=registration(owner,state["binding"]["slot"])
            require(state["binding"]==binding and state["id"]==stable_batch_id(binding),"Wrong prior enrollment")
            digest=state["market_input_sha256"]
        else:
            if mode=="recover":
                return dict(status="no_registered_cohort")
            binding=registration(owner,slot)
            signal=source(binding,clock())
            digest=signal["digest"]
            old=common.previous(common.JOURNAL)
            require(old is None or old["account"]==owner and old["phase"]=="complete","Passive pilot needs recovery")
            require(all(p.is_file() for p in HOLDS) and not (common.IOC_DIRECTORY/"ENTRY_HOLD").exists(),
                    "Study held or prior campaign status changed")
        if state is None or state["phase"]!="complete":
            broker=ArmedIOC(RECEIPTS,binding=binding,digest=digest,transport=connection,
                            allow_entries=mode=="arm" and state is None,clock=clock,source=source)
            # Exit recovery uses the directions sealed before the first order. New entries
            # additionally re-run the frozen rule from its public receipt before every send.
            broker.signal_sides=dict(state["signal_sides"] if state else signal["sides"])
            require(set(broker.signal_sides)==set(SYMBOLS) and all(type(v) is int and v in (-1,1)
                    for v in broker.signal_sides.values()),"Missing original signed directions")
            if mode=="preview":
                broker.write=False
                if state is not None:return dict(status="existing_cohort",phase=state["phase"])
                initial(broker,signal,clock)
                return dict(status="private_preview_passed",sides=signal["sides"])
            pilot=RegisteredIOC(common.IOC_JOURNAL,broker,account=owner,permission=broker.permission,clock=clock)
            if state is None:
                margin_attempted=False
                for n in range(3):
                    try:
                        quotes=initial(broker,signal,clock)
                        state=pilot.start(broker.batch_id,RULE,RULE_HASH,quotes,int(clock()),expires_at=slot+60)
                        break
                    except ValueError as err:
                        if (str(err)=="Cash or loss reserve insufficient" and allow_margin and mode=="arm"
                                and not margin_attempted and n<2):
                            margin_attempted=True
                            review=margin_review(broker,clock)
                            if review["status"]=="current_levels_pass":
                                continue
                            if review["status"]!="margin_only_review" or clock()>=review["deadline"]:
                                return dict(status="current_account_budget_veto")
                            grant=dict(review,approved=True,issued_at=clock(),expires_at=review["deadline"])
                            change=adjust_locked(broker,common.IOC_DIRECTORY/"margin-settings.sqlite",grant,lease,clock)
                            common.notify(margin_check=change["status"],changed_symbols=change["verified_symbols"])
                            if change["status"]=="settings_verified_new_full_plan_required":
                                continue
                            return dict(status=change["status"])
                        temporary=str(err) in ("Unknown, stale or thin product","Ineligible limit price or book")
                        if not temporary or n==2 or clock()>slot+50 or common.previous(common.IOC_JOURNAL) is not None:
                            raise
                        time.sleep(.6)
            state=common.supervise(pilot,state,allow_entries=broker.permission is not None,clock=clock)
        return connection.request(lambda call:settled(call,state),timeout=40)


async def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preview-slot",type=int)
    mode.add_argument("--arm-slot",type=int)
    mode.add_argument("--recover",action="store_true")
    parser.add_argument("--allow-margin-adjustment",action="store_true",help="Enable the smallest authorized same-slot product setting change on a pure margin veto")
    args=parser.parse_args()
    async def session(call):
        linked=common.Connected(call,asyncio.get_running_loop())
        return await asyncio.to_thread(execute,linked,args.arm_slot or args.preview_slot,
                                      "recover" if args.recover else "arm" if args.arm_slot else "preview",
                                      allow_margin=args.allow_margin_adjustment)
    try:
        outcome=await authenticated(session)
    except Exception as err:
        # Third-party transport errors can carry private payloads. Print a typed status only.
        outcome=dict(status="not_verified",error_type=type(err).__name__)
    if args.preview_slot is None and common.IOC_DIRECTORY.is_dir():
        status=common.IOC_DIRECTORY/"study-status.json"
        with exclusive(common.IOC_DIRECTORY/"status-writer"):
            temp=status.with_suffix(".tmp")
            temp.write_text(json.dumps(outcome,allow_nan=False,sort_keys=True),encoding="utf8")
            temp.replace(status)
    common.notify(**outcome)


if __name__=="__main__":
    asyncio.run(main())
