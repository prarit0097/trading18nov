"""Frozen synthetic clock and confirmation checks for the public L1 sensitivity."""
import unittest

from executable_heartbeat import AGE, US, last_use


def event(r,e,p,b="100",bs=3,a="101",az=3):
    return (r,e,p,True,b,bs,a,az)


class Eligibility(unittest.TestCase):
    def setUp(self):
        self.r=100*US
        self.e=self.r-7*US
        self.p=self.r-US//4
        self.end=self.r+15*US
        self.frame=event(self.r,self.e,self.p)

    def test_newer_unchanged_publication_proves_only_until_prior_becomes_stale(self):
        t=self.r-US
        old=event(t,self.e,t-US//4)
        _,prior=last_use(old,None,0,0,self.end)
        until,_=last_use(self.frame,prior,self.e,old[2],self.end)
        self.assertEqual(until,old[2]+AGE)
        self.assertLess(last_use(self.frame,None,self.e,old[2],self.end)[0],self.r)
        changed=event(self.r,self.e,self.p,bs=4)
        self.assertLess(last_use(changed,prior,self.e,old[2],self.end)[0],self.r)

    def test_future_regression_limit_and_disconnection(self):
        for row,last_e,last_p in [
            (event(self.r,self.r,self.r+1),0,0),
            (event(self.r,self.r-16*US,self.p),0,0),
            (self.frame,self.e+1,0),(self.frame,0,self.p),
            (event(self.r,self.e,self.r-AGE-1),0,0),
            (event(self.r,self.e,self.p,az=2),0,0)]:
            with self.subTest(row=row):
                self.assertLess(last_use(row,None,last_e,last_p,self.end)[0],self.r)
        fresh=event(self.r,self.r-US,self.p)
        self.assertEqual(last_use(fresh,None,0,0,self.r+1)[0],self.r+1)

    def test_older_confirmations_must_be_fresh_at_decision(self):
        old=event(self.r-AGE-1,self.e,self.r-AGE-2)
        _,prior=last_use(old,None,0,0,self.end)
        self.assertLess(last_use(self.frame,prior,self.e,old[2],self.end)[0],self.r)


if __name__=="__main__":
    unittest.main()
