"""Check public #1201 publication and derivative catalogue assets for a score series."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from hashlib import sha256
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import struct
from urllib.request import Request, urlopen
from zlib import crc32

SOURCES = {
    "publisher-current.html": "https://www.fmz.com/strategy/201665",
    "author-chart.png": "https://www.fmz.com/upload/asset/2440e3472cba14cd778.png",
    "author-provider.png": "https://www.fmz.com/upload/asset/18bc0cc19ceb00d6bc9.png",
    "catalogue-strategy.html": "https://blog.simonliu.cn/html/strategies/en/strategies/s-c9937155/",
    "datadata-zero.html": "https://www.datadata.com/1285055670",
    "datadata-kline.html": "https://www.datadata.com/queries/fzv7-CXRUHGbuN5JeZ8hDirZ2n",
}


class Page(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.links = []
        self.script = []
        self.visible = []
        self.tags = []
        self.inscript = False
        self.instyle = False
        self.feed(body)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.inscript |= tag == "script"
        self.instyle |= tag == "style"
        if tag == "a":
            self.links.extend(v for k,v in attrs if k in {"href","data-src"} and v)

    def handle_endtag(self, tag):
        if tag == "script":
            self.inscript = False
        if tag == "style":
            self.instyle = False

    def handle_data(self, data):
        if self.inscript:
            self.script.append(data)
        elif not self.instyle:
            self.visible.append(data)

    def visible_text(self):
        return " ".join(" ".join(self.visible).split())


def fetch_one(item, root):
    name,url = item
    path = root / name
    if not path.exists():
        with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}),timeout=20) as response:
            body = response.read(3_000_001)
            assert response.status == 200 and len(body) <= 3_000_000
        path.write_bytes(body)
    raw = path.read_bytes()
    return name, raw, {"url":url,"sha256":sha256(raw).hexdigest(),"bytes":len(raw)}


def raster_structure(raw):
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    counts = {}
    pos = 8
    width,height = struct.unpack(">II",raw[16:24])
    while pos < len(raw):
        size = struct.unpack(">I",raw[pos:pos+4])[0]
        name = raw[pos+4:pos+8].decode("ascii")
        limit = pos+8+size
        assert limit+4 <= len(raw)
        assert crc32(raw[pos+4:limit]) == struct.unpack(">I",raw[limit:limit+4])[0]
        counts[name] = 1 + counts.get(name,0)
        pos = limit+4
        if name == "IEND":
            break
    assert set(counts) == {"IHDR","IDAT","IEND"} and pos == len(raw)
    return {"dimensions":[width,height],"crc_checked_chunks_by_type":counts,
            "bytes_after_IEND":len(raw)-pos,"ancillary_chunks":0}


def report(args):
    with ThreadPoolExecutor(max_workers=5) as workers:
        fetched = list(workers.map(lambda item: fetch_one(item,args.root),SOURCES.items()))
    raw = {name:body for name,body,_ in fetched}
    receipts = {name:receipt for name,_,receipt in fetched}
    publisher = Page(raw["publisher-current.html"].decode("utf-8"))
    mirror = Page(raw["catalogue-strategy.html"].decode("utf-8"))
    datadata = {name:Page(raw[name].decode("utf-8")).visible_text()
                for name in ("datadata-zero.html","datadata-kline.html")}
    stream = next(x for x in publisher.script if "streamController.enqueue" in x)
    quote = re.search(r'streamController\.enqueue\(("(?:[^"\\]|\\.)*")\)',stream)[1]
    payload = json.loads(json.loads(quote))
    marker = payload.index("404")
    assert re.fullmatch(r"20\d\d-\d\d-\d\d \d\d:\d\d:\d\d",payload[marker+1])
    assert datetime.fromisoformat(payload[marker+1]).year == 2022
    published_argus = [v for v in payload if isinstance(v,str) and "/API/Argus/history" in v]
    assert len(published_argus) == 1
    assert not any(v in {"chartData","sharedBacktest","dataSet","scoreHistory"}
                   for v in payload if isinstance(v,str))
    shared_images = [v for v in publisher.links if v.startswith("/upload/asset/")]
    assert len(shared_images) == 2 and all(".png" in x for x in shared_images)
    structured_attachment = re.compile(r"\.(?:csv|json|xlsx|tsv|zip|parquet)(?:[?#]|$)",re.I)
    pub_structured = [v for v in publisher.links if structured_attachment.search(v)]
    mirror_structured = [v for v in mirror.links if structured_attachment.search(v)]
    assert not pub_structured and not mirror_structured
    assert "/API/Argus/history" in unescape(raw["catalogue-strategy.html"].decode("utf-8"))
    assert "https://www.fmz.com/strategy/201665" in mirror.links
    assert "kline show" in datadata["datadata-zero.html"]
    assert "crypto tick" in datadata["datadata-zero.html"]
    assert "Argus" not in " ".join(datadata.values())
    report = {"strategy_id":1201,"results":[],
              "coverage":[[1201,"Pending · public chart and catalogue contain no Argus score series",
                           "The FMZ serialized publication and secondary catalogue expose only the strategy and two raster illustrations. The original PNG chunks have no ancillary payload. A March 2022 reader reports 404, and the public Datadata query and trade-tick schema do not identify legacy Argus scores. Exact hourly observations and arrival times remain unrecovered."]],
              "receipts":receipts,
              "publication":{"strategy_fmz_id":201665,"share_assets":shared_images,
                             "structured_attachments":pub_structured,"argus_history_string_count":len(published_argus),
                             "public_404_reader_timestamp":payload[marker+1],
                             "timestamp_timezone":"FMZ display timezone unverified",
                             "comment_scope":"Public reader report without diagnostic context; it does not identify first outage."},
              "raster_checks":{name:raster_structure(raw[name]) for name in ("author-chart.png","author-provider.png")},
              "secondary_catalogue":{"attributed_to_fmz_original":True,"structured_attachments":mirror_structured,
                                     "source_repeats_history_request":True},
              "datadata_route":{"same_public_display_name":"Zero","same_identity_established":False,
                                "public_query":"kline show","public_datasource":"crypto tick",
                                "public_datasource_url":"https://www.datadata.com/datasources/a030-tick",
                                "public_schema_witness":"Rendered public page; a direct raw fetch was rate limited.",
                                "columns":["timestamp","symbol","event","data"],
                                "event_values":["depth","trades"],"public_tables_group":"Binance/OKX market feeds",
                                "legacy_argus_score_found":False},
              "qualification_boundary":"Require exact original BTC probabilities for the 2019-10-01–2020-04-21 replay plus provider availability or capture time, separate from last-news time. No Wayback host probe was repeated."}
    p=args.root/"fmz-native-round113-1201-argus-public-assets.json"
    p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
    print(p.name,sha256(p.read_bytes()).hexdigest())


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("root",type=Path)
    report(parser.parse_args())

