"""Once-only public direct feed recorder for the December 3 source inspection."""
from datetime import datetime,timezone
from pathlib import Path
import gzip,json,os,shutil,subprocess,sys,time
from aligned_pair_capture import probe,stamp
from roster_books import blob,sha
ROOT=Path(__file__).resolve().parent;F=Path('F:/Trade-research-scratch/direct-bbo-20261203')
B=int(datetime(2026,12,3,20,52,tzinfo=timezone.utc).timestamp());START=B-15;END=B+303;PROTOCOL=ROOT/'direct_bbo_protocol.md';SOCKET=ROOT/'direct_bbo_socket.mjs'
PIN='e4a1d4894d4d03d75b18a03a9eb1d4a004a932ee47252ab856c4ce7dd8a53cc1'
def once(p,v):
    with p.open('xb') as f:f.write(blob(v));f.flush();os.fsync(f.fileno())
def wait(t,proc=None):
    while time.time()<t:
        if (F/'STOP').exists() or proc and proc.poll() is not None:return False
        time.sleep(min(.12,max(0,t-time.time())))
    return not (F/'STOP').exists() and (proc is None or proc.poll() is None)
def run():
    if not START-300<time.time()<START-2 or sha(PROTOCOL.read_bytes())!=PIN:raise ValueError('Missed original enrollment or registration changed')
    F.mkdir(parents=True,exist_ok=True);once(F/'lock.json',dict(pid=os.getpid(),registered=stamp()));f=F/'socket.mjs';shutil.copyfile(SOCKET,f)
    anchor=stamp();once(F/'registration.json',dict(protocol=PIN,reference=anchor,script=sha(f.read_bytes()),start=START,end=END))
    if not wait(START-1.2):return
    with (F/'socket.log').open('xb') as log:
        proc=subprocess.Popen(['node',str(f),str(F)],stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0);once(F/'processes.local.json',dict(parent=os.getpid(),child=proc.pid))
        try:
            for u in range(B,B+300,60):
                if not wait(u-8,proc):break
                if time.time()>u-7:once(F/f'probe-{u}.json',dict(error='missed_probe'));continue
                once(F/f'probe-{u}.json',probe())
            wait(END+2,proc);proc.wait(timeout=4)
        finally:
            if proc.poll() is None:
                (F/'STOP').touch()
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=4)
            once(F/'end.json',dict(stamp=stamp(),returncode=proc.poll()))
if __name__=='__main__':run()
