from bs4 import BeautifulSoup
from base64 import b64decode
from urllib.parse import urlparse, parse_qs, quote
import re
soup = BeautifulSoup(Path("archived-issuer-notice.html").read_bytes(), "html.parser")
urls = {}
for el in soup.find_all("a", href=True):
    label=el.get_text(" ", strip=True)
    href=el["href"]
    match=re.search(r"360057(393034|329634|756814)",href)
    if match:
        urls["issuer-followup-" + match.group(0)] = "https://fnotice.zendesk.com" + href
    if "/related/click?" in href:
        encoded=parse_qs(urlparse(href).query)["data"][0].partition("--")[0]
        decoded=b64decode(encoded)
        match=re.search(rb"/hc/zh-cn/articles/(3600[0-9]{8})-[A-Za-z0-9%-]+",decoded)
        if match:
            urls["issuer-related-" + match.group(1).decode()] = "https://fnotice.zendesk.com" + match.group(0).decode()
URLs={label: "https://web.archive.org/web/20201126210737id_/" + url for label,url in urls.items()}
with ThreadPoolExecutor(max_workers=8) as pool:
    results = dict(pool.map(fetch, URLs.items()))
receipt_path = Path("source-receipts.json")
prior = json.loads(receipt_path.read_text(encoding="utf-8"))
prior.update(results)
receipt_path.write_text(json.dumps(prior, indent=2) + "\n", encoding="utf-8")
for label, result in results.items():
    print(label, result.get("status", result.get("error")), result.get("bytes"), result.get("sha256"))
