"""Guard the independent market coverage audit and incomplete run boundary."""
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from r8_successor import audit, digest, verify_freeze, utc


class SuccessorChecks(unittest.TestCase):
    def test_frozen_prior_unresolved(self):
        old=verify_freeze()
        self.assertEqual(old["cohorts"]["prospective"]["clocks"][-1]["observed_entry_contracts"],0)

    def test_hash_sequence_and_exchange_age(self):
        t=1796244300000
        rows=[]
        for when in (t-60000,t):
            for s in ("BTCUSD","ETHUSD","SOLUSD","XRPUSD"):
                received=when-50
                stale=when==t and s=="BTCUSD"
                rows.append(dict(symbol=s,kind="book",received_ms=received,bid="100",ask="101",bid_contracts="3",
                                 ask_contracts="3",fresh=True,exchange_us=1000*(when-(4000 if stale else 100)),
                                 publish_us=received*1000,connection=1,observation_seq=len(rows)+1))
        rows.append(dict(kind="control",event="subscribed",received_ms=t+250,connection=1,observation_seq=9))
        content=b"\n".join(json.dumps(r).encode() for r in rows)
        raw=gzip.compress(content,mtime=0)
        with TemporaryDirectory() as tmp:
            path=Path(tmp)
            (path/"a.gz").write_bytes(raw)
            manifest=dict(start_ms=t-61000,nominal_end_ms=t+4000,chunks=[dict(file="a.gz",rows=9,
                          sha256=digest(raw),uncompressed_sha256=digest(content))])
            evidence=audit(path,manifest)
            slot=evidence["endpoint_audit"][utc(t)]
            self.assertFalse(slot["full_four_history"])
            self.assertEqual(len(slot["midpoint_returns_bp"]),3)
            self.assertEqual(slot["endpoints"]["BTCUSD"]["decision"]["last_raw_exchange_age_ms"],4000)
            manifest["chunks"][0]["uncompressed_sha256"]="wrong"
            with self.assertRaises(ValueError):audit(path,manifest)


if __name__=="__main__":
    unittest.main()
