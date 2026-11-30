import calendar
import hashlib
import importlib.util
import json
import sys
import time
import traceback
from pathlib import Path
from urllib.parse import parse_qs,urlparse

ROOT=Path(__file__).resolve().parent
START,END=1582761600000,1582786800000
D='504c312b9b4b410e84c9812298964becc7ae669f253fa0790480330661b212c0'
SETTINGS={'contract_type':'swap','margin_level':10,'net_type':0,'net_interval':.01,'net_amount':1,'net_limit':100,'stop_profit':15,'stop_loss':15}

class Done(BaseException): pass

def main():
    assert hashlib.sha256((ROOT/'depends/backtest_py_windows_64bit.so').read_bytes()).hexdigest()==D
    spec=importlib.util.spec_from_file_location('fmz',ROOT/'official_fmz_python.py');sdk=importlib.util.module_from_spec(spec);spec.loader.exec_module(sdk)
    queries=[]
    def offline(url,body=None):
        u=urlparse(url);q=parse_qs(u.query);assert u.hostname=='q.fmz.com' and u.path=='/data/history' and body is None and q['eid'][0] in ('Futures_OKCoin','Futures_OKX')
        symbol=q['symbol'][0];period=q['period'][0];begin,finish=[1000*int(q[k][0]) for k in ('from','to')]
        queries.append([symbol,period,begin,finish]); (ROOT/'requests.json').write_text(json.dumps(queries),encoding='ascii')
        src={'ETH_USD.swap':'feed','ETH_USD.index':'index','ETH_USD.funding':'funding'}[symbol]
        candidates=[ROOT/f'Futures_OKX-{src}-{period}.json',ROOT/f'Futures_OKX-{src}-60000.json']
        src=next(f for f in candidates if f.exists()); archive=json.loads(src.read_bytes()); data=[a for a in archive['data'] if begin<=a[0]<=finish]; assert data or symbol.endswith(".funding")
        return json.dumps({**archive,'data':data},separators=(',',':')).encode()
    sdk.httpGet=offline
    cfg='''backtest
start: 2020-02-27 00:00:00
end: 2020-02-27 07:05:00
period: 1d
basePeriod: 1m
exchanges: [{"eid":"Futures_OKCoin","currency":"ETH_USD","balance":0,"stocks":1.6,"fee":[0.02,0.05]}]
'''
    g={};mktime=time.mktime
    try:time.mktime=calendar.timegm;ctx=sdk.VCtx(cfg,gApis=g)
    finally:time.mktime=mktime
    ex=g['exchange'];clock=lambda:g['UnixNano']()//1_000_000; sleep=g['Sleep']; choices=[]; submitted=[]; direction=None
    use=ex.SetContractType
    def contract(value):
        results=use(value);assert results['InstrumentID']=='ETH-USD-SWAP' and results['VolumeMultiple']==10;choices.append(results);return results
    set_direction=ex.SetDirection
    def remember(value):
        nonlocal direction
        direction=value;return set_direction(value)
    def order(fn):
        def wrapped(p,q,*args):
            before=clock();t=fn(p,q,*args);submitted.append([before,clock(),direction,p,q,t]);return t
        return wrapped
    def cutoff(ms):
        if clock()+ms>=END:raise Done()
        sleep(ms)
    ex.SetContractType=contract;ex.SetDirection=remember;ex.Buy=order(ex.Buy);ex.Sell=order(ex.Sell);g['Sleep']=cutoff
    script=(ROOT/'5196-original.py').read_bytes()
    try:
        local=g|SETTINGS;exec(compile(script,'author_5196.py','exec'),local)
        try:local['main']()
        except Done: pass
        else: raise AssertionError('unexpected strategy return')
        cut=clock(); assert END-1_000<=cut<=END+1_000 and choices and submitted
        positions=ex.GetPosition();account=ex.GetAccount();order_receipts=[ex.GetOrder(o[-1]) for o in submitted if o[-1]]
        readback=clock()
        result={'source_sha256':hashlib.sha256(script).hexdigest(),'market':choices,'submitted':submitted,'orders':order_receipts,'position':positions,'account':account,'cut':cut,'readback':readback,'requests':queries}
        (ROOT/f'{sys.argv[1]}.json').write_text(json.dumps(result,separators=(',',':')),encoding='utf-8')
    finally:ctx.Join()

try:main()
except BaseException:
    (ROOT/'worker_error.txt').write_text(traceback.format_exc(),encoding='utf-8');raise
