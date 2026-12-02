"""Verify dated chart identity, checked captures and the preserved FMZ source."""

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image


SOURCE = "https://www.fmz.com/strategy/430572"
ARCHIVE_TIME = "20181203155522"
IMAGE_URL = "https://s3.tradingview.com/6/6VfA6sTZ_mid.png"
ARCHIVED_HASH = "44b2e33b302d95aad4e4c9d91e84839257b3b92ee11d9655bb7939484e3af61e"
SOURCE_HASH = "dcff70ee9a791c692b4a102b90ef28f0f5b7ee8336442bc0db7b8b61925ab070"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", type=Path)
    parser.add_argument("pinned_fmz_source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    captures = args.captures
    receipts = json.loads((captures / "public-asset-receipts.json").read_bytes())
    for item in receipts:
        payload = captures / (item["name"] + ".body")
        assert payload.stat().st_size == item["bytes"], payload
        assert sha(payload) == item["sha256"], payload

    chart = captures / f"{ARCHIVE_TIME}-archived-mid.png"
    assert sha(chart) == ARCHIVED_HASH
    with Image.open(chart) as image:
        assert image.format == "PNG" and image.size == (932, 550)

    index = json.loads((captures / "archive-images.body").read_bytes())
    assert [ARCHIVE_TIME, IMAGE_URL, "200"] in index
    assert sha(captures / "image-mid.body") != ARCHIVED_HASH
    assert sha(args.pinned_fmz_source) == SOURCE_HASH
    pinned = args.pinned_fmz_source.read_text(encoding="utf-8")
    assert 'shorttitle = "ZZ str 1.0"' in pinned
    assert "//@version=2" in pinned and "request.security(syminfo.tickerid, tf, zigzag())" in pinned
    assert 'strategy.entry("Short", strategy.short, needshort == false ? 0 : lot,' in pinned

    evidence = {
        "strategy_id": 2954,
        "results": [],
        "coverage": [[2954, "Pending · original ZigZag chart preserves matched size pairs",
                      "A dated December 2018 TradingView archive shows the Noro daily Bitstamp chart with matching Long and Short transaction labels in visible pairs. Original source, settings, weekly merge clock and attribution to the later FMZ Binance run remain unverified."]],
        "fmz_document": {"url": SOURCE, "sha256": SOURCE_HASH, "market": "Binance BTCUSDT perpetual", "chart": "1D"},
        "archive": {"capture_utc": "2018-12-03T15:55:22Z", "url": f"https://web.archive.org/web/{ARCHIVE_TIME}id_/{IMAGE_URL}",
                    "sha256": ARCHIVED_HASH, "image_size": [932, 550]},
        "visible_chart": {
            "review": "Human inspection of the exact pinned image. The asset title reads ZZ str 1.0. The market heading is Bitcoin / Dollar on Bitstamp, daily.",
            "pairs": [
                {"long_label": "+17227", "short_label": "-17227", "approximate_x": [320, 407]},
                {"long_label": "+15049", "short_label": "-15049", "approximate_x": [417, 611]},
            ],
            "interpretation": "The opposite labels match the preceding long amounts to the precision shown. This is consistent with closing those amounts. The chart does not establish the configured short input, complete prior exposure, timing semantics, fills, fees or funding.",
        },
        "comparison": "The current asset is a different chart. Its full-size heading shows a 2019 BITMEX:XBTUSD hourly chart, with no matching signal annotations. Current asset availability cannot stand in for the 2018 capture.",
        "receipts": receipts,
    }
    args.output.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(sha(args.output))


if __name__ == "__main__":
    main()
