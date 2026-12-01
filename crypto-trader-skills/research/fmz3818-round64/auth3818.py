import hashlib,json,re
from pathlib import Path
p=Path(__file__).parent
for doc,page,function in [('3818.md','author-288559.html','createNet'),('template-276298.md','template-276298.html','createBaseEx')]:
    html=(p/page).read_text(encoding='utf-8')
    target=f'function {function}('
    i=html.rfind(target)
    j=html.rfind('window.__reactRouterContext.streamController.enqueue(',0,i)
    start=html.find('(',j)+1
    outer,_=json.JSONDecoder().raw_decode(html[start:])
    loc=outer.find(target)
    all_fields=[]
    for match in re.finditer(r'\[\d+,\{',outer[:max(0,loc)+100]):
        try:
            x,n=json.JSONDecoder().raw_decode(outer[match.start():])
            all_fields.append(x)
        except json.JSONDecodeError: pass
    stream=json.loads(outer.strip())
    i=next(i for i,x in enumerate(stream) if isinstance(x,str) and target in x)
    source=stream[i]
    snap=re.search(r'^```\s*javascript\n([\s\S]*?)^```\s*$',(p/doc).read_text(encoding='utf-8'),re.M)[1]
    norm=lambda s:'\n'.join(line.rstrip() for line in s.strip().splitlines())
    print(doc,'publisher bytes normalized exact',norm(snap)==norm(source),hashlib.sha256(snap.encode()).hexdigest(),hashlib.sha256(source.encode()).hexdigest())
    if 'hedgeAmount' in source:
        for x in stream:
            if isinstance(x,str) and x!=source and 'hedgeAmount' in x and 'strFarContractType' in x:
                print('published fields',x[:700])
    assert norm(snap)==norm(source)
