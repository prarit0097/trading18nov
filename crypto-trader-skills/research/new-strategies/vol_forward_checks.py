"""Offline synthetic control cases and independent crossed-book arithmetic."""
from copy import deepcopy
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR
from itertools import product
import json
import unittest
from urllib.parse import urlencode

from abstention_checks import phase
import vol_forward as study

C = study.control
T = study.START
SYMS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")
Q = dict(zip(SYMS, map(D, (".003", ".03", "3", "3"))))
P = dict(zip(SYMS, (60000, 1700, 70, .94)))
PRODUCTS = json.loads(C.original.PRODUCTS.read_bytes())["products"]


def decision(t=T, mode="mixed", finished=None):
    values = {}
    for s in C.residual.STREAMS:
        url = C.residual.BASE + "/history/candles?" + urlencode(
            dict(symbol=s, resolution="5m", start=t-3900, end=t-1))
        bars = []
        if s in SYMS:
            move = 0 if mode == "flat" else (1 if s in ("BTCUSD","SOLUSD") else -1)
            for j in range(13):
                p = P[s] * (1 + move * j * .004)
                bars.append(dict(time=t-3900+300*j, open=p, high=p, low=p, close=p, volume=3))
        values[s] = dict(url=url, bars=bars, requested=t+1, received=t+2, body_sha256="b"*64)
    return dict(status="missing_history", finished=t+3 if finished is None else finished,
                errors={}, receipts=values)


def pack(row, when=None):
    return C.wrapper(C.encoded(row), when)


def envelope(t=T, dec=None, entry=None, exit_=None):
    a = phase(t+30) if entry is None else entry
    b = phase(t+630, prices={s:v*(1.01 if s in ("ETHUSD","SOLUSD") else .99)
                             for s,v in P.items()}) if exit_ is None else exit_
    return dict(t=t, decision=pack(dec if dec is not None else decision(t)),
                entry=pack(a,a["at"]), exit=pack(b,b["at"]))


def replay(row):
    return study.attach(row["t"],row,row["t"]+640,PRODUCTS)


def source_data(rows, cutoff):
    return dict(schema=1, registration=C.residual.filehash(study.REG),
                abstention_spec=C.CONTROL_REG, residual_spec=C.RESIDUAL_REG,
                cutoff=cutoff, rows=rows)


def independent(row):
    a,b = [json.loads(row[key]["raw"])["packets"] for key in ("entry","exit")]
    answer = {}
    for signs in product("LS", repeat=4):
        gross = turnover = margin = risk = D(0)
        for s,z in zip(C.original.SYMBOLS,signs):
            long = z == "L"
            entry = D(str(a[s]["ask" if long else "bid"]))
            exit_ = D(str(b[s]["bid" if long else "ask"]))
            tick = D(PRODUCTS[s]["tick_size"])
            stop = entry * (D(".99") if long else D("1.01"))
            take = entry * (D("1.02") if long else D(".98"))
            stop = (stop/tick).to_integral_value(rounding=ROUND_FLOOR if long else ROUND_CEILING)*tick
            take = (take/tick).to_integral_value(rounding=ROUND_CEILING if long else ROUND_FLOOR)*tick
            lifetime = (entry + max(stop,take))*Q[s]
            fees = lifetime * max(D(".001"),D(PRODUCTS[s]["taker_commission_rate"])*D("1.18")+D(".0001"))
            leg_risk = abs(entry-stop)*Q[s]+fees+lifetime*D(".0003")+D(".50")
            if leg_risk > 10:
                break
            risk += leg_risk
            margin += entry*Q[s]/5+fees
            turnover += (entry+exit_)*Q[s]
            gross += (exit_-entry)*Q[s]*(1 if long else -1)
        else:
            if risk<=30 and margin<=D("136.80")*D(".8"):
                answer["".join(signs)] = (gross-turnover*D(".00089"),gross-turnover*D(".001335"))
    return answer


