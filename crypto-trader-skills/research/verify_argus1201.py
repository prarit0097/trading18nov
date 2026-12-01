"""Verify the Argus publication, visible backtest chart and original market data."""

import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent
DOC_SHA = "b7f39f85d896f2e42923f87a96c01e576d7ca520b834e80e35ba3e1a0566630a"
HOUR = 3_600_000
ENDPOINT = "https://www.quantinfo.com/API/Argus/history?symbol=%E6%AF%94%E7%89%B9%E5%B8%81"
CANDLE_URL = (
    "https://api-pub.bitfinex.com/v2/candles/trade%3A1h%3AtBTCUSD/hist"
    "?start=1569801600000&end=1587600000000&sort=1&limit=10000"
)


def raw(name):
    return (ROOT / name).read_bytes()


def digest(name):
    return sha256(raw(name)).hexdigest()


def utc(millis):
    return datetime.fromtimestamp(millis / 1000, UTC).isoformat()


def publisher():
    md = raw("1201.md")
    assert sha256(md).hexdigest() == DOC_SHA
    fence = chr(96) * 3
    code = md.decode().replace("\r\n", "\n").split(fence + " pascal\n", 1)[1].split("\n" + fence, 1)[0]
    html = raw("publisher.html").decode()
    marker = "window.__reactRouterContext.streamController.enqueue("
    chunks = html.split(marker)[1:]
    records = [json.loads(json.JSONDecoder().raw_decode(chunk)[0]) for chunk in chunks]
    [payload] = [x for x in records if isinstance(x, list) and "source" in x]
    assert payload[payload.index("source") + 1].replace("\r\n", "\n").strip() == code.strip()
    provider = raw("provider.html").decode()
    assert 'url: "https://www.quantinfo.com/API/Argus/predict"' in provider
    assert "history?symbol=比特币" in code
    assert "Bitfinex" in code and "BTC_USD" in code and "period: 1h" in code
    assert "HV(预测值, 5)" in code and "LV(预测值, 10)" in code
    assert code.count(",SPK;") == code.count(",BPK;") == 1
    assert "2440e3472cba14cd778.png" in html and "18bc0cc19ceb00d6bc9.png" in html
    return {"document_sha256": DOC_SHA, "source_sha256": sha256(code.encode()).hexdigest(),
            "publisher_sha256": digest("publisher.html"), "provider_html_sha256": digest("provider.html")}


def market():
    rows = json.loads(raw("bitfinex-btc-2019-2020.json"), parse_float=D)
    times = [r[0] for r in rows]
    assert times == sorted(set(times))
    for stamp, opening, closing, high, low, size in rows:
        assert stamp % HOUR == 0 and high >= max(opening, closing) and low <= min(opening, closing)
        assert low > 0 and size >= 0
    missing = sorted(set(range(times[0], times[-1] + HOUR, HOUR)).difference(times))
    return {"url": CANDLE_URL, "sha256": digest("bitfinex-btc-2019-2020.json"),
            "returned_rows": len(rows), "first_utc": utc(times[0]), "last_utc": utc(times[-1]),
            "unreported_hour_slots_utc": [utc(x) for x in missing],
            "limits": "Bitfinex hourly traded-price candles only. No Argus scores, order ledger, simulator account size settings or fees."}


