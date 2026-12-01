import json
import re
from pathlib import Path

p=Path(__file__).resolve().parent
for name in ['publisher.body','public-copy.body','public-editor.body']:
    html=(p/name).read_text(encoding='utf-8')
    packets=re.findall(r'\.enqueue\(("(?:\\.|[^"\\])*")\)',html,re.S)
    data=''.join(json.loads(part) for part in packets)
    root=json.JSONDecoder().raw_decode(data.lstrip())[0]
    print(name,'nodes',len(root),'first',str(root[0])[:375], 'keys', [x for x in root if isinstance(x,str) and x in ('loaderData','actionData','errors','redirect','template','templates','content','code','strategy','is_deleted','manual','method','status')])
    for i, item in enumerate(root):
        if isinstance(item,str) and (item in ('redirect','strategy','login','code','templates') or ('sign-in' in item.lower() or 'copy-strategy' in item.lower()) and len(item)<260):
            print(i,item if '\n' not in item else item.splitlines()[0])
    def decode(encoded,depth=0):
        def resolve(i):
            return decode(root[i],depth+1) if isinstance(i,int) and 0<=i<len(root) and depth<12 else None
        if isinstance(encoded,dict):
            return {root[int(k[1:])]:resolve(v) for k,v in encoded.items() if k.startswith('_')}
        if isinstance(encoded,list):
            return [resolve(v) for v in encoded]
        return encoded
    a=decode(root[0])
    for k,v in a['loaderData'].items():
        if not isinstance(v,dict): continue
        print('loader',k,'keys',sorted(v))
        for n in ('strategy','redirect','content','target','to','requireLogin','strategyData','template','ref','id','action','formAction'):
            if n not in v: continue
            z=v[n]; print('payload',n,'keys' if isinstance(z,dict) else 'value',sorted(z) if isinstance(z,dict) else str(z)[:80])
        if 'strategy' in v:
            item=v['strategy']
            for field in ('args','meta','manual','id','public','username','profile'):
                print('field',field,str(item.get(field))[:180])
            source=item.get('source')
            print('source shape',type(source).__name__,list(source) if isinstance(source,dict) else len(source or ''))
    print('route branches',[route.get('id') for route in root if isinstance(route,dict) and 'id' in route][:6])
    for k in a.get('loaderData',{}):
        if k!='root': print(k)
