from pathlib import Path
from bs4 import BeautifulSoup
import hashlib,json,re
p=Path(__file__).resolve().parent


def open_tv(name,uid):
    data=BeautifulSoup((p/name).read_text(encoding='utf-8'),'html.parser')
    page=[v['ssrIdeaData'] for x in data.find_all('script',type='application/prs.init-data+json') for v in json.loads(x.string or x.get_text()).values() if isinstance(v,dict) and 'ssrIdeaData' in v]
    assert len(page)==1 and page[0]['uuid']==uid
    return page[0]['script']['content']

result={}
for stem,uid in [('pc-security','00jFIl5w'),('pc-mtf','90mqACUV')]:
    name=stem+'.html'
    script=open_tv(name,uid)
    dest=p/(stem+'.pine')
    dest.write_bytes(script.encode('utf-8'))
    lines=[j for j in script.splitlines() if re.search(r'^f_security\(|^f_multipleOfRes\(|^f_resInMinutes\(',j)]
    print(stem,len(script),lines)
    result[stem]={'uuid':uid,'document_sha256':hashlib.sha256((p/name).read_bytes()).hexdigest(),
                  'source_sha256':hashlib.sha256(dest.read_bytes()).hexdigest(),'function_headers':lines}
(p/'lineage2823.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
