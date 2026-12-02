notice_path = "/hc/zh-cn/articles/360049970774-" + "%E5%90%88%E7%BA%A6%E4%BA%A4%E6%98%93%E5%80%BA%E5%8A%A1%E8%A7%A3%E9%94%81%E6%96%B9%E6%A1%88%E5%85%AC%E5%91%8A"
notice_url = "https://fnotice.zendesk.com" + notice_path
URLs = {
    "july-fmex-report": "https://okuribitoya.net/exchange/fcoin/",
    "july-issuer-notice-image": "https://okuribitoya.net/wp-content/uploads/2020/07/47eeaf09a279774953e92d94631b0d31.jpg",
    "july-fmex-trading-image": "https://okuribitoya.net/wp-content/uploads/2020/07/9790330048386df8857480371de7274e.jpg",
    "july-issuer-notice-live": notice_url,
    "wayback-july-issuer-notice": "https://archive.org/wayback/available?" + urlencode({"url": notice_url, "timestamp": "20200720"}),
    "wayback-july-issuer-short": "https://archive.org/wayback/available?" + urlencode({"url": "https://fnotice.zendesk.com/hc/zh-cn/articles/360049970774", "timestamp": "20200720"}),
    "common-crawl-fmex-site-control": "https://index.commoncrawl.org/CC-MAIN-2020-29-index?" + urlencode({"url": "fmex.com/*", "output": "json"}),
    "common-crawl-2020-45": "https://index.commoncrawl.org/CC-MAIN-2020-45-index?" + urlencode({"url": "api.fmex.com/v2/market/*", "output": "json"}),
}
with ThreadPoolExecutor(max_workers=8) as pool:
    results = dict(pool.map(fetch, URLs.items()))
receipt_path = Path("source-receipts.json")
prior = json.loads(receipt_path.read_text(encoding="utf-8"))
prior.update(results)
receipt_path.write_text(json.dumps(prior, indent=2) + "\n", encoding="utf-8")
for label, result in results.items():
    print(label, result.get("status", result.get("error")), result.get("bytes"), result.get("sha256"))
