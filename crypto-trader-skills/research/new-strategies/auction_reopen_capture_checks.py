"""Offline auction capture tests. Never instantiate a network client."""
from unittest import TestCase, main
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import json
from io import BytesIO
import subprocess
import time
from contextlib import ExitStack
from concurrent.futures import Future
from auction_reopen_capture import plan, stamps, NS, FIRST, PRIORITY, PIN, ROOT, capture, watch, catalog, SYMBOLS, PRODUCTS_URL


def sample(t):
    return dict(version=1,protocol_sha256=PIN, symbol='BTC-USD', event_id='fixture',
                grid_utc_s=t,receipt_utc_ns=[t*NS+20_000_000,t*NS+30_000_000],
                observed_monotonic_ns=133*NS, T=t+1,D=t+119,E=t+121,X=t+721,
                clock_sha256='0'*64,poll_sha256='1'*64)


class Capture(TestCase):
    def test_schedule_and_anchor(self):
        h=sample(FIRST)
        p=plan(h);self.assertEqual(p['probes'],[h['D'],*range(h['E'],h['X']+1,60)])
        low,high=stamps(h,h['D'])
        self.assertLess(low,high)
        self.assertLessEqual(low,133*NS+119*NS-30_000_000)
        self.assertGreaterEqual(high,133*NS+119*NS-20_000_000)
        self.assertLess(high+250_000_000,stamps(h,h['E'])[0])
        for k in ('T','D','E','X'):
            with self.subTest(k=k),self.assertRaises(ValueError):plan(h|{k:h[k]+1})
    def test_registered_priority_allows_only_disjoint_windows(self):
        lo,hi=PRIORITY
        a=sample(lo//30*30-60)
        self.assertTrue(plan(a)['priority_conflict'])
        b=sample(((hi+30)//30)*30)
        self.assertFalse(plan(b)['priority_conflict'])
        self.assertFalse(plan(sample(FIRST))['priority_conflict'])
    def test_public_socket_synthetic_events(self):
        subprocess.run(['node',str(ROOT/'auction_reopen_socket.mjs'),'--self-test'],check=True)

    def test_wire_integrity_and_post_cut_watermarks_without_network(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp);now=time.monotonic_ns()
            (folder/'registration.json').write_text(json.dumps(dict(event_id='fixture',reference=[time.time_ns(),now],
                stop_monotonic_ns=str(now+900_000_000),start_by_monotonic_ns=str(now+850_000_000))))
            subprocess.run(['node',str(ROOT/'auction_reopen_socket.mjs'),'--fixture',tmp],check=True)
            raw=(folder/'wire.jsonl').read_bytes()
            rows=[json.loads(v) for v in raw.splitlines()];summary=json.loads((folder/'socket-end.json').read_bytes())
            self.assertEqual(summary,dict(bytes=len(raw),records=len(rows),reason='deadline',sha256=sha256(raw).hexdigest()))
            self.assertEqual(list(range(len(rows))),[v['seq'] for v in rows])
            self.assertEqual({v['e'] for v in rows if v['kind']=='sent'},{'delta','kraken','coinbase'})
            messages=[v for v in rows if v['kind']=='message']
            self.assertEqual(len(messages),3)
            self.assertTrue(all(v['msg']==json.loads(v['raw']) for v in messages))
            self.assertTrue(any(v['kind']=='watermark' for v in rows))
            self.assertTrue(all(l['mono_us']<=r['mono_us'] for l,r in zip(rows,rows[1:])))
            self.assertEqual(rows[-1]['kind'],'terminal')

    def test_overlap_and_local_stop_do_not_start_a_socket(self):
        with TemporaryDirectory() as tmp:
            base=Path(tmp);detector=base/'detector';detector.mkdir()
            with patch('subprocess.Popen',side_effect=AssertionError('unexpected network child')):
                capture(base,lambda folder: sample(PRIORITY[0]//30*30),None,None)
                self.assertEqual(json.loads((base/'capture/end.json').read_bytes())['status'],'priority_reserved')
            self.assertFalse((base/'capture/wire.jsonl').exists())
        with TemporaryDirectory() as tmp:
            base=Path(tmp);(base/'STOP').touch()
            with patch('time.time',return_value=FIRST):self.assertEqual(watch(base,None),'stopped')

    def test_original_catalog_bytes_and_missing_product_fail_closed(self):
        rows=[dict(symbol=s,id=i,underlying_asset={'symbol':s[:-3]},quoting_asset={'symbol':'USD'},
                   settling_asset={'symbol':'USD'},contract_type='perpetual_futures',state='live',
                   trading_status='operational',notional_type='vanilla',contract_value='0.01',
                   contract_unit_currency=s[:-3],tick_size='0.01',initial_margin='1',
                   initial_margin_scaling_factor='0',taker_commission_rate='0.0005',
                   product_specs={'rate_exchange_interval':28800}) for i,s in enumerate(SYMBOLS,1)]
        class Response(BytesIO):
            status=200
            def geturl(self):return PRODUCTS_URL
        for count in (3,4):
            raw=json.dumps(dict(success=True,meta={'after':None,'total_count':count},result=rows[:count])).encode()
            def source(url,timeout):
                self.assertEqual((url,timeout),(PRODUCTS_URL,15));return Response(raw)
            with TemporaryDirectory() as tmp:
                p=Path(tmp);catalog(p,source)
                self.assertEqual(raw,(p/'products.raw').read_bytes())
                if count==3:self.assertFalse((p/'products.json').exists())
                else:
                    manifest=json.loads((p/'products.json').read_bytes())
                    self.assertEqual(manifest['sha256'],sha256(raw).hexdigest())
                    self.assertEqual(set(manifest['products']),set(SYMBOLS))

    def test_original_live_hook_and_12_prior_probes_on_virtual_clock(self):
        h=sample(FIRST);origin=h['observed_monotonic_ns']; clock=[origin+NS]
        deadline=stamps(h,h['X']+3)[1]; probe_times=[];witnesses=[]
        class Immediate:
            def __init__(self,n):pass
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def submit(self,fn,*args):
                result=Future();result.set_result(fn(*args));return result
        class Child:
            pid=123
            returncode=None
            def poll(self):
                if self.returncode is None and clock[0]>=deadline:
                    (folder/'socket-end.json').write_text('{"reason":"deadline"}')
                    self.returncode=0
                return self.returncode
        with TemporaryDirectory() as tmp,ExitStack() as stack:
            base=Path(tmp);folder=base/'capture';detector=base/'detector';detector.mkdir()
            (detector/'handoff.json').write_text(json.dumps(h))
            stack.enter_context(patch('auction_reopen_capture.subprocess.Popen',return_value=Child()))
            stack.enter_context(patch('auction_reopen_capture.ThreadPoolExecutor',Immediate))
            stack.enter_context(patch('time.monotonic_ns',side_effect=lambda:clock[0]))
            stack.enter_context(patch('time.time_ns',side_effect=lambda:h['receipt_utc_ns'][0]+clock[0]-origin))
            stack.enter_context(patch('time.sleep',side_effect=lambda s:clock.__setitem__(0,clock[0]+max(1,round(s*NS)))))
            def measure():
                probe_times.append(clock[0]);return {'begin':[time.time_ns(),clock[0]],'finish':[time.time_ns(),clock[0]],'samples':[]}
            capture(base,lambda path:h,lambda path:witnesses.append(clock[0]),measure,lambda path:None)
            self.assertEqual(len(probe_times),12)
            self.assertTrue(all(t<stamps(h,g)[0] for t,g in zip(probe_times,plan(h)['probes'])))
            self.assertEqual(len(witnesses),1)
            self.assertTrue(stamps(h,h['D'])[1]<witnesses[0]<stamps(h,h['E'])[0])
            self.assertEqual(json.loads((folder/'end.json').read_bytes())['status'],'tape_sealed')


if __name__=='__main__':main()

