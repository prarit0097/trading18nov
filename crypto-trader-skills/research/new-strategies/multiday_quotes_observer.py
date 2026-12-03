"""Bounded one-session acquisition and offline replay for the published 16-arm manifest."""
import argparse,csv,gzip,json,os,subprocess,time,tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from pathlib import Path
from aligned_pair_capture import probe,stamp
from roster_books import ROOT,blob,read,sha
import roster_books_capture
from sweep_depletion import tape
from multiday_quotes_score import prepared,selection,seal_valid,grade,result

MANIFEST=ROOT/'multiday_quotes_schedule.csv'
PROTOCOL=ROOT/'multiday_quotes_protocol.md'
WIRE_SOURCE=ROOT/'sweep_depletion_socket.mjs'
ARCHIVE=Path('F:/Trade-research-scratch/multiday-quotes-dec2026')
PINS={'protocol_sha256':'3dfdf00b0aa95dc1e69469172280c5dfc1ed15f62ff50a445f6c8ec46804f6ed','schedule_sha256':'701273e25767437e59d9cef16d5f1f04bcd97e92378c8a34aacceaf9038e998a'}
PROTOCOL_LF='4eb828663a9ae75d2d79ba9c9c500395e3b6c341f1f6dae63c7ccffcdf2185c4'
SOCKET_PIN='1965a23fdbeb257d168e47f87c0478c0cc1d131613ca2093589d2ce111d44f18'
def lf(file):return file.read_bytes().replace(b'\r\n',b'\n')
def manifest(session):
    if sha(lf(MANIFEST))!=PINS['schedule_sha256'] or sha(lf(PROTOCOL))!=PROTOCOL_LF:raise ValueError('Published schedule or protocol bytes differ')
    with MANIFEST.open(encoding='ascii',newline='') as f:rr=[r for r in csv.DictReader(f) if int(r['session'])==session]
    if len(rr)!=2 or {r['arm'] for r in rr}!={'phase1','phase3'}:raise ValueError('Invalid session')
    return {r['arm']:int(datetime.fromisoformat(r['entry'].replace('Z','+00:00')).timestamp()) for r in rr}
def bounds(arms):return min(arms.values())-100,max(arms.values())+615
def path(session):return ARCHIVE/f'session-{session:02}'
def write_once(file,data):
    with file.open('xb') as w:w.write(data);w.flush();os.fsync(w.fileno())
