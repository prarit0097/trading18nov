"""Reproduce packet timing from integer wire units and test reject conditions."""
from fractions import Fraction as F
import json
import struct
import unittest

from observer_clock import EPOCH, OUTPUT, UNIT, classify, summary


class ClockTests(unittest.TestCase):
    def test_observed_packets_independently(self):
        saved=json.loads(OUTPUT.read_bytes())
        for triplet in saved["rounds"]:
            for row in triplet:
                actual=classify(row)
                if "reply" not in row:
                    self.assertEqual(actual["state"],row["error"])
                    continue
                wire=bytes.fromhex(row["reply"])
                t1,t2,t3=[F(int.from_bytes(wire[k:k+8],"big"),UNIT)-EPOCH for k in (24,32,40)]
                t4=F.from_float(row["received"])
                outward=t2-t1
                inward=t4-t3
                self.assertAlmostEqual(float(1000*(outward-inward)/2),actual["offset_ms"],delta=.001)
                self.assertAlmostEqual(float(1000*(outward+inward)),actual["delay_ms"],delta=.001)
                self.assertLessEqual(actual["lower_ms"],actual["offset_ms"])
                self.assertLessEqual(actual["offset_ms"],actual["upper_ms"])
        self.assertEqual(summary(saved["rounds"]),saved["results"])

    def test_wrong_origin_and_unsynchronized_server(self):
        raw=bytearray(48)
        raw[0]=36
        raw[1]=1
        for pos in (24,32,40): raw[pos:pos+8]=struct.pack("!II",EPOCH+100,0)
        row=dict(reply=raw.hex(),origin="0"*16,received=100.1,elapsed=.1)
        self.assertEqual(classify(row)["state"],"timestamp_mismatch")
        raw[0]|=192
        self.assertEqual(classify(dict(row,reply=raw.hex()))["state"],"server_unsynchronized_or_rejected")
