"""Prepare the isolated Binance replay with the original project Windows AppContainer."""
from pathlib import Path
import json,shutil,subprocess
from openlot_replay import DEFAULT,HERE

def run(work=DEFAULT):
    isolated=work.parent/"openlot-5233-isolated"
    isolated.mkdir(exist_ok=True)
    for name in ("Binance15-items.json","Binance15-bars.json"):
        shutil.copyfile(work/name,isolated/name)
    shutil.copytree(work/"node_modules",isolated/"node_modules",dirs_exist_ok=True)
    shutil.copyfile(shutil.which("node.exe"),isolated/"node.exe")
    template=(work/"observe-worker.mjs").read_text(encoding="utf8")
    target='process.stdout.write(JSON.stringify(record) + "\\n");'
    assert template.count(target)==1
    (isolated/"observation.mjs").write_text(template.replace(target,'fs.appendFileSync("Binance15-out.jsonl",JSON.stringify(record)+"\\n");'),encoding="utf8")
    decoy=work/"public-decoy-for-isolation.txt";decoy.write_text("public isolation fixture")
    # The probe tests the OS boundary with Node's independent permission layer disabled.
    probe="""const fs=require('node:fs'),net=require('node:net');
let privateDenied=false;try{fs.readFileSync(process.argv[2])}catch(e){privateDenied=['EACCES','EPERM'].includes(e.code)}
const socket=net.connect(443,'1.1.1.1');let done=false;
function finish(networkDenied,reason){if(done)return;done=true;socket.destroy();fs.writeFileSync('probe.json',JSON.stringify({privateDenied,networkDenied,reason}));}
socket.on('connect',()=>finish(false,'connected'));socket.on('error',e=>finish(['EACCES','EPERM'].includes(e.code),e.code));socket.setTimeout(6000,()=>finish(false,'timeout'));
"""
    (isolated/"probe.cjs").write_text(probe,encoding="utf8")
    original=(HERE.parent/"round73-hedge4406/sandbox.ps1").read_text(encoding="utf-8-sig")
    token=' --permission --allow-fs-read="'+chr(39)+'+$Root+'+chr(39)+'" --allow-fs-write="'+chr(39)+'+$Root+'+chr(39)+'"'
    assert original.count(token)==1
    launcher=work/"node-isolated.ps1";launcher.write_text(original.replace(token,""),encoding="utf8")
    def execute(script,args):
        env=dict(__import__("os").environ,TEMP=str(work),TMP=str(work))
        subprocess.run(["pwsh","-NoProfile","-File",str(launcher),"-Root",str(isolated),"-Script",script,"-Argument",args,"-TimeoutSeconds","75"],check=True,env=env)
    execute("probe.cjs",str(decoy))
    proof=json.loads((isolated/"probe.json").read_bytes())
    assert proof=={"privateDenied":True,"networkDenied":True,"reason":"EACCES"}
    target=isolated/"Binance15-out.jsonl"
    if target.exists():
        assert len(target.read_bytes().splitlines())==1 and json.loads(target.read_bytes())["id"]==5233
    else:
        execute("observation.mjs","Binance15-items.json Binance15-bars.json node_modules/pinets/dist/pinets.min.es.js 1")
    shutil.copyfile(target,work/target.name)
if __name__=="__main__":run()