def chart():
    picture = Image.open(ROOT / "author-chart.png").convert("RGB")
    assert picture.size == (2482, 1224)
    long_colors = {(151, 154, 234), (149, 129, 191), (139, 142, 222)}
    short_colors = {(242, 127, 152), (229, 114, 140)}
    sides = []
    for x in range(53, 2415):
        long = picture.getpixel((x, 843)) in long_colors
        short = picture.getpixel((x, 871)) in short_colors
        assert not (long and short)
        if not (long or short):
            continue
        side = "long" if long else "short"
        if not sides or sides[-1]["side"] != side:
            sides.append({"side": side, "first_colored_pixel": x, "last_colored_pixel": x})
        else:
            sides[-1]["last_colored_pixel"] = x
    counts = dict(Counter(s["side"] for s in sides))
    assert counts["long"] > 3 and counts["short"] > 3 and sides[-1]["side"] == "short"
    for s in sides:
        x = s["first_colored_pixel"]
        approx = datetime(2019, 9, 30, tzinfo=UTC) + timedelta(days=(x - 56) * 196 / (2316 - 56))
        s["approximate_chart_axis_date"] = approx.date().isoformat()
    return {
        "url": "https://www.fmz.com/upload/asset/2440e3472cba14cd778.png",
        "sha256": digest("author-chart.png"),
        "visible_header_transcript": {"market": "Bitfinex_BTC_USD", "initial_equity": 10000,
                              "cumulative_return_pct": 66.802, "max_drawdown_pct": 22.283},
        "provider_snapshot": {"url": "https://www.fmz.com/upload/asset/18bc0cc19ceb00d6bc9.png",
                              "sha256": digest("author-provider.png")},
        "visible_position_regimes": counts,
        "regimes": sides,
        "limitations": "Manual header transcription and deterministic raster classification. Colors depict graphical position regimes. The axis is grouped visually across days and its timezone is unknown. Regimes do not identify a precise trade count, time, size or execution price. The final visible regime is short.",
    }


def signal(past, current):
    if past and current > max(past[-5:]) and current > D(".6"):
        return "SPK"
    if past and current < min(past[-10:]) and current < D(".4"):
        return "BPK"
    return None


def feed():
    direct = json.loads(raw("argus-btc-cdx.json"))
    site = json.loads(raw("argus-api-cdx.json"))
    assert direct == []
    argus = [row for row in site[1:] if "argus" in row[2].lower()]
    assert len(argus) == 1 and argus[0][2] == "https://www.quantinfo.com/Argus/"
    assert raw("argus-btc-live.json").lstrip().startswith(b"<!DOCTYPE html")
    assert b"<title>404 " in raw("argus-btc-live.json")
    assert raw("provider-predict-live.json") == raw("argus-btc-live.json")
    return {
        "authored_history": {"url": ENDPOINT, "recorded_http": 404, "sha256": digest("argus-btc-live.json")},
        "documented_public_predict": {"url": "https://www.quantinfo.com/API/Argus/predict",
                                      "recorded_http": 404, "sha256": digest("provider-predict-live.json")},
        "exact_url_archive": {"matching_rows": len(direct), "sha256": digest("argus-btc-cdx.json")},
        "wider_domain_200_archive": {"all_rows": len(site) - 1, "argus_path_rows": [r[:5] for r in argus],
                                    "sha256": digest("argus-api-cdx.json")},
        "other_attempts": "The documented legacy quant.la alias and dedicated prefix-index calls timed out. These results establish only the attempted retrievals.",
    }


scores = [D(".5")] * 10
controls = {str(current): signal(scores, current) for current in (D(".7"), D(".3"), D(".5"))}
assert controls == {"0.7": "SPK", "0.3": "BPK", "0.5": None}
assert signal([D(".7")] * 10, D(".7")) is None
assert signal([D(".3")] * 10, D(".3")) is None
report = {
    "coverage": [[1201, "Pending · author chart and exact BTC candle series verified",
                  "The 2019–2020 Bitfinex BTC/USD candles and publisher's marked-equity chart survive. The scored order inputs are missing: the exact Argus endpoint returns 404 and the checked public archive does not contain the historical hourly score series. The figure does not identify exact fills, costs or a closed win rate."]],
    "results": [],
    "source_evidence": publisher(),
    "market_input": market(),
    "published_chart": chart(),
    "score_archive": feed(),
    "source_gate_control": {"synthetic_equal_history": "0.5 prior scores on both lookbacks",
                             "outputs": controls, "purpose": "A fixed price tape cannot determine which rule fires."},
    "technical_sources": ["https://www.fmz.com/strategy/201665", "https://www.quantinfo.com/Argus/",
                          "https://www.fmz.com/doc/2569", "https://docs.bitfinex.com/reference/rest-public-candles"],
}
target = ROOT / "fmz-native-round67-1201-argus-evidence.json"
target.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
print(report["market_input"]["returned_rows"], report["published_chart"]["visible_position_regimes"], digest(target.name))