class ForwardChecks(unittest.TestCase):
    def test_gate_matches_historical_measurement_and_native_opens(self):
        for mode,state in (("flat","declined"),("mixed","selected")):
            row=decision(mode=mode)
            actual=study.feature(T,row)
            raw={s:{b["time"]:(D(str(b["open"])),b["volume"]) for b in row["receipts"][s]["bars"]} for s in SYMS}
            hist=study.vol_budget.observation(T,raw,Q)
            self.assertEqual(actual["state"],state)
            self.assertEqual(D(actual["trailing_net"]),hist["trailing_six_net"])
            self.assertEqual(actual["directions"],dict(zip(SYMS,(0,0,0,0) if mode=="flat" else (1,-1,1,-1))))

    def test_earliest_of_four_requests_and_equality_disallowed(self):
        for finish,joined in ((T+29.99,"ordered"),(T+30,"decision_not_before_entry")):
            a=phase(T+30)
            for q in list(a["packets"].values())[1:]:
                q["requested"]+=.1
            r=replay(envelope(dec=decision(finished=finish),entry=a))
            self.assertEqual(r["earliest_entry_request"],T+30)
            self.assertEqual(r["join"],joined)
            self.assertEqual("models" in r,joined=="ordered")

    def test_all_sixteen_crossed_side_economics_and_control(self):
        row=envelope()
        matches=independent(row)
        r=replay(row)
        self.assertEqual(len(matches),r["feasible_directions"])
        self.assertEqual(len(matches),16)
        actual=r["models"]
        self.assertEqual(D(actual["hindsight"]["net"]),max(n for n,_ in matches.values()))
        self.assertEqual(D(actual["hindsight"]["stress"]),max(n for _,n in matches.values()))
        for key in ("last_direction","always_long"):
            model=actual[key]
            self.assertEqual((D(model["net"]),D(model["stress"])),matches[model["direction"]])
        self.assertNotEqual(actual["last_direction"]["direction"],actual["hindsight"]["direction"])

    def test_margin_veto_and_flat_history_are_separate(self):
        row=envelope(entry=phase(T+30,prices=dict(P,BTCUSD=1_000_000)),dec=decision(mode="flat"))
        self.assertEqual(independent(row),{})
        r=replay(row)
        self.assertEqual(r["feasible_directions"],0)
        self.assertEqual({k:v["state"] for k,v in r["models"].items()},dict(
            hindsight="no_feasible_direction",last_direction="flat_previous_move",always_long="risk_veto"))

    def test_missing_or_inactive_native_trade_has_no_replacement(self):
        for mut,reason in (("missing","missing_trade_bars"),("zero","insufficient_trade_volume"),("two","insufficient_trade_volume")):
            dec=decision()
            bars=dec["receipts"]["SOLUSD"]["bars"]
            if mut=="missing": bars.pop(1)
            else: bars[5]["volume"]=0 if mut=="zero" else 2
            r=replay(envelope(dec=dec))
            self.assertEqual(r["source"],dict(state="unknown",reason=reason))
            self.assertNotIn("models",r)

    def test_bad_clock_symbol_digest_or_claim_fails(self):
        for how in ("series","row_hash","future_bar","duplicate","source_after_deadline","status","quotes"):
            dec=decision()
            if how=="series": dec["receipts"]["SOLUSD"]["url"]=dec["receipts"]["XRPUSD"]["url"]
            if how=="future_bar": dec["receipts"]["SOLUSD"]["bars"][-1]["time"]=T
            if how=="duplicate": dec["receipts"]["SOLUSD"]["bars"][2]["time"]=T-3900
            if how=="source_after_deadline": dec["finished"]=T+31
            if how=="status": dec["status"]="signal"
            x=envelope(dec=dec)
            if how=="row_hash":x["decision"]["sha256"]="0"*64
            if how=="quotes":
                a=phase(T+30)
                a["packets"]["ETHUSD"]["symbol"]="SOLUSD"
                x["entry"]=pack(a,a["at"])
            with self.subTest(how=how), self.assertRaises(ValueError):replay(x)

    def test_incomplete_and_late_quotes_keep_gate_known(self):
        a=phase(T+30)
        a["packets"].pop("ETHUSD");a["valid"].remove("ETHUSD");a["errors"]["ETHUSD"]="transport"
        r=replay(envelope(entry=a))
        self.assertEqual((r["source"]["state"],r["join"]),("selected","entry_requests_unknown"))
        self.assertNotIn("models",r)
        x=envelope();x["exit"]=None
        r=replay(x)
        self.assertEqual((r["join"],r["phase_exit"]["state"]),("ordered","missing_receipt"))
        self.assertNotIn("models",r)

    def test_asof_complete_prefix_and_separate_denominators(self):
        grid,reg=study.enroll()
        cut=grid[1]+640
        x=[envelope(grid[0]),envelope(grid[1],dec=decision(grid[1],mode="flat"))]
        data=source_data(x,cut)
        r=study.evaluate(data,now=cut)
        self.assertEqual((r["elapsed"],r["pending"]),(2,127))
        for k in ("selected","declined"):
            self.assertEqual(r["cohorts"][k]["source_clocks"],1)
        flat=r["cohorts"]["declined"]["models"]["last_direction"]
        self.assertEqual(flat["observed"],0)
        self.assertIsNone(flat["net"])
        for invalid in (dict(data,rows=x[1:]),dict(data,rows=x[::-1]),dict(data,registration="0"*64),
                        dict(data,cutoff=cut+1),dict(data,cutoff=reg-1,rows=[])):
            with self.assertRaises(ValueError):study.evaluate(invalid,now=cut)
        early=envelope()
        with self.assertRaises(ValueError): study.evaluate(source_data([early],T+30),now=T+30)


if __name__=="__main__":
    unittest.main()

