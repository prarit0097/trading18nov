import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen, Request
from urllib.error import HTTPError, URLError
urls = {
 "pypi-kumex-python":"https://pypi.org/pypi/kumex-python/json",
 "pypi-kumex":"https://pypi.org/pypi/kumex/json",
 "pypi-kucoin-futures-python":"https://pypi.org/pypi/kucoin-futures-python/json",
 "official-futures-python-2020":"https://api.github.com/repos/Kucoin/kucoin-futures-python-sdk/commits?until=2020-05-13T00:00:00Z&per_page=3",
 "official-kumex-python-2020":"https://api.github.com/repos/Kucoin/kumex-python-sdk/commits?until=2020-05-13T00:00:00Z&per_page=3",
 "public-history-ui":"https://www.kucoin.com/markets/historydata",
}
def check(x):
 key,url=x
 try:
  with urlopen(Request(url,headers={"User-Agent":"Historical-research"}),timeout=15) as r:
   raw=r.read()
   print(key,r.status,len(raw),r.url)
  name=key+(".html" if "ui" in key else ".json")
  Path(name).write_bytes(raw)
  if key.startswith("pypi"):
   data=json.loads(raw)
   print(key, data["info"].get("project_urls"), [(v,c[0]['upload_time']) for v,c in data["releases"].items() if c][:15])
  if key.startswith("official"):
   print(key,[(j["sha"],j["commit"]["committer"]["date"]) for j in json.loads(raw)])
 except (URLError,HTTPError,TimeoutError) as e:
  print(key,type(e).__name__,str(e))
with ThreadPoolExecutor(max_workers=5) as ex:
 list(ex.map(check,urls.items()))
