"""Reconcile three archived FMZ exchange presets against the BTC/ETH-base campaign."""

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import unquote
from urllib.request import Request, urlopen
from zipfile import ZipFile

PUBLISHERS = {5144: "116289", 2132: "472020", 5684: "293373"}
OPTIONS = {
    5144: [{"eid": "Huobi", "currency": "LTC_BTC", "stocks": 0}],
    2132: [
        {"eid": "Binance", "currency": "TRB_USDT"},
        {"eid": "OKX", "currency": "TRB_USDT"},
    ],
    5684: [{"eid": "Futures_Binance", "currency": "EOS_USDT", "balance": 1000}],
}
REASONS = {
    5144: "Saved grid operates on Huobi LTC/BTC from 2018-08-01 to 2018-09-01. BTC funds the LTC inventory as quote currency. Neither the publisher page nor pinned source identifies an alternate BTC/ETH-base market.",
    2132: "The publisher's saved cross-venue strategy is TRB/USDT spot on both Binance and OKX. The archived preset uses 20/100/800 base-unit sizing thresholds. The pinned publication provides no BTC/ETH-base preset.",
    5684: "The pinned publisher backtest trades Binance EOS/USDT perpetual, and the description names CHR for the historical live anecdote. The archived EOS preset carries an absolute 0.03 price-distance input and three-decimal precision. The available publication supplies no BTC/ETH-base preset.",
}


def sha(data):
    return sha256(data).hexdigest()


def fetch(public):
    try:
        with urlopen(
            Request(public, headers={"User-Agent": "Mozilla/5.0"}), timeout=20
        ) as response:
            raw = response.read(2_000_001)
            assert 0 < len(raw) < 2_000_000 and response.status == 200
            return 200, raw
    except HTTPError as error:
        if error.code != 404:
            raise
        return 404, None


def main(manifest, archive, output):
    catalogue = {r["id"]: r for r in json.loads(manifest.read_bytes())["disposition"]}
    scope_pattern = re.compile(r"(?m)^exchanges: (.+)$")
    source_pattern = re.compile(
        r"(?ms)^> Source \(.*?\)\s*^\x60{3}[^\n]*\n(.*?)^\x60{3}"
    )
    separator = "/blob/"
    records = []
    coverage = []
    public_urls = {
        strategy: f"https://www.fmz.com/strategy/{page}"
        for strategy, page in PUBLISHERS.items()
    }
    with ThreadPoolExecutor(max_workers=3) as pool:
        captures = dict(
            zip(public_urls, pool.map(fetch, public_urls.values()), strict=True)
        )
    with ZipFile(archive) as z:
        for strategy, configured in OPTIONS.items():
            row = catalogue[strategy]
            url = row["source"]
            pinned_path = "strategies-" + unquote(url.split(separator, 1)[1])
            raw = z.read(pinned_path)
            assert sha(raw) == row["pinned_document_sha256"]
            document = raw.decode()
            (source,) = source_pattern.findall(document)
            (saved_scope,) = scope_pattern.findall(source)
            assert json.loads(saved_scope) == configured
            assert not any(
                item["currency"].split("_")[0] in ("BTC", "ETH") for item in configured
            )
            assert not re.search(r"(?i)\b(?:BTC|ETH)_[A-Z]+|SetCurrency\(", source)
            public = public_urls[strategy]
            assert (
                re.findall(r"(?m)^https://www\.fmz\.com/strategy/\d+\s*$", document)[
                    -1
                ].strip()
                == public
            )
            status, capture = captures[strategy]
            if capture is not None:
                text = capture.decode()
                assert all(item["currency"] in text for item in configured)
            if strategy == 2132:
                assert all(
                    literal in source
                    for literal in (
                        "minAmount = 20",
                        "maxDeltaAmount = 100",
                        "safeAmount = 800",
                    )
                )
            if strategy == 5684:
                assert "跑CHR" in document and status in (200, 404)
                assert "|Q|0.03|" in document and "|CV|3|" in document
                assert "position[0].Price+Q" in source
            else:
                assert status == 200
            records.append(
                {
                    "id": strategy,
                    "pinned_source_url": url,
                    "publisher_url": public,
                    "pinned_document_sha256": sha(raw),
                    "pinned_executable_sha256": sha(source.encode()),
                    "publisher_status": status,
                    "publisher_html_sha256": sha(capture) if capture else None,
                    "configured_exchange_presets": configured,
                    "authored_base_assets": sorted(
                        {x["currency"].split("_")[0] for x in configured}
                        | ({"CHR"} if strategy == 5684 else set())
                    ),
                    "campaign_result": REASONS[strategy],
                }
            )
            coverage.append(
                [
                    strategy,
                    "Excluded · authored market outside BTC/ETH base",
                    REASONS[strategy],
                ]
            )
    report = {
        "schema": "Pinned FMZ authored market scope verification",
        "coverage": coverage,
        "results": [],
        "original_scope_records": records,
        "archive_sha256": sha(archive.read_bytes()),
        "source_verifier_sha256": sha(Path(__file__).read_bytes()),
    }
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print("Report SHA256", sha(output.read_bytes()))
    for source in records:
        print(
            source["id"], source["pinned_executable_sha256"], source["publisher_status"]
        )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
