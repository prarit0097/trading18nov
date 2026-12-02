from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import json
import re

parser = ArgumentParser()
parser.add_argument("capture_directory", type=Path)
args = parser.parse_args()
root = args.capture_directory


def read(receipt):
    data = (root / receipt["file"]).read_bytes()
    assert sha256(data).hexdigest() == receipt["sha256"]
    if "bytes" in receipt:
        assert len(data) == receipt["bytes"]
    return data


manifest = json.loads((root / "archived-quote-manifest.json").read_bytes())
symbols, embeds = [], []
for receipt in manifest:
    assert receipt["status"] == 200 and receipt["url"] == receipt["final_url"]
    source = read(receipt).decode("utf-8", "replace")
    if receipt["label"].startswith("tv-"):
        assignment = re.search(r"window\.initData\.symbolInfo\s*=\s*({)", source)
        info = json.JSONDecoder().raw_decode(source[assignment.start(1):])[0]
        fields = {k: info[k] for k in ("resolved_symbol", "pro_symbol", "provider_id",
                                     "exchange_for_display", "timezone", "currency_code",
                                     "typespecs", "has_price_snapshot")}
        assert fields == {"resolved_symbol": "FX:NGAS", "pro_symbol": "FX:NGAS",
                          "provider_id": "fxcm", "exchange_for_display": "FXCM",
                          "timezone": "America/New_York", "currency_code": "USD",
                          "typespecs": ["cfd"], "has_price_snapshot": True}
        route = re.search(r'window\.initData\.url\s*=\s*"([^"]+)"', source).group(1)
        assert route == "/symbols/NGAS/"
        symbols.append({"receipt": receipt, "symbolInfo": fields, "route": route})
    else:
        assert 'class="tradingview-chart" data-symbol="ngas"' in source
        assert 'href="https://www.tradingview.com/symbols/ngas/"' in source
        embeds.append({"receipt": receipt, "widget_symbol": "ngas",
                       "linked_quote_page": "https://www.tradingview.com/symbols/ngas/"})
assert len(symbols) == 3 and len(embeds) == 2

asset_base = "https://assets.fxcm.com/cdn-cgi/image/quality=100,format=webp/fxpress/fxcmcom/uk/insight/"
charts = [
    {"strategy": 4021, "published_date": "2023-10-10",
     "file": "fxcm-ngas-H4-20231010.jpg",
     "asset_url": asset_base + "2023/10-2023-nikos/NGASH410102023.jpg",
     "article": "https://www.fxcm.com/uk/insights/natural-gas-eases-after-middle-east-skirmish-boost-as-iea-sees-slower-growth/",
     "sha256": "8da05ecc11d1bc5a5badad0a18a8bf33b2afadca33d3f2446987f1c208e3d846",
     "observed": "The NGAS (H4) raster spans the August 13 to September 12 research window. The October 10 displayed blue marker is 3.3584 and the relevant September tick reads 09/12 12:00."},
    {"strategy": 3845, "published_date": "2024-03-05",
     "file": "fxcm-ngas-H4-20240305.jpg",
     "asset_url": asset_base + "2024/03-2024-nikos/NGASH403052024.jpg",
     "article": "https://www.fxcm.com/markets/insights/natural-gas-prices-supported-by-on-improving-supply-demand-prospects/",
     "sha256": "87666e0cacefaca5acdab586e14286589e87dbacfb1d03c9399eedf74a00b5ea",
     "observed": "The NGAS (H4) raster spans the January 8 to January 15 research window. A chart-marked high is 3.3974 near early January. The March 5 displayed blue marker is 1.9254."}
]
for chart in charts:
    raw = read(chart)
    assert raw.startswith(bytes.fromhex("ffd8ff")) and raw.endswith(bytes.fromhex("ffd9"))

report = {
    "schema_version": 1,
    "round": 118,
    "coverage": [
        [3845, "Pending - archived FXCM candidate and January H4 price path verified",
         "TradingView's archived metadata resolves bare NGAS to FX:NGAS and records New York as the exchange time zone. FXCM's chart covers the January 8 to 15 dates. Dated machine-readable candles and historical FMZ resolution remain missing."],
        [4021, "Pending - archived FXCM candidate and August/September H4 price path verified",
         "The September 15, 2023 unqualified TradingView page resolves bare NGAS to FX:NGAS. FXCM's October H4 chart covers the August 13 to September 12 dates. Dated machine-readable candles and historical FMZ resolution remain missing."]
    ],
    "results": [],
    "tradingview_symbol_receipts": symbols,
    "fxcm_quote_widget_receipts": embeds,
    "fxcm_h4_chart_receipts": charts,
    "chart_scope": "The raster price display is visual evidence from the broker's later dated commentary. It supplies instrument and chart granularity but no exact per-bar prices, quote side or chart-display time zone. The chart marks use the labeled chart date.",
    "boundary": "These captures establish historical routing on TradingView and the broker's embed link. They do not establish the FMZ server's provider, scope of data availability at a past decision clock or precise D1/H4 candle formation. Earlier candidate roll and quote-proxy results remain conditional.",
    "reproduction": "Download the archived receipt URLs exactly in archived-quote-manifest.json and the two article asset URLs. Run python -B verify_ngas_round118.py <capture-directory> and compare the regenerated SHA-256. Inspect the images for the manually transcribed labels."
}
out = root / "round118-ngas-fxcm-routing-and-h4.json"
out.write_bytes((json.dumps(report, indent=2) + "\n").encode("utf-8"))
print(out.name, sha256(out.read_bytes()).hexdigest())
