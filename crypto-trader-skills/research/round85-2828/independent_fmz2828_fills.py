"""Independently price the archived strategy exits on a declared hourly path."""
import json
from decimal import Decimal as D, ROUND_HALF_UP, ROUND_DOWN, ROUND_FLOOR, ROUND_CEILING
from replay_fmz2828_r85 import ROOT, HOUR, DAY, data, dt, market_inputs

PCT = D("0.0018")


def tick(price, grid):
    return price.quantize(grid, rounding=ROUND_HALF_UP)


def first_touch(hours, sign, fixed, activate, offset, ordering):
    fixed = sign * fixed
    activate = sign * activate
    trailing = None
    fired = None
    for tb, oo, hi, lo, close, _ in hours:
        if ordering == "nearest_extreme":
            high_first = abs(hi - oo) < abs(oo - lo)
        else:
            high_first = ordering == "always_high_first"
        o, a, b, c = (sign * q for q in ((oo, hi, lo, close) if high_first else (oo, lo, hi, close)))
        for seq, price in enumerate((o, a, b, c)):
            limit = fixed if trailing is None else max(fixed, trailing)
            if price <= limit:
                return tb, seq, sign * (price if seq == 0 else limit), (fired or None), ("trail" if trailing is not None and trailing > fixed else "fixed")
            if price >= activate or trailing is not None:
                fired = fired or tb
                proposed = price - offset
                trailing = proposed if trailing is None else max(trailing, proposed)
    raise ValueError("no complete stop-based close found")


def main():
    w = json.loads((ROOT / "fmz-2828-operator-model.json").read_text())
    result = {}
    for market, market_result in w.items():
        report = market_result["runs"][4]
        assert report["case"] == ["0.18", 3, 45, True]
        feed, manifest = data(market)
        chart, groups = market_inputs(feed, 45)
        grid = D("0.1") if market == "BTCUSDT" else D("0.01")
        series = []
        capital, cash = D(50000), D(47500)
        net = D(0)
        for lot in report["result"]["trades"]:
            p = lot["entryBarIndex"] - 1
            lv = {k: D(str(v[p])) for k,v in report["plots"].items()}
            expected_qty = (cash / D(str(chart[p]["close"]))).quantize(D("0.001"), rounding=ROUND_DOWN)
            assert abs(expected_qty) == abs(D(str(lot["qty"])))
            assert lv["Diag Ref"] == capital and lv["Diag Cash"] == cash
            sign = 1 if lot["qty"] > 0 else -1
            if sign == 1:
                assert lv["Diag RSI"] >= 60 and lv["Diag ROC"] <= -1
            else:
                assert lv["Diag RSI"] <= 40 and lv["Diag ROC"] >= 1
            t = lot["entryTime"]
            x = lot["exitTime"]
            hours = [r for r in feed if t <= r[0] < x + DAY]
            assert [r[0] for r in hours] == list(range(t, x + DAY, HOUR))
            raw_entry = hours[0][1]
            ep = raw_entry + sign * 3 * grid
            assert abs(ep-D(str(lot["entryPrice"]))) < D("0.0000001")
            native_exit = D(str(lot["exitPrice"]))
            matches = []
            for policy in ("nearest_extreme","always_high_first","always_low_first"):
                hx, seq, price, trig, reason = first_touch(hours, sign, lv["Diag SL"], lv["Diag Trail Trigger"], lv["Diag Trail Offset"]*grid,policy)
                rounding = (ROUND_FLOOR if sign == 1 else ROUND_CEILING) if reason == "trail" else ROUND_HALF_UP
                adjusted = price.quantize(grid,rounding=rounding) - sign*3*grid
                matches.append({"route":policy,"bar":dt(hx),"hour":hx,"tick_stage":seq,"unrounded_price":str(price),"filled_price":str(adjusted),
                                "trailing_activated_at_hour":None if trig is None else dt(trig),"reason":reason,
                                "matches_runtime":abs(adjusted-native_exit)<D("0.000001") and hx//DAY*DAY==x})
            gross = (native_exit-D(str(lot["entryPrice"]))) * D(str(lot["qty"]))
            fees = (native_exit+D(str(lot["entryPrice"]))) * abs(D(str(lot["qty"]))) * PCT
            net += gross-fees
            assert abs(gross-fees-D(str(lot["profit"]))) < D("0.0000001")
            assert all(item["matches_runtime"] for item in matches)
            series.append({"entry_utc":dt(t),"closed_parent_bar_utc":dt(x),"qty":lot["qty"],"entry_price":str(ep),"native_exit_price":str(native_exit),"gross":str(gross),"fees":str(fees),"after_fees":str(gross-fees),"hourly_checks":matches})
            steps = int((D(50000) + net - capital) / D(400))
            capital += steps * D(400)
            cash += steps * D(200)
        result[market] = series
        for leg in series:
            print(market,leg["entry_utc"],leg["closed_parent_bar_utc"],leg["native_exit_price"],[(m["route"],m["bar"],m["filled_price"],m["matches_runtime"]) for m in leg["hourly_checks"]])
    (ROOT / "fmz-2828-independent-fills.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")

if __name__=="__main__":
    main()
