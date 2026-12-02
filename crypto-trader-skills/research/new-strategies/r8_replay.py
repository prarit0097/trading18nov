"""R8 read-only replay. Inputs are sealed prospective-format Delta public L1/trade chunks."""
import argparse
from bisect import bisect_right
from collections import Counter
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path

SYMBOLS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")
FREEZE = int(datetime(2026, 12, 2, 20, 9, tzinfo=timezone.utc).timestamp()) * 1000
PRODUCTS = Path(__file__).resolve().parents[2] / "runs/trade1/candidate-input-products.json"
MAKER_FEE, MAKER_DRAG = .000236, .00010
TAKER_FEE, TAKER_DRAG = .00059, .00030


class Tape:
    def __init__(self, root):
        status = json.loads((root/"status.json").read_bytes())
        if status["source"] != "wss://socket-ind-pub.testnet.deltaex.org":
            raise ValueError("Unexpected source")
        self.books = {s: [] for s in SYMBOLS}
        self.trades = {s: [] for s in SYMBOLS}
        self.breaks = {s: [] for s in SYMBOLS}
        self.hashes = {}
        self.start, self.end = float("inf"), 0
        for chunk in status["chunks"]:
            filename = chunk["file"]
            if Path(filename).name != filename:
                raise ValueError("Bad chunk name")
            raw = (root/filename).read_bytes()
            digest = sha256(raw).hexdigest()
            if digest != chunk["sha256"]:
                raise ValueError("Unverified chunk")
            self.hashes[filename] = digest
            for line in gzip.decompress(raw).splitlines():
                r = json.loads(line)
                s, k, ms = r.get("symbol"), r["kind"], r["received_ms"]
                self.start, self.end = min(self.start, ms), max(self.end, ms)
                if k == "control" and r["event"] in {"book_gap","book_stale","connection_end","connection_open","subscription_error","invalid_market_message"}:
                    for sym in ([s] if s in SYMBOLS else SYMBOLS):
                        self.breaks[sym].append(ms)
                if s not in SYMBOLS or k not in {"book","trade"}:
                    continue
                if k == "trade" and r.get("ambiguous_repeat"):
                    continue
                if r.get("fresh") is not True or not all(-2000 <= ms-r[key]/1000 <= 3000 for key in ("publish_us","exchange_us")):
                    continue
                # Both exchange clocks must have passed before this event can be used.
                r["observable"] = max(ms,(r["publish_us"]+999)//1000,(r["exchange_us"]+999)//1000)
                (self.books if k == "book" else self.trades)[s].append(r)
        self.clocks = {}
        for s in SYMBOLS:
            for data in (self.books, self.trades):
                data[s].sort(key=lambda r:(r["observable"],r["observation_seq"]))
            self.clocks[s] = [r["observable"] for r in self.books[s]]
            self.breaks[s].sort()

    def book(self, sym, t, conn=None):
        j = bisect_right(self.clocks[sym],t)-1
        if j < 0:
            return None
        r = self.books[sym][j]
        if (conn is not None and conn != r["connection"]) or r["received_ms"] < t-3000:
            return None
        if any(not 0 <= t-r[key]/1000 <= 3000 for key in ("exchange_us","publish_us")):
            return None
        if float(r["bid"]) >= float(r["ask"]) or min(float(r["bid_contracts"]),float(r["ask_contracts"])) <= 0:
            return None
        return r

    def broken(self, sym, begin, end):
        marks = self.breaks[sym]
        return bisect_right(marks,end)>bisect_right(marks,begin)


def quote(book, side):
    return float(book["bid" if side==1 else "ask"])


def depth(book, side):
    return float(book["bid_contracts" if side==1 else "ask_contracts"])


def anchor_ok(book, tick):
    return book and min(depth(book,1),depth(book,-1)) >= 3 and all(
        Decimal(str(book[k])) % Decimal(str(tick)) == 0 for k in ("ask","bid"))


def passive(book, side, price):
    return (price <= quote(book,1) if side==1 else price >= quote(book,-1))


def traded(row, side, price, placed, conn):
    return (row["connection"]==conn and row["received_ms"]>placed
            and row["exchange_us"]>placed*1000 and row["publish_us"]>placed*1000
            and row["aggressor"]==("sell" if side==1 else "buy")
            and (float(row["price"])-price)*side<0)


def propose(tape, t, products, cash, losses):
    ranks, anchors = {}, {}
    for s in SYMBOLS:
        now=tape.book(s,t)
        old=tape.book(s,t-60000,now["connection"]) if now else None
        if not anchor_ok(now,products[s]["tick_size"]) or not anchor_ok(old,products[s]["tick_size"]) or tape.broken(s,t-60000,t):
            return "history_or_quote_unobservable",None
        ranks[s]=sum(quote(now,d) for d in (1,-1))/sum(quote(old,d) for d in (1,-1))-1
        anchors[s]=now
    ranked=sorted(SYMBOLS,key=lambda s:(ranks[s],s))
    if ranks[ranked[-1]]-ranks[ranked[0]] < .0005:
        return "flat_dispersion",None
    risk=margin=0
    legs={}
    for s in SYMBOLS:
        side=1 if s in ranked[:2] else -1
        price=quote(anchors[s],side)
        book=tape.book(s,t+250,anchors[s]["connection"])
        if not anchor_ok(book,products[s]["tick_size"]) or not passive(book,side,price) or tape.broken(s,t,t+250):
            return "placement_gate",None
        value=float(products[s]["contract_value"])
        notional=3*value*price
        reserve=notional*2.01*(.001+.0003)
        leg_risk=notional*.01+reserve+.50
        if leg_risk>10:
            return "risk_veto",None
        risk+=leg_risk
        margin+=notional/5+notional*2.01*.001
        legs[s]=dict(side=side,price=price,value=value,conn=book["connection"],quantity=0,entry_open=True,
                     open=0,first=None,target=None,enabled_at=None,posted_quantity=0,exits=[],
                     gross=0.,fees=0.,drag=0.)
    if risk+losses>30 or margin>.8*cash:
        return "budget_veto",None
    return "submitted",legs


def close(l, qty, price, why, clock):
    maker=why=="passive_target"
    q=qty*l["value"]
    l["open"]-=qty
    l["gross"]+=(price-l["price"])*q*l["side"]
    l["fees"]+=q*price*(MAKER_FEE if maker else TAKER_FEE)
    l["drag"]+=q*price*(MAKER_DRAG if maker else TAKER_DRAG)
    l["exits"].append([clock,why,qty])


def replay_slot(tape, t, products, cash, losses):
    if t//3600000!=(t+660000)//3600000:
        return {"status":"funding_boundary"}
    state,legs=propose(tape,t,products,cash,losses)
    if legs is None:
        r={"status":state}
        if state=="history_or_quote_unobservable":
            r["eligible_endpoints"]={}
            for s in SYMBOLS:
                now=tape.book(s,t)
                old=tape.book(s,t-60000,now["connection"] if now else None)
                r["eligible_endpoints"][s]={
                    "current":bool(anchor_ok(now,products[s]["tick_size"])),
                    "previous":bool(anchor_ok(old,products[s]["tick_size"])),
                    "continuity":not tape.broken(s,t-60000,t)}
        return r
    orders_end=t+60000
    active=t+250
    def result(status,why=None):
        evidence={s:{"side":l["side"],"entered":l["quantity"],"open":l["open"],"exits":l["exits"]}
                  for s,l in legs.items()}
        r=dict(status=status,observed_legs=evidence,observed_entry_contracts=sum(l["quantity"] for l in legs.values()))
        if why:
            r["barrier"]=why
        if status in {"completed","partial_flattened","unfilled"}:
            for field in ("gross","fees","drag"):
                r[field]=round(sum(l[field] for l in legs.values()),8)
            r["net"]=round(r["gross"]-r["fees"]-r["drag"],8)
            r["loss_allowance_used"]=round(sum(max(0,l["fees"]+l["drag"]-l["gross"]) for l in legs.values()),8)
        return r
    cursors={s:bisect_right([row["observable"] for row in tape.trades[s]],active) for s in SYMBOLS}
    last=active
    for u in range(t+1000,t+662000,1000):
        fills=[l["first"] for l in legs.values() if l["first"] is not None]
        deadline=min(fills)+600000 if fills else t+660000
        u=min(u,deadline)
        if last==deadline:
            break
        if u>tape.end:
            return result("unresolved","end_of_sealed_tape")
        if u>=orders_end and last>=orders_end and all(l["open"]==0 for l in legs.values()):
            break
        # With no future entries in this leg, no new book is required after its final exit.
        for s,l in legs.items():
            if last>=orders_end and l["open"]==0:
                continue
            b=tape.book(s,u,l["conn"])
            if b is None or tape.broken(s,last,u):
                return result("unresolved",s+"_book_or_connection")
            side=l["side"]
            if l["enabled_at"] and last<l["enabled_at"]<=u:
                activation=tape.book(s,l["enabled_at"],l["conn"])
                if activation is None:
                    return result("unresolved",s+"_target_activation")
                if not passive(activation,-side,l["target"]):
                    l["target"]=l["enabled_at"]=None
                    l["posted_quantity"]=0
            records=tape.trades[s]
            j=cursors[s]
            while j<len(records) and records[j]["observable"]<=u:
                p=records[j]
                j+=1
                qty=float(p["contracts"])
                if not qty.is_integer() or qty<=0:
                    continue
                at=p["observable"]
                if at<orders_end and l["entry_open"] and l["quantity"]<3 and traded(p,side,l["price"],active,l["conn"]):
                    n=min(3-l["quantity"],int(qty))
                    l["quantity"]+=n
                    l["open"]+=n
                    if l["first"] is None:
                        l["first"]=at
                    l["fees"]+=n*l["value"]*l["price"]*MAKER_FEE
                    l["drag"]+=n*l["value"]*l["price"]*MAKER_DRAG
                elif (l["enabled_at"] and l["open"] and at < deadline and
                      traded(p,-side,l["target"],l["enabled_at"],l["conn"])):
                    n=min(l["open"],l["posted_quantity"],int(qty))
                    if n:
                        close(l,n,l["target"],"passive_target",at)
                        l["posted_quantity"]-=n
                    if not l["posted_quantity"]:
                        l["target"]=l["enabled_at"]=None
            cursors[s]=j
        complete=all(l["quantity"]==3 for l in legs.values())
        for s,l in legs.items():
            if not l["open"]:
                continue
            b=tape.book(s,u,l["conn"])
            side=l["side"]
            price=quote(b,side)
            # Long exits sell into the bid; shorts buy the ask.
            due=u>=deadline
            why=("stop" if (price/l["price"]-1)*side<=-.01 else
                 "partial_cleanup" if u>=orders_end and not complete else
                 "timeout" if due else None)
            if why:
                if depth(b,side)<l["open"]:
                    return result("unresolved",s+"_exit_depth")
                close(l,l["open"],price,why,u)
                if why=="stop":
                    l["entry_open"]=False
                l["enabled_at"]=l["target"]=None
                l["posted_quantity"]=0
            elif not l["enabled_at"]:
                target=quote(b,-side)
                if (target/l["price"]-1)*side>=.0015:
                    l["target"],l["enabled_at"],l["posted_quantity"]=target,u+250,l["open"]
        last=u
    if any(l["open"] for l in legs.values()):
        return result("unresolved","outstanding_inventory")
    n=sum(l["quantity"] for l in legs.values())
    return result("completed" if n==12 else "partial_flattened" if n else "unfilled")


def evaluate(root):
    tape=Tape(root)
    products=json.loads(PRODUCTS.read_bytes())["products"]
    results={}
    tape_end=tape.end
    for label,lo,hi in [("historical",tape.start,min(tape_end,FREEZE-1)),
                        ("prospective",max(tape.start,FREEZE),tape_end)]:
        tape.end=hi
        cash=136.8
        daily_loss=Counter()
        locked=False
        rows=[]
        for t in range(((lo+899999)//900000)*900000,hi+1,900000):
            trading_day=datetime.fromtimestamp(t/1000,timezone.utc).astimezone(timezone(timedelta(hours=5,minutes=30))).date().isoformat()
            row={"status":"unresolved_prior_exposure"} if locked else replay_slot(tape,t,products,cash,daily_loss[trading_day])
            if row["status"]=="unresolved":
                locked=True
            if "net" in row:
                cash+=row["net"]
                daily_loss[trading_day]+=row["loss_allowance_used"]
            rows.append(dict(time_utc=datetime.fromtimestamp(t/1000,timezone.utc).isoformat(),**row))
        results[label]=dict(candidate_clocks=len(rows),status_counts=dict(Counter(r["status"] for r in rows)),clocks=rows)
    return dict(replay_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                protocol_sha256=sha256(Path(__file__).with_name("r8-protocol.md").read_bytes()).hexdigest(),
                product_snapshot_sha256=sha256(PRODUCTS.read_bytes()).hexdigest(),sealed_chunks=tape.hashes,
                start_ms=tape.start,end_ms=tape.end,actual_exchange_fills=0,cohorts=results)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    data=evaluate(a.root)
    a.output.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n")
    for name,cohort in data["cohorts"].items():
        print(name,cohort["status_counts"])
