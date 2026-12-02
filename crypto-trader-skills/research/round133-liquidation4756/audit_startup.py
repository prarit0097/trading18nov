from collections import Counter
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import json
import re
import sys

root = Path(__file__).resolve().parent
archive_folder, prior_report = map(Path, sys.argv[1:])
previous = json.loads(prior_report.read_bytes())
startup = json.loads((root / "startup-proof.json").read_bytes())

def sha(raw):
    return sha256(raw).hexdigest()

symbols = ("GetPrecision", "GetPricePrecision", "GetAmountPrecision", "GetPosByDirection",
           "CancelAllOrder", "CloseAmount")
namespace = re.compile(
    rb'(?:\$\s*\.\s*|\$\s*\[\s*["\x27])(' + b'|'.join(s.encode() for s in symbols)
    + rb')(?:["\x27]\s*\])?\s*='
)
release_ids = ("0266943430b105e721102c86baf5eaa86895e40d", "7853bb2bf262c4567ac238d3552d97f0e50cb801")
scans = {}
for release, file in zip(release_ids, ("official-strategies-2021.zip", "official-strategies-pinned.zip"), strict=True):
    path = archive_folder / file
    proof = previous["official_archives"][release]
    assert sha(path.read_bytes()) == proof["sha256"]
    identifiers = Counter()
    exported = Counter()
    hits = []
    with ZipFile(path) as z:
        files = [f for f in z.infolist() if not f.is_dir()]
        assert len(files) == proof["members_scanned"]
        for entry in files:
            data = z.read(entry)
            identifiers.update(word for word in symbols if re.search(rb'\b'+word.encode()+rb'\b', data))
            exports = sorted({word.decode() for word in namespace.findall(data)})
            exported.update(exports)
            if exports:
                links = re.findall(rb'https://www\.fmz\.com/strategy/[0-9]+', data)
                hits.append({"file":entry.filename.split("/",1)[-1],"sha256":sha(data),
                             "exports":exports, "strategy_url":links[-1].decode() if links else None})
    assert not ({"CloseAmount","CancelAllOrder","GetPosByDirection"} & exported.keys())
    scans[release] = {"archive_url":proof["url"],"archive_sha256":proof["sha256"],"members":len(files),
                      "literal_identifier_file_counts":dict(sorted(identifiers.items())),
                      "matching_assignment_export_counts":dict(sorted(exported.items())),"matching_assignment_files":hits}

release = scans[release_ids[0]]
later = scans[release_ids[1]]
assert release["matching_assignment_export_counts"]=={"GetAmountPrecision":1,"GetPricePrecision":1}
assert later["matching_assignment_export_counts"]=={"GetAmountPrecision":1,"GetPricePrecision":1,"GetPrecision":1}
meta = {hit["strategy_url"]: hit for hit in later["matching_assignment_files"]}
assert set(meta)=={"https://www.fmz.com/strategy/108887","https://www.fmz.com/strategy/372101"}
def lookup(url, signature):
    receipt = meta[url]
    with ZipFile(archive_folder/"official-strategies-pinned.zip") as z:
        data=z.read(release_ids[1].join(("strategies-","/"))+receipt["file"])
    assert sha(data)==receipt["sha256"] and signature.encode() in data
lookup("https://www.fmz.com/strategy/108887","$.GetAmountPrecision = function (jiaoyisuo, bidui)")
lookup("https://www.fmz.com/strategy/108887","$.GetPricePrecision = function (jiaoyisuo, bidui)")
lookup("https://www.fmz.com/strategy/372101","$.GetPrecision = function(depth)")
assert len(startup["startup_checks"])==12
assert all("Dial" not in {call[0] for call in check["calls"]} for check in startup["startup_checks"])
doc={"id":4756,"round":133,"coverage":[[4756,"Pending · original startup template blocks every dated market lane",
      "The pinned JavaScript requires three template exports before dialing any market stream. The 2021 FMZ archive offers only two same-named precision functions with incompatible arguments. A later GetPrecision export takes a depth object and postdates the original. The embedded linear aliases cannot bind coin collateral. The inverse aliases under the public default can bind collateral but dial the separate USD-M signal."]],"results":[],
     "source":"https://www.fmz.com/strategy/323894","source_javascript_sha256":startup["source_javascript_sha256"],
     "startup_proof_sha256":sha((root/"startup-proof.json").read_bytes()),
     "startup_scope": "The exact program stops on GetPrecision before Dial, market/account calls and the first scheduled decision for all four aliases. Supplying only one and then two predecessor exports as diagnostic no-ops separately proves the next awaited export. No tape was fed or simulated as empty.",
     "balance_stream_routes":startup["routes"],
     "archive_scans":scans,
     "template_candidate_notes": [
        {"url":"https://www.fmz.com/strategy/108887","published_date":"2018-07-29","limits":"The exported precision methods require exchange and pair arguments. The published defaults concern Huobi/OKEx support, and the #4756 calls pass one currency string."},
        {"url":"https://www.fmz.com/strategy/372101","published_date":"2022-07-05","limits":"The export expects a depth object, while the caller supplies an exchange handle. The publication follows the 2021 release."},
        {"url":"https://www.fmz.com/strategy/301620","limits":"2021 same-author companion used linear BTC in its own backtest and does not supply any of the six helpers or authorize #4756 cross-settlement liquidation signals."}],
     "issuer_refs":["https://www.binance.com/en/support/announcement/detail/bcc9e902421a46398771c5f15f550685",
                     "https://www.binance.com/en/support/announcement/detail/5b006e97f5b8434f98f86d7e0be4e6c7"],
     "remaining":"Original exact startup and reversal helper binding plus date-matched authorization for the signal/settlement mapping, or a different authenticated author revision. A missing feed or constructor abort supplies no historical zero-order performance."
}
output = root / "round133-4756-startup-boundary.json"
output.write_text(json.dumps(doc,indent=2,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
print(output,sha(output.read_bytes()))
