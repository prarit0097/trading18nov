"""Collect pinned Pine broker output and the completed no-network probe receipt."""
from pathlib import Path
from hashlib import sha256
import gzip,json
from openlot_replay import DEFAULT,HERE
def run():
    files=sorted(DEFAULT.glob("*-out.jsonl"));traces={}
    for f in files:
        for line in f.read_bytes().splitlines():
            source=json.loads(line)
            assert source["id"] not in traces and "results" in source
            traces[source["id"]]=source
    proof=json.loads((DEFAULT.parent/"openlot-5233-isolated"/"probe.json").read_bytes())
    assert proof=={"privateDenied":True,"networkDenied":True,"reason":"EACCES"}
    assert len(traces)==22 and 5233 in traces
    npm=json.loads((DEFAULT/"package-lock.json").read_bytes())["packages"]["node_modules/pinets"]
    data=dict(engine=npm,engine_module_sha256=sha256((DEFAULT/"node_modules/pinets/dist/pinets.min.es.js").read_bytes()).hexdigest(),
              native_engine_observer_sha256=sha256((DEFAULT/"observe-worker.mjs").read_bytes()).hexdigest(),isolated_probe=proof,traces=traces)
    out=HERE/"openlot_traces.json.gz";out.write_bytes(gzip.compress(json.dumps(data,separators=(",",":"),sort_keys=True).encode(),mtime=0))
if __name__=="__main__":run()
