from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
import requests

ROOT = Path(__file__).resolve().parent
A = ROOT / "public"
J = json.loads((ROOT / "probe-manifest.json").read_text(encoding="utf8"))
LINKS = J["faq-en.html"]["image_candidates"]
def save(item):
    index, url = item
    response = requests.get(url, timeout=(10, 25))
    response.raise_for_status()
    content = response.content
    assert content[:8] == b"\x89PNG\r\n\x1a\n"
    filename = f"faq-{index:02}.png"
    (A / filename).write_bytes(content)
    return filename, {"uri": url, "sha256": sha256(content).hexdigest(), "size": len(content)}
if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=6) as pool:
        data = dict(pool.map(save, enumerate(LINKS, 1)))
    (ROOT / "faq-images6162.json").write_text(json.dumps(data, indent=2)+"\n", encoding="utf8")
    print(len(data), sum(v["size"] for v in data.values()))