def put(file,value):write_once(file,blob(value))
def optional(file):return read(file) if file.is_file() else None
def source(start,end):
    raw=lf(WIRE_SOURCE)
    if sha(raw)!=SOCKET_PIN:raise ValueError('Original public reader changed')
    fmt=lambda t:datetime.fromtimestamp(t,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ').encode()
    for old,new in [(b'2026-12-03T19:30:43Z',fmt(end)),(b'2026-12-03T19:07:04Z',fmt(start))]:
        if raw.count(old)!=1:raise ValueError('Unexpected reader dates')
        raw=raw.replace(old,new)
    return raw
def wait_until(t,folder,proc=None):
    while time.time()<t:
        if (folder/'STOP').exists() or (proc and proc.poll() is not None):return False
        time.sleep(min(.12,max(0,t-time.time())))
    return not (folder/'STOP').exists() and (proc is None or proc.poll() is None)
def capture_frame(u,entry,folder,proc,anchor,terms):
    if not wait_until(u-8,folder,proc):return
    if time.time()>u-7:put(folder/f'frame-{u}.json',dict(t=u,error='missed_probe_start'));return
    clocks=probe()
    if not wait_until(u+1.2,folder,proc):return
    rr=tape(folder/'native.jsonl')
    phase,why=prepared(rr,u,clocks,anchor)
    frame=dict(t=u,probe=clocks,sequence_end=rr[-1]['sequence'] if rr else -1,error=why)
    put(folder/f'frame-{u}.json',frame)
    if u!=entry-10:return
    w=dict(entry=entry,decision=u,offer=selection(phase,terms,entry) if phase is not None else None,assembled=stamp())
    put(folder/f'witness-{entry}.json',w)
    put(folder/f'seal-{entry}.json',dict(saved=stamp(),sha256=sha(blob(w))))
def capture(session):
    arms=manifest(session);start,end=bounds(arms);folder=path(session)
    # The caller makes a live usage check before capture; never leave a long-waiting launcher.
    if time.time()>start-2 or time.time()<start-300:raise ValueError('Launch in the five minutes before the fixed capture start, at least two seconds early')
    folder.mkdir(parents=True,exist_ok=True)
    if (folder/'STOP').exists():raise ValueError('Session has a STOP marker')
    put(folder/'once.lock',dict(start=stamp(),pid=os.getpid()))
    proc=None;reason='interrupted'
    try:
        anchor=stamp();roster_books_capture.SCRATCH=folder
        catalog=roster_books_capture.public_catalog();put(folder/'products.json',catalog)
        script=folder/'socket.mjs';write_once(script,source(start,end))
        put(folder/'registration.json',dict(**PINS,session=session,slots=arms,reference=anchor,socket_sha256=sha(script.read_bytes()),record_start=start,record_end=end))
        if time.time()>=start or not wait_until(start-1,folder):reason='missed_start_or_stop';return
        with (folder/'socket.log').open('xb') as log:
            proc=subprocess.Popen(['node',str(script),str(folder)],stdout=log,stderr=subprocess.STDOUT,
                                creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
            put(folder/'processes.local.json',dict(parent=os.getpid(),child=proc.pid))
            with ThreadPoolExecutor(max_workers=3) as pool:
                tasks=[]
                for u,t in sorted((u,t) for t in arms.values() for u in (t-10,t,t+600)):
                    if not wait_until(u-8,folder,proc):break
                    tasks.append(pool.submit(capture_frame,u,t,folder,proc,anchor,catalog['products']))
                for f in tasks:f.result()
            wait_until(end+2,folder,proc)
            proc.wait(timeout=5)
        reason=(optional(folder/'terminal.json') or {}).get('reason','reader_exited_without_terminal')
    finally:
        if proc and proc.poll() is None:
            (folder/'STOP').touch(exist_ok=True)
            try:proc.wait(timeout=4)
            except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=5)
        put(folder/'capture-end.json',dict(reason=reason,finished=stamp(),code=proc.poll() if proc else None))

def artifact(session,now=None):
    now=time.time() if now is None else now;arms=manifest(session);start,end=bounds(arms);folder=path(session)
    terminal=optional(folder/'terminal.json');completed=optional(folder/'capture-end.json')
    if not completed and now<=end+5:raise ValueError('Session remains open; terminal evidence is not final')
    rr=tape(folder/'native.jsonl') if (folder/'native.jsonl').exists() else []
    if not all(r['sequence']==i for i,r in enumerate(rr)) or any(a['wall_ms']>b['wall_ms'] or a['mono_us']>b['mono_us'] for a,b in zip(rr,rr[1:])):raise ValueError('Invalid native sequence or chronology')
    if terminal and (len(rr)!=terminal['records'] or not rr or rr[-1]['message'].get('reason')!=terminal['reason']):raise ValueError('Invalid terminal proof')
    reg=optional(folder/'registration.json');catalog=optional(folder/'products.json')
    if reg and (reg.get('session')!=session or reg.get('slots')!=arms or reg.get('socket_sha256')!=sha(source(start,end)) or any(reg[k]!=v for k,v in PINS.items())):raise ValueError('Registration mismatch')
    if rr and (rr[0]['message'].get('endpoint')!='wss://socket-ind-pub.testnet.deltaex.org' or rr[0]['message'].get('end')!=end*1000):raise ValueError('Source provenance mismatch')
    if catalog:
        raw=(folder/'products.raw').read_bytes()
        if sha(raw)!=catalog['sha256']:raise ValueError('Product metadata changed')
    else:raw=None
    gathers={}
    for arm,t in arms.items():
        gathers[arm]=dict(frames={str(u):optional(folder/f'frame-{u}.json') for u in (t-10,t,t+600)},witness=optional(folder/f'witness-{t}.json'),seal=optional(folder/f'seal-{t}.json'))
    status=terminal['reason'] if terminal else (completed or {}).get('reason','interrupted' if reg else 'not_enrolled')
    return dict(**PINS,session=session,slots=arms,status=status,registration=reg,product_bytes=raw.decode('utf-8') if raw else None,catalog=catalog,arms=gathers,terminal=terminal),rr

def replay(pack,rr):
    session=pack['session'];arms=manifest(session)
    if pack['slots']!=arms or any(pack[k]!=v for k,v in PINS.items()):raise ValueError('Wrong registration or slots')
    out=dict(**PINS,session=session,capture_state=pack['status'],arms={},orders=0,account_pnl=None)
    cat=pack['catalog'];reg=pack['registration'];terms=cat['products'] if cat else None
    if cat:
        original=pack['product_bytes'].encode()
        if sha(original)!=cat['sha256']:raise ValueError('Invalid product source')
        source_products={p['symbol']:p for p in json.loads(original)['result']}
        if set(terms)!=set(roster_books_capture.FIVE) or any(any(source_products[s][k]!=v for k,v in term.items()) for s,term in terms.items()):raise ValueError('Product projections do not match raw metadata')
    if reg and (reg['session']!=session or reg['slots']!=arms or any(reg[k]!=v for k,v in PINS.items())):raise ValueError('Wrong session receipt')
    start,end=bounds(arms)
    if rr:
        if not reg or reg['socket_sha256']!=sha(source(start,end)) or rr[0]['message'].get('endpoint')!='wss://socket-ind-pub.testnet.deltaex.org' or rr[0]['message'].get('end')!=end*1000:raise ValueError('Invalid public source registration')
        if not all(r['sequence']==i for i,r in enumerate(rr)) or any(a['wall_ms']>b['wall_ms'] or a['mono_us']>b['mono_us'] for a,b in zip(rr,rr[1:])):raise ValueError('Invalid source chronology')
    terminal=pack['terminal']
    if terminal and (not rr or len(rr)!=terminal['records'] or rr[-1]['message'].get('reason')!=terminal['reason']):raise ValueError('Terminal does not match native bytes')
    for arm,t in arms.items():
        q=pack['arms'][arm];entry=dict(entry=t);out['arms'][arm]=entry
        if not reg or not cat:
            for name in ('fixed','flexible'):entry[name]=result('missing','selection','not_enrolled_or_metadata_missing')
            continue
        anchor=reg['reference'];ph={}
        for u in (t-10,t,t+600):
            f=q['frames'].get(str(u));ph[u]=(None,'missing_scheduled_frame')
            if f:
                if f['t']!=u:raise ValueError('Frame clock mismatch')
                if not f.get('probe'):ph[u]=(None,f.get('error','missing_probe'));continue
                n=f['sequence_end']
                if not -1<=n<len(rr):raise ValueError('Invalid frame wire prefix')
                ph[u]=prepared(rr[:n+1],u,f['probe'],anchor)
                if ph[u][1]!=f['error']:raise ValueError('Saved frame classification is inconsistent')
        selection_phase,why=ph[t-10];offer=selection(selection_phase,terms,t) if selection_phase is not None else None
        w=q.get('witness');seal=q.get('seal');f=q['frames'].get(str(t-10));ok=False
        if w and seal:
            if w['entry']!=t or w['decision']!=t-10 or w['offer']!=offer:raise ValueError('Witness differs from frozen selection')
            ok=seal_valid(w,seal,f.get('probe') if f else None,anchor,t)
        for name in ('flexible','fixed'):entry[name]=grade(name,t,offer,why,ok,ph[t],ph[t+600],terms)
    return out
def archive_file(path,data):
    if path.exists():
        if path.read_bytes()!=data:raise ValueError(f'Existing artifact differs: {path.name}')
    else:
        with tempfile.NamedTemporaryFile(dir=path.parent,prefix=path.name+'.',delete=False) as f:
            tmp=Path(f.name);f.write(data);f.flush();os.fsync(f.fileno())
        try:
            try:os.link(tmp,path)
            except FileExistsError:
                if path.read_bytes()!=data:raise ValueError('Conflicting immutable artifact: '+path.name)
        finally:tmp.unlink()
def seal(session):
    pack,rr=artifact(session);folder=path(session);folder.mkdir(parents=True,exist_ok=True)
    # F retains the portable lossless raw capture. Only the compact summary needs publishing.
    original=(folder/'native.jsonl').read_bytes() if (folder/'native.jsonl').is_file() else b''
    final_newline=original.rfind(b'\n')+1
    native=original[:final_newline]
    if [json.loads(r) for r in native.splitlines()]!=rr:raise ValueError('Source changed while sealing')
    pack['native_sha256']=sha(native);pack['original_wire_sha256']=sha(original)
    pack['truncated_tail_bytes']=len(original)-len(native)
    if pack['terminal'] and (pack['truncated_tail_bytes'] or len(native)!=pack['terminal']['bytes']):
        raise ValueError('Terminal byte count mismatch')
    archive_file(folder/'wire.jsonl.gz',gzip.compress(native,mtime=0))
    archive_file(folder/'inputs.json.gz',gzip.compress(blob(pack),mtime=0))
    return replay_files(session)
def read_sealed_bundle(session):
    folder=path(session)
    inputs=(folder/'inputs.json.gz').read_bytes();wire=(folder/'wire.jsonl.gz').read_bytes()
    raw=gzip.decompress(wire);pack=json.loads(gzip.decompress(inputs))
    if pack['native_sha256']!=sha(raw) or pack['session']!=session:raise ValueError('Portable capture hash mismatch')
    if not pack['truncated_tail_bytes'] and pack['original_wire_sha256']!=sha(raw):raise ValueError('Original wire hash mismatch')
    if pack['terminal'] and (pack['truncated_tail_bytes'] or pack['terminal']['bytes']!=len(raw)):raise ValueError('Invalid terminal wire size')
    hashes=dict(inputs_sha256=sha(inputs),wire_sha256=sha(wire))
    return pack,[json.loads(row) for row in raw.splitlines()],hashes

def replay_files(session):
    pack,rows,hashes=read_sealed_bundle(session)
    out=replay(pack,rows)|hashes;folder=path(session)
    archive_file(folder/'summary.json',blob(out));return out
if __name__=='__main__':
    cli=argparse.ArgumentParser();cli.add_argument('action',choices=('show','capture','seal','replay'));cli.add_argument('--session',type=int,choices=range(1,9),required=True);a=cli.parse_args()
    if a.action=='show':print(json.dumps(dict(session=a.session,entries=manifest(a.session),capture=bounds(manifest(a.session)),directory=str(path(a.session))),indent=2))
    elif a.action=='capture':capture(a.session)
    else:
        o=seal(a.session) if a.action=='seal' else replay_files(a.session)
        print(o['capture_state'],{k:r['flexible']['status'] for k,r in o['arms'].items()},path(a.session)/'summary.json')
