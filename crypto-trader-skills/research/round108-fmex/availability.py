sources = json.loads(Path("source-receipts.json").read_text(encoding="utf-8"))
URLs = {}
for idx in ("issuer-related-360050591914", "issuer-followup-360057393034"):
    original = sources[idx]["url"].partition("id_/")[2]
    URLs[f"availability-{idx}"] = "https://archive.org/wayback/available?" + urlencode({"url": original, "timestamp":"20201126"})
with ThreadPoolExecutor(max_workers=2) as pool:
    sources.update(dict(pool.map(fetch, URLs.items())))
Path("source-receipts.json").write_text(json.dumps(sources, indent=2) + "\n", encoding="utf-8")
for label in URLs:
    item = sources[label]
    print(label, item.get("status", item.get("error")), item.get("sha256"), Path(item["path"]).read_text() if "path" in item else "")
