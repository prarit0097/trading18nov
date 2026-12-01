from urllib.request import Request,urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError,URLError
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
base="https://www.pcclean.io"
public="https://web.archive.org/cdx/search/cdx"
paths={
 "public-wpdm-record":f"{base}/wp-json/wp/v2/wpdmpro/23363",
 "public-attachment-search":f"{base}/wp-json/wp/v2/media?"+urlencode({"search":"okex","per_page":20}),
 "public-article-search":f"{base}/wp-json/wp/v2/search?"+urlencode({"search":"OKEx跨期对冲","per_page":15}),
 "wayback-wpdm-root":public+"?"+urlencode({"url":"www.pcclean.io/wp-json/wp/v2/wpdmpro/23363","output":"json"}),
 "wayback-201907-zip":public+"?"+urlencode({"url":"www.pcclean.io/wp-content/uploads/2019/07/*","output":"json","filter":"mimetype:application/zip","collapse":"urlkey","limit":50}),
 "wayback-201907-wpdm-zip":public+"?"+urlencode({"url":"www.pcclean.io/wp-content/uploads/wpdm-files/*","output":"json","filter":"mimetype:application/zip","collapse":"urlkey","limit":50}),
}
for crawl in ('2019-35','2019-43','2021-04'):
 paths[f'cc-{crawl}-zip']=f'https://index.commoncrawl.org/CC-MAIN-{crawl}-index?'+urlencode(
  {"url":"*.pcclean.io/wp-content/uploads/wpdm-files/*","output":"json","filter":"mime:application/zip","limit":40})
def fetch(item):
 tag,url=item
 try:
  with urlopen(Request(url,headers={"User-Agent":"Historical research"}),timeout=20) as r:
   response=r.read(524288)
   status=r.status
 except HTTPError as e:
  response=e.read(65536)
  status=e.code
 except (URLError,TimeoutError) as e:
  return {"source":tag,"url":url,"error":type(e).__name__}
 file=Path(tag+".txt")
 file.write_bytes(response)
 print(tag,status,len(response),response[:70],flush=True)
 return {"source":tag,"url":url,"status":status,"file":file.name,"bytes":len(response)}
with ThreadPoolExecutor(max_workers=5) as pool:
 rows=list(pool.map(fetch,paths.items()))
Path('template-endpoint-receipts.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
