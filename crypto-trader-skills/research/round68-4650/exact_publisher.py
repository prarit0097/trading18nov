from html.parser import HTMLParser
from pathlib import Path
from hashlib import sha256
import re, json

class Pre(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_pre = False
        self.blocks = []
    def handle_starttag(self, tag, attrs):
        if tag == "pre":
            self.in_pre = True
            self.blocks.append("")
    def handle_endtag(self, tag):
        if tag == "pre":
            self.in_pre = False
    def handle_data(self, data):
        if self.in_pre:
            self.blocks[-1] += data

current = Path("publisher.html").read_text(encoding="utf-8")
canonical = Path("4650.md").read_text(encoding="utf-8")
capture = Path("publisher-2023.html").read_text(encoding="utf-8")
archiver = Pre()
archiver.feed(capture)
archived = next(b for b in archiver.blocks if b.startswith("/*backtest")).strip()
pinned = re.search(r"```pine\n(.*?)\n```", canonical, re.S)
if pinned is None:
    pinned = re.search(r"```[ \w]*\n(/\*backtest.*?)\n```", canonical, re.S)
assert pinned, canonical[-3000:-2900]
original = pinned[1].strip()
compare = lambda x: "\n".join(line.rstrip() for line in x.splitlines()).strip()
print(json.dumps({
 "archive_chars": len(archived),
 "pinned_chars": len(original),
 "archive_and_pinned_canonical_equal": compare(archived) == compare(original),
 "first_source_hash": sha256(compare(archived).encode()).hexdigest(),
 "pinned_source_hash": sha256(compare(original).encode()).hexdigest(),
 "original_image_in_archive": "d761aeb2d9d27ca74e.png" in capture,
 "current_image_in_publisher": "d761aeb2d9d27ca74e.png" in current,
}, indent=2))
assert compare(archived) == compare(original)
Path("publisher-2023.pine").write_bytes(archived.encode())
