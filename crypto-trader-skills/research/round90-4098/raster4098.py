from bisect import bisect_right
from datetime import datetime, UTC
import json
from PIL import Image
D=86400000
T=(129,255,395,531,671,806,946,1086,1222,1362,1497,1637)
def stamp(y,m,d): return int(datetime(y,m,d,tzinfo=UTC).timestamp()*1000)
days=[stamp(2023,m,1)/D for m in range(2,13)]+[stamp(2024,1,1)/D]
cx=sum(T)/len(T); ct=sum(days)/len(days)
slope=sum((t-ct)*(x-cx) for t,x in zip(days,T))/sum((t-ct)**2 for t in days)
print(slope,max(abs(cx+slope*(t-ct)-x) for t,x in zip(days,T)))
im=Image.open('publisher4098.png').convert('RGB')
assert tuple(x for x in range(28,1710) if im.getpixel((x,1784))==(204,214,235))==T
trades=json.load(open('cash4098.json'))['BTCUSDT']['portable_selected']['trades']
tape=[int(datetime.fromisoformat(t[k]).timestamp()*1000) for t in trades for k in ('open','close')]
res=[]
for h in range(-24,37):
 seen=0; diff=[]; read=[]
 for t in range(stamp(2023,1,11),stamp(2024,1,17),D):
  x=round(cx+slope*((t+h*D/24)/D-ct))
  if not 29<=x<1710: continue
  pix=im.getpixel((x,1680))
  if pix==(255,255,255): actual=0
  elif 75<=pix[1]<=185 and pix[0]>=120: actual=1
  else: continue
  expected=bisect_right(tape,t)%2
  seen+=1
  if actual!=expected:diff.append([t,x,pix,expected])
  read.append([t,x,actual,expected])
 res.append({'phase_hours':h,'days_seen':seen,'diffs':len(diff),'differences':diff,'read':read})
res.sort(key=lambda x:(x['diffs'],-x['days_seen']))
print([(r['phase_hours'],r['days_seen'],r['diffs']) for r in res[:10]])
print(res[0]['differences'][:16])
with open('raster4098.json','w') as out:json.dump({'clock_slope':slope,'ticks':list(zip(T,days)),'best':res[:3]},out,indent=2)
