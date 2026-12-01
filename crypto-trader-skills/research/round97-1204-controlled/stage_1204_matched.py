from pathlib import Path
from hashlib import sha256
import sys
base=Path(__file__).resolve().parent
reuse=Path(sys.argv[1])
source=(reuse/'replay_1204_dai.cjs').read_bytes()
assert sha256((base/'predeclared1204.json').read_bytes()).hexdigest()=='798b5301020b0ab2c6eb0e8d80c097da2c7f7c9d0f2c7450eb3aa52f863ffc79'
code=source.decode('utf-8')
def substitute(old,new):
    global code
    assert code.count(old)==1,old
    code=code.replace(old,new)
substitute("function run(scene,active,wire,lotBounded) {","function run(scene,active,wire,lotBounded,maxHedge) {")
substitute("    settings.buyMaxTakerAmount=2","    settings.buyMaxTakerAmount=2\n    settings.maxTakerAmount=maxHedge")
substitute("scene:scene.product,warmTimestamp:scene.t0,active,latency_us:wire,lot_and_depth_bounded:lotBounded,reason,", "scene:scene.product,warmTimestamp:scene.t0,active,latency_us:wire,max_hedge_eth:maxHedge,lot_and_depth_bounded:lotBounded,reason,")
substitute("cases:staged.windows.flatMap(s=>[run(s,false,20000,true),...([10000,20000,40000].flatMap(w=>[run(s,true,w,true),run(s,true,w,false)]))])", "cases:staged.windows.flatMap(s=>[run(s,false,20000,true,1), ...([1,2].flatMap(h=>[10000,20000,40000].map(w=>run(s,true,w,true,h))))])")
substitute("'hedged1204.json.gz'","'matched1204.json.gz'")
(base/'replay_1204_matched.cjs').write_text(code,encoding='utf8',newline='\n')
print('Preserved baseline runner SHA',sha256(source).hexdigest())

