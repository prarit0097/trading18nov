import json
import re
import urllib.request
from pathlib import Path

here=Path(__file__).resolve().parent
repos=['bnvnvnv/fmzstrategies','hyxxsfwy/FMZ-Strategies','fmzquant/strategies']
for i,repo in enumerate(repos):
    api=f'https://api.github.com/repos/{repo}'
    try:
        ref=json.load(urllib.request.urlopen(api+'/commits/master',timeout=10))['sha']
        tree=json.load(urllib.request.urlopen(api+f'/git/trees/{ref}?recursive=1',timeout=15))
    except Exception as e:
        print(repo, type(e).__name__, str(e))
        continue
    result=[row for row in tree['tree'] if re.search(r'海龟汤|botvs.?tools|alinwo|157372',row['path'],re.I)]
    print(repo, ref, len(tree['tree']), len(result))
    (here/f'repo-mirror-{i}.json').write_text(json.dumps({'repo':repo,'ref':ref,'tree_size':len(tree['tree']),'matches':result},ensure_ascii=True,indent=2)+'\n')
