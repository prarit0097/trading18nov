"""Check cutoff, quote ordering, freshness boundaries and the sealed signal case."""
from bisect import bisect_left
from decimal import Decimal as D
import json
from types import SimpleNamespace
import unittest

from book_transport_audit import DECEMBER_3, candidate_run
from book_wait import ROOT, SYMBOLS, top
from passive_print_audit import Archive


def tape(records):
    return SimpleNamespace(book_times={"BTCUSD":[r[0] for r in records]},
                           books={"BTCUSD":records},coverage=lambda *args:[])


class WaitChecks(unittest.TestCase):
    def test_publication_wait_does_not_select_a_previous_price(self):
        previous = (10_000_000,9_990_000,10_000_000,True,"100",3,"101",3)
        latest = (10_010_000,10_000_000,10_070_000,True,"102",3,"103",3)
        quotes=tape([previous,latest])
        self.assertEqual(top(quotes,"BTCUSD",10_010_500,100000)[1],"ambiguous_local_order")
        self.assertEqual(top(quotes,"BTCUSD",10_045_000,100000)[1],"timestamp_order")
        self.assertEqual(top(quotes,"BTCUSD",10_070_000,0)[1],"timestamp_order")
        self.assertEqual(top(quotes,"BTCUSD",10_070_000,100000)[0]["bid"],"102")
        self.assertEqual(top(quotes,"BTCUSD",13_000_001,100000)[1],"stale_or_flagged")

    def test_signal_fails_on_each_tick_using_raw_book_ages(self):
        report=json.loads((ROOT/"book_wait_results.json").read_bytes())
        signal, = [r for r in report["replication"]["rows"] if r.get("direction")]
        self.assertEqual(signal["utc"],"2026-12-03T01:40:00+00:00")
        archive=Archive(candidate_run(DECEMBER_3,signal["slot"]))
        for delta in range(0,2000001,100000):
            instant=signal["clock_us"]+delta
            passing=[]
            for symbol in SYMBOLS:
                times=archive.book_times[symbol]
                end=instant//1000*1000
                ix=bisect_left(times,end)
                if not ix or ix<len(times) and times[ix]==end or ix>1 and times[ix-2]==times[ix-1]:
                    continue
                recv,update,pub,fresh,bid,bs,ask,az=archive.books[symbol][ix-1]
                if (fresh and instant-3_000_000<=update<=pub<=instant and
                    instant-3_000_000<=recv<instant and pub-recv<=100000 and
                    min(D(bs),D(az))>=3 and 0<D(bid)<D(ask) and
                    not archive.coverage(symbol,"ob_l1",instant-3_000_000,instant)):
                    passing.append(symbol)
            self.assertLess(len(passing),4)
        self.assertIsNone(signal["bounded_clock_difference"]["first_delay_ms"])


if __name__=="__main__":
    unittest.main()
