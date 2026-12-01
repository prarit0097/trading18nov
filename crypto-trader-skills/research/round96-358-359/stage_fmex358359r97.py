import ast, hashlib, json, re
from pathlib import Path
from bs4 import BeautifulSoup

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def extract_js(document):
    text = document.read_text(encoding='utf-8')
    return re.search(r'```\s*javascript\s*\n(.*?)\n```', text, re.I | re.S)[1]

sources = {'358-pinned':'../../round64/fmex358_359/358.md',
           '359-pinned':'../../round64/fmex358_359/359.md',
           '359-legacy':'../../round70/fmex358/359-276639d2f093ece1c8d933c9368b87985cbf2fdb.md'}
fixtures = {'sources':{}, 'book':{}}
for key, filename in sources.items():
    p = Path(filename)
    js = Path(key+'.js')
    js.write_text(extract_js(p), encoding='utf-8', newline='\n')
    fixtures['sources'][key] = {'document':filename, 'document_sha256':sha(p), 'code_sha256':sha(js)}
official = Path('../../round96/fmex10-11/official-fmex-doc-2020.html')
soup = BeautifulSoup(official.read_bytes(), 'html.parser', from_encoding='utf-8')
blocks = [p.get_text().strip() for p in soup.find_all('pre')]
samples = {'initial':'\"seq\":1809245699', 'update':'\"seq\":1809245710',
           'independent_market_fill':'849758102002',
           'independent_position_update':'1580802507401',
           'independent_maker_fill':'1.8540625233156'}
for key, match in samples.items():
    b = next(x for x in blocks if match in x)
    if key == 'independent_maker_fill':
        fixtures['book'][key] = ast.literal_eval(b)
    else:
        clean = chr(34).join(b.split(chr(8221)))
        clean = re.sub(r'#.*', '', clean)
        fixtures['book'][key] = json.loads(clean)
fixtures['book']['issuer_html_sha256'] = sha(official)
fixtures['book']['issuer_url'] = 'https://web.archive.org/web/20200311155348id_/https://developer.fmex.com/zh.html'
guide = Path('pub-5843.html')
author = BeautifulSoup(guide.read_bytes(),'html.parser',from_encoding='utf-8').get_text(' ',strip=True)
fixtures['issuer_terms_review'] = {'url':'https://www.fmz.com/digest-topic/5843',
                                   'publication_html_sha256':sha(guide),
                                   'primary_text_present':{x:x in author for x in ['1/288','1/100','1/4','1/40','1/50','随机选取']}}
Path('fixtures358359r97.json').write_text(json.dumps(fixtures,indent=2)+'\n',encoding='utf-8')


