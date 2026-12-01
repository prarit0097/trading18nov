import hashlib
import json
import re
from pathlib import Path

HERE=Path(__file__).resolve().parent
p=HERE/'published5211.html'
s=p.read_text(encoding='utf-8')
chunks=re.findall(r'\.enqueue\(("(?:\\.|[^"\\])*")\)',s,re.S)
root=json.JSONDecoder().raw_decode(''.join(json.loads(token) for token in chunks).lstrip())[0]

def decode(o,n=0):
    def ref(i): return decode(root[i],n+1) if isinstance(i,int) and 0<=i<len(root) and n<9 else None
    if isinstance(o,dict): return {root[int(k[1:])]:ref(i) for k,i in o.items() if k.startswith('_')}
    if isinstance(o,list): return [ref(x) for x in o]
    return o

page=next(v for v in decode(root[0])['loaderData'].values() if isinstance(v,dict) and isinstance(v.get('strategy'),dict))
a=page['strategy']
assert a['id']==436221
source=a['source']
assert 'strategy(' in source and 'commission_value=0.07' in source
(HERE/'source5211.pine').write_bytes(source.encode('utf-8'))
result={'html_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),
        'pine_source_sha256':hashlib.sha256(source.encode()).hexdigest(),
        'username':a['username'],'id':a['id'],'last_modified':a['last_modified'],'date':a['date'],
        'args':a['args'],'meta':a['meta'],'manual_text_length':len(a['manual'] or ''),'fields':sorted(a)}
(HERE/'published-meta.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(result)
