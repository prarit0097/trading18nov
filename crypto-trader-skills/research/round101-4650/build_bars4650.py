from datetime import datetime,UTC
from hashlib import sha256
import csv,io,json,sys,zipfile
from decimal import Decimal as D
from pathlib import Path
folder=Path(sys.argv[1]); scratch=Path(sys.argv[2]); raw={}; inputs=[]
for m in range(1,12):
 p=folder/f'BTCUSDT-1h-2023-{m:02}.zip'; recorded=(folder/(p.name+'.CHECKSUM')).read_text().split()[0]
 assert sha256(p.read_bytes()).hexdigest()==recorded
 inputs.append({'filename':p.name,'sha256':recorded,'url':'https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT/1h/'+p.name})
 with zipfile.ZipFile(p) as z,z.open(z.namelist()[0]) as f:
  for row in csv.reader(io.TextIOWrapper(f,encoding='ascii')):
   if not row[0].isdigit(): continue
   t=int(row[0]); assert t not in raw
   raw[t]=tuple(map(D,row[1:6]))
start=int(datetime(2023,1,1,tzinfo=UTC).timestamp()*1000); cutoff=int(datetime(2023,11,8,tzinfo=UTC).timestamp()*1000)
bars=[]
for t in range(start,cutoff,86_400_000):
 h=[raw[t+i*3_600_000] for i in range(24)]
 v=(h[0][0],max(r[1] for r in h),min(r[2] for r in h),h[-1][3],sum(r[4] for r in h))
 bars.append({'time':t,**dict(zip(('open','high','low','close','volume'),map(float,v)))})
(scratch/'bars.json').write_text(json.dumps({'inputs':inputs,'bars':bars},indent=2)+'\n',encoding='utf8',newline='\n')
print('Complete UTC daily candles',len(bars))
