from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

URLs = {
    "coingecko-cassette-history": "https://api.github.com/repos/coingecko/cryptoexchange/commits?" + urlencode({"path": "spec/cassettes/vcr_cassettes/Fmex", "per_page": 100}),
    "cpp-sibling-source-tree": "https://api.github.com/repos/test-scenarios/boost_beast_websocket_echo/git/trees/blog-2020-09-step-3?recursive=1",
    "chaincatcher-restart-report": "https://www.chaincatcher.com/article/2058477",
    "fmz-rank-policy": "https://www.fmz.com/digest-topic/5843",
    "sina-august-report": "https://finance.sina.com.cn/roll/2020-08-03/doc-iivhvpwx9007158.shtml",
    "panews-march-founder-notice": "https://www.panewslab.com/zh/articles/1583501756646035",
}
for month in ("29", "40", "50"):
    URLs[f"common-crawl-2020-{month}"] = f"https://index.commoncrawl.org/CC-MAIN-2020-{month}-index?" + urlencode({"url":"api.fmex.com/v2/market/*", "output": "json"})

def fetch(entry):
    label, url = entry
    result = {"url": url}
    try:
        try:
            response = urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "*/*"}), timeout=15)
        except HTTPError as error:
            response = error
        with response:
            payload = response.read()
            file = Path(label + ".body")
            file.write_bytes(payload)
            result.update(status=response.status, final_url=response.url, content_type=response.headers.get("Content-Type"),
                          bytes=len(payload), sha256=sha256(payload).hexdigest(), path=file.name)
    except (URLError, TimeoutError, OSError) as error:
        result.update(error=str(error))
    return label, result

with ThreadPoolExecutor(max_workers=8) as pool:
    results = dict(pool.map(fetch, URLs.items()))
Path("source-receipts.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
for label, result in results.items():
    print(label, result.get("status", result.get("error")), result.get("bytes"), result.get("sha256"))
