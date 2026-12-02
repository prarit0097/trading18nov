"""A quiet stream, an old quote or a clock tie cannot manufacture a market match."""
import unittest
from liquidation_joint import SYMS, bybit_observations, index_delta, quote_asof


def book(t,seq=1):
    return dict(kind="book",symbol="BTCUSD",received_ms=t,exchange_us=t*1000,publish_us=t*1000,
                connection=1,observation_seq=seq,bid="60000",ask="60001",bid_contracts="5",ask_contracts="3",fresh=True)


def control(t,event,seq=2):
    return dict(kind="control",received_ms=t,event=event,observation_seq=seq,connection=1)


class JoinChecks(unittest.TestCase):
    def test_freshness_ambiguity_and_disconnect(self):
        q=book(10000)
        idx=index_delta([q,control(12000,"connection_end"),control(16000,"connection_open",3)])
        self.assertIsNone(quote_asof(idx,"BTCUSD",11000)["reason"])
        self.assertEqual(quote_asof(idx,"BTCUSD",10000)["reason"],"cross_process_receipt_order_ambiguous")
        self.assertEqual(quote_asof(idx,"BTCUSD",12500)["reason"],"delta_connection_or_book_gap")
        self.assertEqual(quote_asof(idx,"BTCUSD",17000)["reason"],"outside_sealed_delta_receipts")
        idx=index_delta([dict(q,exchange_us=3000*1000),control(12000,"subscribed")])
        self.assertEqual(quote_asof(idx,"BTCUSD",11000)["reason"],"stale_or_future_delta_quote")

    def test_silence_ends_at_last_acknowledged_liveness(self):
        sub=dict(control(10000,"subscribed"),raw={"success":True},topics=["allLiquidation."+s+"T" for s in SYMS])
        pong=dict(control(10500,"pong"),raw={"success":True,"ret_msg":"pong"})
        end=dict(control(32500,"connection_end"),reason="socket_closed")
        events,spans,gaps,_=bybit_observations([sub,pong,end])
        self.assertEqual(events,[])
        self.assertEqual(spans,[[1,10000,10500]])
        self.assertEqual(gaps[0]["last_liveness_ms"],10500)


if __name__=="__main__":
    unittest.main()
