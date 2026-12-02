"""Signed IOC settlement fixtures with the same owned-fill and wallet checks as the passive pilot."""
import asyncio
from unittest import TestCase, main

from pilot_settlement import evidence, leg_report
from pilot_settlement_checks import SettlementChecks


class IOCSettlement(TestCase):
    def setUp(self):
        fx=SettlementChecks(methodName="test_verified_losing_trade")
        fx.setUp()
        fx.trade()
        self.case=fx
        sym="BTCUSD"
        side="sell"
        fx.b["terms"][sym].update(side=side,stop="50500",target="49000")
        fx.b["quotes"][sym]["side"]=side
        for cmd,order,fill in zip(fx.b["commands"],fx.fx.closed,fx.fx.fills):
            role=side if cmd["kind"]=="entry" else "buy"
            cmd["side"]=order["side"]=fill["side"]=role
            fx.attempts[cmd["id"]]["side"]=role
        entry,exit_fill=fx.fx.fills
        entry.update(role="taker")
        entry["meta_data"]["new_position"]["size"]=-3
        exit_fill["price"]="49800"
        fx.attempts[fx.b["commands"][0]["id"]].update(time_in_force="ioc",post_only=False,limit_price="50000")
        fx.fx.closed[0].update(time_in_force="ioc",post_only=False,bracket_stop_loss_price="50500",
            bracket_take_profit_price="49000",meta_data={"bracket_stop_trigger_method":"mark_price"})

    def settle(self):
        f=self.case
        snapshot=asyncio.run(evidence(f.fx.call,f.b))
        return leg_report("BTCUSD",f.b,f.attempts,f.children,snapshot,ioc=True)

    def test_profitable_short_includes_fees_and_funding(self):
        self.assertEqual(self.settle()["net_usd"],"0.560")

    def test_short_fill_below_floor_and_wrong_role(self):
        f=self.case.fx.fills[0]
        f["price"]="49999"
        with self.assertRaises(ValueError):self.settle()
        f.update(price="50000",role="maker")
        with self.assertRaises(ValueError):self.settle()

    def test_mismatched_bracket(self):
        self.case.fx.closed[0]["bracket_take_profit_price"]="49002"
        with self.assertRaises(ValueError):self.settle()


if __name__=="__main__":
    main()
