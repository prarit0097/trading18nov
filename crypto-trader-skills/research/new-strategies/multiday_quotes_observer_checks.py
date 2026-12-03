"""Offline fixtures plus reclassification of the already published December 3 WSS tape."""
import copy,gzip,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from decimal import Decimal as D
import multiday_quotes_observer as w
import multiday_quotes_score as M
def fixture():
    terms=json.loads(gzip.decompress((w.ROOT/'paired_clock_inputs.json.gz').read_bytes()))['products']['products']
    bids=dict(BTCUSD='60000',ETHUSD='1800',SOLUSD='90',XRPUSD='0.50',DOGEUSD='0.10');ph={}
    for s,p in terms.items():
        b=D(bids[s]);a=b+D(p['tick_size'])
        ph[s]=dict(books=[dict(message=dict(a=[[str(a),'10']],b=[[str(b),'10']]))],marks=[dict(message=dict(p=str((a+b)/2)))],books_errors=[],marks_errors=[])
    return terms,ph
class Tests(unittest.TestCase):
    def test_manifest(self):
        all_=[w.manifest(i) for i in range(1,9)]
        self.assertEqual(sorted(v['phase1']-v['phase3'] for v in all_),[-32]*4+[28]*4)
        self.assertEqual(len(set(y for p in all_ for y in p.values())),16)
        start,end=w.bounds(all_[0]);self.assertIn(b'2026-12-04T07:45:48Z',w.source(start,end))
    def test_locked_positive_and_no_chase_and_exit(self):
        terms,ph=fixture();t=w.manifest(1)['phase3'];offer=M.selection(ph,terms,t);chosen=offer['flexible']
        self.assertEqual(chosen['roster'],sorted(terms)[:4]);self.assertTrue(all(z==1 for z in chosen['sides'].values()));self.assertEqual(chosen['leverage'],5)
        self.assertEqual(chosen['decision_caps'],{s:offer['checks'][s]['1']['caps'] for s in chosen['roster']})
        self.assertTrue(M.grade('flexible',t,offer,None,True,(ph,None),(ph,None),terms)['success'])
        bad=copy.deepcopy(ph);s=chosen['roster'][1];m=bad[s]['books'][0]['message']
        for side in ('a','b'):m[side][0][0]=str(D(m[side][0][0])+D(terms[s]['tick_size'])*3)
        out=M.grade('flexible',t,offer,None,True,(bad,None),(ph,None),terms)
        self.assertEqual(out['stage'],'entry');self.assertIn('would_chase_original_cap',out['reasons'][s])
        close=copy.deepcopy(ph);close[s]['books'][0]['message']['b'][0][1]='2'
        out=M.grade('flexible',t,offer,None,True,(ph,None),(close,None),terms);self.assertEqual(out['stage'],'exit');self.assertIn('opposite_side_depth',out['issues'][s])
        close=copy.deepcopy(ph);close[s]['books'][0]['message']['a'][0][1]='1'
        self.assertTrue(M.grade('flexible',t,offer,None,True,(ph,None),(close,None),terms)['success'])
    def test_missing_and_market_veto(self):
        terms,ph=fixture();t=w.manifest(1)['phase3'];offer=M.selection(ph,terms,t)
        self.assertEqual(M.grade('flexible',t,offer,None,False,(ph,None),(ph,None),terms)['stage'],'witness')
        self.assertFalse(M.grade('flexible',t,offer,None,True,(ph,None),(None,'no_probe'),terms)['measured'])
        for v in ph.values():v['books_errors']=['stale_exchange_update']
        o=M.selection(ph,terms,t);self.assertIsNone(o['flexible']);self.assertEqual(M.grade('flexible',t,o,None,True,(None,''),(None,''),terms)['status'],'veto')
        for v in ph.values():v['books_errors']=['publication_order_uncertain']
        o=M.selection(ph,terms,t);self.assertEqual(M.grade('flexible',t,o,None,True,(None,''),(None,''),terms)['status'],'missing')
    def test_missing_session_and_immutable_archives(self):
        with tempfile.TemporaryDirectory() as td,patch.object(w,'ARCHIVE',Path(td)):
            with self.assertRaises(ValueError):w.artifact(1,now=0)
            p,rows=w.artifact(1,now=2_000_000_000);r=w.replay(p,rows)
            self.assertEqual(r['capture_state'],'not_enrolled');self.assertTrue(all(not z['fixed']['measured'] and not z['flexible']['measured'] for z in r['arms'].values()))
            with patch.object(w.time,'time',return_value=2_000_000_000):
                summary=w.seal(1);self.assertEqual(summary,w.replay_files(1));self.assertEqual(summary,w.seal(1))
            with self.assertRaises(ValueError):w.archive_file(w.path(1)/'wire.jsonl.gz',b'different')
    def test_portable_sources_across_git_and_windows_line_endings(self):
        baseline=w.source(*w.bounds(w.manifest(1)))
        with tempfile.TemporaryDirectory() as td:
            for separator in (b'\r\n',b'\n'):
                modified={}
                for key in ('PROTOCOL','MANIFEST','WIRE_SOURCE'):
                    file=Path(td)/key;file.write_bytes(w.lf(getattr(w,key)).replace(b'\n',separator));modified[key]=file
                with patch.multiple(w,**modified):
                    self.assertEqual(baseline,w.source(*w.bounds(w.manifest(1))))
                    self.assertEqual(w.PINS['protocol_sha256'],'3dfdf00b0aa95dc1e69469172280c5dfc1ed15f62ff50a445f6c8ec46804f6ed')
    def test_exact_bytes_and_crash_tail(self):
        with tempfile.TemporaryDirectory() as td,patch.object(w,'ARCHIVE',Path(td)),patch.object(w.time,'time',return_value=2_000_000_000):
            folder=w.path(1);folder.mkdir();arms=w.manifest(1);start,end=w.bounds(arms)
            w.put(folder/'registration.json',dict(**w.PINS,session=1,slots=arms,socket_sha256=w.sha(w.source(start,end))))
            original=json.dumps(dict(wall_ms=100,mono_us=99,sequence=0,message=dict(type='start',endpoint='wss://socket-ind-pub.testnet.deltaex.org',end=end*1000))).encode()+b'\n'
            (folder/'native.jsonl').write_bytes(original+b'{"unfinished":')
            w.seal(1);self.assertEqual(gzip.decompress((folder/'wire.jsonl.gz').read_bytes()),original)
            p=json.loads(gzip.decompress((folder/'inputs.json.gz').read_bytes()));self.assertEqual(p['original_wire_sha256'],w.sha(original+b'{"unfinished":'));self.assertEqual(p['truncated_tail_bytes'],len(b'{"unfinished":'))
            w.put(folder/'terminal.json',dict(reason='deadline',records=1,bytes=200))
            with self.assertRaises(ValueError):w.artifact(1)
    def test_recorded_time_proof_and_probe_no_reconstruction(self):
        d=json.loads(gzip.decompress((w.ROOT/'paired_clock_inputs.json.gz').read_bytes()));rr=w.tape(w.ROOT/'paired_clock_wire.jsonl.gz')
        prior=json.loads(gzip.decompress((w.ROOT/'paired_clock_results.json.gz').read_bytes()));checks=[]
        for e in prior['cases']:
            t=e['t'];probe=d['probes'][str(t)];ref=d['source']['reference'];ph,why=M.prepared(rr,t,probe,ref)
            self.assertIsNone(why);sel=M.selection(ph,d['products']['products'],t)
            checks.append(bool(sel['flexible']));self.assertEqual(bool(sel['flexible']),e['fresh']['flexible'])
        self.assertEqual(sum(checks),16)
        self.assertIsNone(M.prepared(rr,t,None,ref)[0]);self.assertIsNone(M.prepared(rr,t+10,probe,ref)[0])
        late, why=M.prepared(rr,t+4,probe,ref,probe_cut=t)
        self.assertIsNotNone(late);self.assertIsNone(why)
        self.assertEqual(M.prepared(rr,t+5,probe,ref,probe_cut=t)[1],"probe_reuse_outside_four_seconds")
        self.assertEqual(M.prepared(rr,t-1,probe,ref,probe_cut=t)[1],"probe_reuse_outside_four_seconds")
        self.assertEqual(M.prepared(rr[:2],t+4,probe,ref,probe_cut=t)[1],"missing_postcut_receipt_watermark")
        self.assertIsNone(M.prepared(rr[:2],t,probe,ref)[0])
        proposal=dict(assembled=probe['finish']);seal=dict(saved=probe['finish'],sha256=w.sha(w.blob(proposal)));self.assertTrue(M.seal_valid(proposal,seal,probe,ref,t))
        self.assertFalse(M.seal_valid(proposal,{**seal,'saved':[x+20_000_000_000 for x in seal['saved']]},probe,ref,t))
if __name__=='__main__':unittest.main(verbosity=2)
