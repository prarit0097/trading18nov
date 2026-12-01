from csv import reader
from pathlib import Path
from zipfile import ZipFile
from decimal import Decimal as D, ROUND_FLOOR
from datetime import datetime, timezone
from itertools import product
import json

ROOT=Path(__file__).resolve().parent
A=ROOT/"public"
H=3600000
DAY=24*H
P0=D(".001")
CAPITAL=D(50000)
FEE=D(".0001")


def ts(s):
    return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp()*1000)


def iso(t):
    return datetime.fromtimestamp(t/1000,timezone.utc).isoformat()


def archive(pattern):
    for path in sorted(A.glob(pattern)):
        with ZipFile(path) as z:
            csv=reader(z.read(z.namelist()[0]).decode("ascii").splitlines())
            for r in csv:
                if r[0].isdigit():
                    yield int(r[0]), r


def bars(pattern):
    return {t:tuple(D(x) for x in row[1:6]) for t,row in archive(pattern)}


def agg(m,day,length=24):
    rows=[m[day+i*H] for i in range(length)]
    return rows[0][0],max(b[1] for b in rows),min(b[2] for b in rows),rows[-1][3],sum(b[4] for b in rows)


def documented_ticks(t, candle):
    o,h,l,c=candle[:4]
    y=[]
    if (o==h and l==c) or (o==l and h==c):
        pass
    elif c==o and o in (l,h):
        y.append((D(".5"),h if o==l else l))
    elif c in (h,l):
        y.append((D(".382"),h if c==l else l))
    elif o in (h,l):
        y.append((D(".618"),h if o==l else l))
    else:
        width=h-l
        if c>o:
            seq=(o-(o-l)*D(".75"),o-(o-l)*D(".5"),l,l+width/3,l+width*4/15,
                 h-width/3,h-width*6/15,h,h-(h-c)*D(".75"),h-(h-c)*D(".5"))
        else:
            seq=(o+(h-o)*D(".75"),o+(h-o)*D(".5"),h,h-width/3,h-width*4/15,
                 h-width*2/3,h-width*9/15,l,l+(c-l)*D(".75"),l+(c-l)*D(".5"))
        y.extend(zip((D(i)/30 for i in (2,4,6,10,12,16,18,23,25,27)),seq,strict=True))
    for f,x in [(D(0),o),*y,(D(".98"),c)]:
        yield t+round(f*H),x.quantize(P0,rounding=ROUND_FLOOR)


