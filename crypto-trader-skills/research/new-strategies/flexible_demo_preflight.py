"""Read-only arithmetic for a sealed flexible four-market demo proposal."""
from decimal import Decimal as D
from hashlib import sha256
from math import isfinite

from basket_replay import DRAG, levels, reserve
from ioc_pilot import price_cap
from pilot_lifecycle import require
from roster_books import FIVE, blob, fee


def decimal(raw):
    value=D(str(raw))
    require(value.is_finite(),"Nonfinite private or public value")
    return value


def checked_preflight(proposal, expected_sha256, private, now):
    """Match a previously verified proposal to an injected authenticated snapshot."""
    require(isfinite(now) and sha256(blob(proposal)).hexdigest()==expected_sha256,
            "Changed or unverified public proposal")
    roster=tuple(proposal["roster"])
    sides=proposal["sides"]
    require(len(roster)==4 and len(set(roster))==4 and set(roster)<=set(FIVE)
            and set(roster)==set(sides)==set(proposal["legs"]),
            "Four original distinct native markets required")
    require(proposal["contracts"]==3 and type(proposal["contracts"]) is int
            and all(type(side) is int and side in (-1,1) for side in sides.values()),
            "Expected three contracts in every original direction")
    require(proposal["witnessed"] is True and proposal["sealed"]<proposal["slot"]<=now
            and 0<=now-proposal["native_asof"]<=3 and now<proposal["deadline"],
            "Unwitnessed, stale or expired public decision")
    require(private["environment"]=="india_testnet" and private["complete"] is True
            and private["daily_postings_linked"] is True and private["flat_and_order_free"] is True
            and not private["foreign_activity"] and 0<=now-private["asof"]<=3,
            "Authenticated account state is unavailable or occupied")
    cash, used=map(decimal,(private["available"],private["daily_loss"]))
    require(cash>0 and 0<=used<30,"Invalid available margin or daily loss")

    portfolio=[]
    prices={}
    public_products={}
    rooms={}
    brackets={}
    for symbol in roster:
        leg=proposal["legs"][symbol]
        actual=private["markets"][symbol]
        meta=leg["product"]
        require(type(meta["id"]) is int and type(actual["product_id"]) is int
                and meta["id"]>0 and meta["id"]==actual["product_id"]
                and decimal(meta["tick_size"])==decimal(actual["tick"])
                and decimal(meta["contract_value"])==decimal(actual["contract_value"])
                and decimal(meta["taker_commission_rate"])==decimal(actual["taker_fee"])
                and actual["operational"] is True and actual["linear_usd"] is True,
                "Public and private product terms differ")
        leverage=actual["leverage"]
        require(type(leverage) is int and leverage in (1,2,5)
                and decimal(meta["initial_margin_scaling_factor"])==0
                and decimal(meta["initial_margin"])<=D(100)/leverage,
                "Unverified or unsupported leverage")
        require(all(0<=now-actual[k]<=3 for k in ("exchange_at","received_at","mark_at"))
                and actual["exchange_at"]<=actual["received_at"],"Stale private quotes")
        bid,ask,mark,tick=map(decimal,(actual["bid"],actual["ask"],actual["mark"],actual["tick"]))
        require(0<bid<ask and (ask-bid)/bid<=D(".003") and tick>0
                and min(decimal(actual["bid_size"]),decimal(actual["ask_size"]))>=3,
                "Private spread or depth veto")
        side=sides[symbol]
        limit=decimal(leg["limit"])
        fresh=price_cap(side,bid,ask,tick)
        require(limit%tick==0 and (ask<=limit<=fresh if side==1 else fresh<=limit<=bid),
                "The original price limit is no longer marketable")
        pairs=leg["native_pairs"]
        marks=leg["native_marks"]
        require(pairs and marks and all(decimal(b)>0 and decimal(a)>decimal(b) for b,a in pairs)
                and all(decimal(a)<=limit if side==1 else decimal(b)>=limit for b,a in pairs),
                "Original price cannot execute on every native quote")
        stop,target=levels(limit,tick,side)
        low,high=sorted((stop,target))
        require(low>0 and low<mark<high and all(low<decimal(x)<high for x in marks),
                "A current or native mark crosses protection")
        quantity=decimal(meta["contract_value"])*3
        forecasts=list(map(decimal,leg["projected_exits"]))
        require(quantity>0 and forecasts and min(forecasts)>0,"Invalid projections or quantity")
        rooms[symbol]=min(quantity*(side*(target_px-limit)-(target_px+limit)*(fee(meta)+DRAG)*D("1.5"))
                          for target_px in forecasts)
        brackets[symbol]=dict(stop=str(stop),target=str(target))
        prices[symbol]=limit
        public_products[symbol]=meta
        portfolio.append(dict(symbol=symbol,quantity=str(quantity),leverage=leverage))

    require(len({m["id"] for m in public_products.values()})==4 and sum(rooms.values())>0
            and sum(room>0 for room in rooms.values())>=2,
            "Distinct products and positive aggregate stressed room required")
    risk=reserve(portfolio,prices,sides,public_products,cash,used)
    require(risk is not None,"Current risk or margin exceeds agreed limits")
    return dict(status="verified_preview_only",scope_sha256=expected_sha256,slot=proposal["slot"],
                roster=roster,price_caps={s:str(v) for s,v in prices.items()},brackets=brackets,
                planned=risk,stressed_room=str(sum(rooms.values())),orders=0)
