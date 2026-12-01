from datetime import datetime,timezone
from pathlib import Path
import csv,gzip,json,re

base=Path(__file__).resolve().parent
read=lambda n:json.loads((base/n).read_bytes())
selected_screen=read('initial-route-screen.json')
data_settings=read('job.json')
scene_anchors=[]
for row in selected_screen['routes']:
    runs=row.get('stats',{}).get('five_seconds',{}).get('longest_qualified_runs',[])
    if runs:
        scene_anchors.append((row,runs[0]))
assert len(scene_anchors)==4
ms=lambda n:datetime.fromtimestamp(n/1e6,timezone.utc).isoformat()

def raw_clips(file, start, stop, kind):
    subset=[]
    prior=None
    with gzip.open(base/file,'rt',newline='') as f:
        for row in csv.DictReader(f):
            event=int(row['timestamp'])
            time=max(event,int(row['local_timestamp']))
            if time>stop:break
            if kind=='books':
                side_list=[]
                for s in ('bids','asks'):
                    side_list.append([[float(row[f'{s}[{i}].price']),float(row[f'{s}[{i}].amount'])]
                                       for i in range(5) if row[f'{s}[{i}].price'] and row[f'{s}[{i}].amount']])
                if any(len(v)<5 for v in side_list):continue
                r=[time,event,*side_list]
            else:
                r=[time,event,row['id'],row['side'],float(row['price']),float(row['amount'])]
            if time<start:
                prior=r
            else:
                if not subset and prior and kind=='books':
                    subset.append(prior)
                subset.append(r)
    return subset

windows=[]
for item,w in scene_anchors:
    t0=w['first_us']
    read_start=t0-1_000_000
    max_cut=t0+45_000_000
    books=[raw_clips(n,read_start,max_cut,'books') for n in item['files']]
    prints=[raw_clips(n.replace('-book5','-trades'),read_start,max_cut,'trades') for n in item['files']]
    assert all(len(a)>0 and a[0][0]<=t0<=a[-1][0] for a in books)
    windows.append({'product':item['route'],'names':[item['venue']]*3,'t0':t0,'end':max_cut,
       'trigger_window':w,'files':item['files'],'books':books,'trades':prints})
    print(item['route'],ms(t0),[len(s) for s in books],[len(s) for s in prints],flush=True)
out={'id':1204,'default_settings':data_settings['settings'],'windows':windows,'latency_us':20_000,
   'initial_plan':'Strongest chronological run per original five predeclared route-days. Tour through the published default and explicitly configured Buy-only mode with recorded books and signed prints.'}
(base/'runtime-input1204.json.gz').write_bytes(gzip.compress(json.dumps(out,separators=(',',':')).encode(),mtime=0))