def timeline():
    market=bars("BTCUSDT-1h-*.zip")
    funding={t//H*H:D(row[2]) for t,row in archive("BTCUSDT-fundingRate-*.zip")}
    START,END=ts("2022-12-31T16:00"),ts("2023-11-08T16:00")
    assert all(t in market for t in range(START-4*DAY,END,H))
    hours=tuple((t,tuple(documented_ticks(t,market[t]))) for t in range(START,END,H))
    return market,funding,hours


def probe(data, *, session_hour, threshold, activation, long_fill, stop_quantity=D(1)):
    market,funding,hours=data
    realized=costs=carry=D(0)
    position=0
    basis=None
    amount=D(0)
    opened=None
    fills=[]
    valued=[]
    closed=[]
    daily_partial=None
    current_day=None
    rejected_long_attempts=0
    strict_base=0
    previous_two=0
    all_days={}
    for t,ticks in hours:
        day=((t-session_hour*H)//DAY)*DAY+session_hour*H
        for now,last in ticks:
            bid,ask=last-P0,last+P0
            event=None
            if current_day!=day:
                current_day=day
                for lag in (1,2,3):
                    d=day-lag*DAY
                    if d not in all_days:
                        all_days[d]=sum(agg(market,d)[:4])
                previous_two=all_days[day-DAY]+all_days[day-2*DAY]
                strict_base=(previous_two+all_days[day-3*DAY])*D(".95")/12
                daily_partial=[last,last,last,last]
            else:
                daily_partial[1]=max(daily_partial[1],last)
                daily_partial[2]=min(daily_partial[2],last)
                daily_partial[3]=last

            if t==now and t in funding:
                carry-=position*amount*last*funding[t]
            limit = strict_base if threshold=="completed" else (previous_two+sum(daily_partial))*D(".95")/12
            is_armed = position==1 and (
                activation=="next_tick" or
                activation=="next_hour" and t>opened//H*H or
                activation=="next_day" and day>opened//DAY*DAY+session_hour*H-(DAY if opened%DAY<session_hour*H else 0)
            )
            target=None
            if is_armed and stop_quantity>0:
                if bid < basis*D(".98"):
                    event="Stop"
                    target=bid
                elif bid > basis*D("1.05"):
                    event="Take"
                    target=basis*D("1.05") if long_fill=="limit" else bid
            if position<=0 and ask < limit:
                event="Long"
                target=limit if long_fill=="limit" else ask
            if event is None:
                continue
            # Check the prospective equity basis without emitting a negative or
            # sub-minimum long order. The test assumes the pictured one-unit floor.
            if event=="Long":
                realized_change=position*amount*(target-basis) if position else D(0)
                closing_fee=amount*target*FEE if position else D(0)
                equity=CAPITAL+realized+realized_change-costs-closing_fee+carry
                candidate_amount=(equity/target).quantize(D(".001"),rounding=ROUND_FLOOR)
                if candidate_amount < 1:
                    rejected_long_attempts+=1
                    continue
            if position:
                close_lot=position*amount*(target-basis)
                realized+=close_lot
                costs+=amount*target*FEE
                fills.append({"time":now,"utc":iso(now),"action":"close","source":event,
                              "cur_position":position,"size":amount,"price":target,"gross":close_lot})
                closed.append(close_lot)
            pos_next=1 if event=="Long" else -1
            if pos_next>0:
                amount=candidate_amount
            else:
                amount=stop_quantity
            costs+=amount*target*FEE
            position,basis,opened=pos_next,target,now
            fills.append({"time":now,"utc":iso(now),"action":"open","source":event,
                          "cur_position":position,"size":amount,"price":target,
                          "indicator_limit":limit})
        if (t+H-session_hour*H)%DAY==0:
            valued.append({"time":t+H,"q":position*amount,"active_basis":basis,
                           "equity":CAPITAL+realized-costs+carry+(position*amount*(ticks[-1][1]-basis) if position else 0)})
    snap=next(x for t,tks in hours for tm,x in tks[:1] if tm==ts("2023-11-07T16:00"))
    return {"realized_price_pnl":realized,"fees":costs,"funding":carry,
            "fill_count":len(fills),"closed_lots":len(closed),"terminal_qty":position*amount,
            "terminal_price":basis,"final_pos_mark_at_chart_account_anchor":position*amount*(snap-basis) if position else 0,
            "terminal_intrinsic_margin":amount*basis/10 if basis is not None else 0,
            "rejected_long_attempts_below_picture_template_minimum":rejected_long_attempts,
            "fills":fills,"daily_diagnostic_snapshots":valued}


def main():
    data=timeline()
    diagnostics={}
    for h,s,a,fill in product((0,16),("completed","rolling"),
                             ("next_tick","next_hour","next_day"),("limit","quote")):
        key=f"{h}utc_{s}_{a}_{fill}"
        diag=probe(data,session_hour=h,threshold=s,activation=a,long_fill=fill)
        diagnostics[key]=diag
        print(key,diag["fill_count"],str(diag["terminal_qty"]),str(diag["terminal_price"]),
              str(diag["realized_price_pnl"]),flush=True)
    for h in (0,16):
        diagnostics[f"literal_zero_{h}utc"] = probe(data,session_hour=h,threshold="completed",
            activation="next_tick",long_fill="limit",stop_quantity=D(0))
    out=ROOT/"r91-native-sensitivity-4650.json"
    out.write_bytes((json.dumps(diagnostics,separators=(",",":"),default=str)+"\n").encode())


if __name__=="__main__":
    main()
