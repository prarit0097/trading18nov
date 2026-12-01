from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal as D
from hashlib import sha256
import json
from operator import gt, lt
from pathlib import Path
import re

from bs4 import BeautifulSoup
from PIL import Image


ORIGINAL = "https://www.fmz.com/strategy/201665"
PROVIDER = "https://www.quantinfo.com/Argus/"
PIN = "7853bb2bf262c4567ac238d3552d97f0e50cb801"
OUTPUT = "fmz-native-round82-1201-argus-causal-evidence.json"
DOC_SHA = "b7f39f85d896f2e42923f87a96c01e576d7ca520b834e80e35ba3e1a0566630a"
CHART_SHA = "0e23627ecbfd523955cdacd476ccdb61e3a6d313cfa5a20c383aacbe6aafa50a"
PROVIDER_PNG_SHA = "43c91abf6cf6962e5d67136a1d1325c8ebd6008b84566073e76b242c3fc7dd3e"
HOUR = 3_600_000


def sha(data):
    return sha256(data).hexdigest()


def digest(path):
    return sha(path.read_bytes())


def original(folder):
    raw = (folder / "1201.md").read_bytes()
    assert sha(raw) == DOC_SHA
    normalized = raw.decode("utf8").replace("\r\n", "\n")
    code = re.search(r"``` pascal\n(.*?)\n```", normalized, re.S).group(1)
    marker = "window.__reactRouterContext.streamController.enqueue("
    records = [json.loads(json.JSONDecoder().raw_decode(p)[0]) for p in
               (folder / "publisher.html").read_text("utf8").split(marker)[1:]]
    [payload] = [r for r in records if isinstance(r, list) and "source" in r]
    assert payload[payload.index("source") + 1].replace("\r\n", "\n").strip() == code.strip()
    header, body = code.split("*)", 1)
    assert all(s in header for s in ("2019-10-01 00:00:00", "2020-04-21 23:59:00", "period: 1h",
                                     "basePeriod: 1h", '"Bitfinex"', '"BTC_USD"'))
    data_line, *gate_lines = body.strip().splitlines()
    m = re.fullmatch(r"(\w+):DATA\('([^']+)'\);", data_line)
    assert m.group(1) == "预测值"
    assert m.group(2) == "https://www.quantinfo.com/API/Argus/history?symbol=比特币"
    gates = []
    for line in gate_lines:
        p = r"预测值([<>])(HV|LV)\(预测值,\s*(\d+)\)&&预测值([<>])(\d+\.\d+),(SPK|BPK);"
        cmp, window_kind, window_len, level_cmp, level, order = re.fullmatch(p, line).groups()
        assert cmp == level_cmp
        gates.append((cmp, window_kind, int(window_len), level, order))
    assert gates == [(">", "HV", 5, "0.6", "SPK"), ("<", "LV", 10, "0.4", "BPK")]
    return gates, {
        "archive_revision": PIN, "archived_document_sha256": DOC_SHA, "extracted_source_sha256": sha(code.encode()),
        "publisher_source_matches_extracted_archive": True, "config": {"pair": "Bitfinex BTC/USD",
            "period": "1h", "basePeriod": "1h", "source_window_start": "2019-10-01 00:00:00",
            "source_window_end": "2020-04-21 23:59:00", "stated_timezone": None},
        "publication_contains_no_terminal_flatten_no_qty_and_no_autofilter": True,
        "authored_feed_url": m.group(2), "gates": gates,
    }


def documentation(folder):
    docs = BeautifulSoup((folder / "mylang-doc.html").read_bytes(), "html.parser").get_text(" ", strip=True)
    assert all(term in docs for term in (
        "HV(X,N)", "LV(X,N)", "不包含当前k线", "按照实际的根数计算",
        "SPK", "BPK", "反手指令SPK和BPK交叉出现", "不支持不带手数的开平仓指令",
        "DATA指令", "模型中不写入",
    ))
    provider = (folder / "provider.html").read_text("utf8")
    assert 'url: "https://www.quantinfo.com/API/Argus/predict"' in provider
    assert "time: 最后一条新闻时间" in provider
    assert "Math.abs(0.5 - predict) / 0.5" in provider
    assert "predict >= 0.4 && predict <= 0.6" in provider
    old_provider = BeautifulSoup((folder / "argus2018.html").read_bytes(), "html.parser")
    assert "quant.la/API/Argus/predict" in old_provider.get_text()
    example = json.loads((folder / "probe-fmz_mylang_data_example.body").read_bytes())
    assert list(example) == ["schema", "data"]
    assert example["schema"] == ["time", "data"] and len(example["data"]) == 3
    assert all(isinstance(sample_value, (str, list)) for _, sample_value in example["data"])
    low_away = D("1.875") / D(200)
    high_away = D("1.885") / D(200)
    return {
        "mylang_hv_lv": "Previous periods only. The first bar has no historical extremum. Use available prior bars during warmup.",
        "direction_commands": {"SPK": "sell to close long and open short", "BPK": "buy to close short and open long"},
        "current_runtime_limits": "Current docs distinguish an AUTOFILTER model allowing bare commands from an add/reduce mode requiring explicit lots. Archived source has bare SPK/BPK and no AUTOFILTER. Original runtime/report settings are missing, so no implicit repeat filtering, sizing or exact native execution presumed.",
        "data_timing": "FMZ custom data's time key is an epoch millisecond as-of lookup. Provider prediction endpoint labels its time field as the last input news timestamp. That field does not certify when the probability became visible or whether it was later revised.",
        "example_asset": {"url": "https://www.fmz.com/upload/asset/32bf73a69fc12d36e76.json",
                          "rows": len(example["data"]), "contents": "Generic documentation test values, string and lists."},
        "provider_btc_screenshot": {"sha256": PROVIDER_PNG_SHA, "visible_relative_age": "3 minutes ago",
            "neutral_display_pct": "1.88", "approximate_raw_centers": ["0.4906", "0.5094"],
            "approximate_rounded_ranges": [[str(D(".5") - high_away), str(D(".5") - low_away)],
                                           [str(D(".5") + low_away), str(D(".5") + high_away)]],
            "limits": "Manual transcript. Absolute-value display and rounding lose the signed raw value and the capture is undated."},
    }


def native_gate(rules, previous, score):
    comparisons = {">": gt, "<": lt}
    extreme = {"HV": max, "LV": min}
    return [cmd for cmp, kind, window, limit, cmd in rules
            if previous and comparisons[cmp](score, D(limit))
            and comparisons[cmp](score, extreme[kind](previous[-window:]))]


def diagnostic_cases(rules):
    cases = [
        ("first_bar_has_no_prior", "", ".7", []),
        ("short_warmup_prior", ".5", ".7", ["SPK"]),
        ("long_warmup_prior", ".5", ".3", ["BPK"]),
        ("threshold_high_strict", ".5", ".6", []),
        ("threshold_low_strict", ".5", ".4", []),
        ("prior_high_tied", ".7 .5", ".7", []),
        ("prior_low_tied", ".3 .5", ".3", []),
        ("older_high_excluded_at_6", ".9 .5 .5 .5 .5 .5", ".7", ["SPK"]),
        ("older_low_included_at_10", ".2 .5 .5 .5 .5 .5 .5 .5 .5 .5", ".3", []),
        ("older_low_excluded_at_11", ".2 .5 .5 .5 .5 .5 .5 .5 .5 .5 .5", ".3", ["BPK"]),
        ("consecutive_high_can_raise_same_command_again", ".5 .7", ".8", ["SPK"]),
        ("consecutive_low_can_raise_same_command_again", ".5 .3", ".2", ["BPK"]),
    ]
    output = {}
    for label, text, next_score, expected in cases:
        observed = native_gate(rules, list(map(D, text.split())), D(next_score))
        assert observed == expected
        output[label] = observed
    clock_cases = {}
    for name, observed_at in (("score_arrives_before_decision", HOUR - 1),
                              ("score_arrives_after_decision", HOUR + 1)):
        event_time = HOUR - 10
        history = [(0, D(".5")), (observed_at, D(".7"))]
        available_idx = bisect_right([a for a, _ in history], HOUR) - 1
        at_decision = history[available_idx][1]
        clock_cases[name] = {
            "news_timestamp_relative_ms": event_time,
            "score_available_relative_ms": observed_at,
            "decision_clock_relative_ms": HOUR,
            "score_as_of_decision": str(at_decision),
            "commands": native_gate(rules, [D(".5")] * 10, at_decision),
        }
    assert [c["commands"] for c in clock_cases.values()] == [["SPK"], []]
    return {"synthetic_gate_cases": output, "same_news_timestamp_causality": clock_cases,
            "purpose": "Source-derived predicate checks only. The fixtures are not Argus historical scores or native fills."}


def chart(folder):
    p = folder / "author-chart.png"
    assert digest(p) == CHART_SHA and digest(folder / "author-provider.png") == PROVIDER_PNG_SHA
    image = Image.open(p).convert("RGB")
    assert image.size == (2482, 1224)
    long_colors = {(151, 154, 234), (149, 129, 191), (139, 142, 222)}
    short_colors = {(242, 127, 152), (229, 114, 140)}
    side = {}
    spans = []
    for x in range(52, 2415):
        ahead = image.getpixel((x, 843))
        below = image.getpixel((x, 871))
        assert not (ahead in long_colors and below in short_colors)
        side[x] = "long" if ahead in long_colors else "short" if below in short_colors else None
        count = sum(image.getpixel((x, y)) == (245, 155, 88) for y in range(760, 860))
        if count < 12:
            continue
        if not spans or spans[-1][-1] + 1 != x:
            spans.append([])
        spans[-1].append(x)
    same_side = []
    for span in spans:
        left, right = span[0], span[-1]
        before, after = side[left - 2], side[right + 2]
        if before and before == after:
            same_side.append([left, right, before])
    regime_runs = []
    for value in side.values():
        if value and (not regime_runs or regime_runs[-1] != value):
            regime_runs.append(value)
    assert Counter(regime_runs) == {"short": 10, "long": 9}
    assert regime_runs[-1] == "short" and len(spans) == 22
    assert same_side == [[942, 947, "long"], [954, 959, "long"], [2212, 2217, "short"]]
    return {
        "sha256": CHART_SHA,
        "visible_publisher_marked_performance": {"initial_value": 10_000, "displayed_marked_return_pct": 66.802,
                                                   "displayed_marked_max_drawdown_pct": 22.283},
        "raster_summary": {"side_regimes": dict(Counter(regime_runs)), "terminal_visible_side": "short",
            "orange_activity_bins": len(spans), "same_side_activity_bin_pixel_ranges": same_side},
        "limits": "Author chart panels have grouped transaction-volume marks. Three marks occur with the same position side before and after their bins. Neither 19 side blocks nor 22 volume bins supplies an exact transaction count or timestamp. A terminal visible short requires a closing fill or explicit marked-only treatment.",
    }


def market(folder):
    path = folder / "bitfinex-btc-2019-2020.json"
    rows = json.loads(path.read_bytes(), parse_float=D)
    stamps = [r[0] for r in rows]
    assert stamps == sorted(set(stamps))
    assert all(t % HOUR == 0 and low <= min(o, c) <= max(o, c) <= high and low > 0 and v >= 0
               for t, o, c, high, low, v in rows)
    out = {"sha256": digest(path), "rows": len(stamps),
           "first_utc": datetime.fromtimestamp(stamps[0] / 1000, UTC).isoformat(),
           "last_utc": datetime.fromtimestamp(stamps[-1] / 1000, UTC).isoformat(),
           "missing_hour_slots": (stamps[-1] - stamps[0]) // HOUR + 1 - len(stamps)}
    assert out["rows"] > 4800
    return out


def archives(folder):
    probes = json.loads((folder / "archive-probes.json").read_bytes())
    assert len(probes) == 18
    for label, evidence in probes.items():
        if "sha256" in evidence:
            path = folder / f"probe-{label}.body"
            assert digest(path) == evidence["sha256"] and path.stat().st_size == evidence["bytes"]
    assert probes["quantinfo_exact"]["http_status"] == 404
    assert probes["quantinfo_search"]["http_status"] == 404
    for k in ("quantla_history_cdx", "quantinfo_prefix_cdx"):
        assert probes[k]["http_status"] == 200
        assert json.loads((folder / f"probe-{k}.body").read_bytes()) == []
    prior_exact = json.loads((folder / "argus-btc-cdx.json").read_bytes())
    prior_wide = json.loads((folder / "argus-api-cdx.json").read_bytes())
    assert prior_exact == []
    historical_argus = [row for row in prior_wide[1:] if "argus" in row[2].lower()]
    assert len(historical_argus) == 1 and historical_argus[0][2] == PROVIDER
    return {
        "live_bitcoin_history": {"http_status": 404, "sha256": probes["quantinfo_exact"]["sha256"]},
        "live_provider_news_search": {"http_status": 404},
        "wayback_exact_prior": {"returned_historical_score_urls": 0},
        "wayback_quantinfo_prefix": {"returned_historical_score_urls": 0,
                                      "probe_url": probes["quantinfo_prefix_cdx"]["requested_url"]},
        "wayback_legacy_host_prefix": {"returned_historical_score_urls": 0,
                                      "probe_url": probes["quantla_history_cdx"]["requested_url"]},
        "wayback_wider_capture": {"only_argus_url": historical_argus[0][2],
                                 "capture_utc_timestamp_string": historical_argus[0][1]},
        "common_crawl_attempts": {k: v["http_status"] for k, v in probes.items() if k.startswith("cc_")},
        "legacy_live_attempts": {k: v.get("http_status", v.get("transport", {}).get("type")) for k, v in probes.items()
                                 if "quantla_" in k and not k.endswith("_cdx")},
        "qualification": "HTTP gateway errors and timeouts establish no index contents. The checked successful Wayback queries expose no raw hourly score rows.",
    }


def build(folder):
    rules, source = original(folder)
    return {
        "strategy_id": 1201,
        "coverage": [[1201, "Pending · Argus signal history and original fills remain unrecovered",
            "Exact FMZ predicates and market tape verified. Source-derived tests confirm strict prior-bar thresholds and that score availability can change the decision at an identical candle. The provider chart and one undated rounded BTC card do not reconstruct the hourly feed. The author chart ends short and its grouped activity includes same-side bins. Wayback original and legacy-host probes yielded no score series."]],
        "results": [],
        "source_evidence": source,
        "documentation": documentation(folder),
        "diagnostics": diagnostic_cases(rules),
        "chart": chart(folder),
        "market_input": market(folder),
        "retrieval": archives(folder),
        "sources": {
            "author_publication": ORIGINAL,
            "provider_ui": PROVIDER,
            "provider_2018_system_article": "https://www.quantinfo.com/Article/View/817.html",
            "mylanguage_reference": "https://www.fmz.com/doc/2569",
            "contemporaneous_custom_data_reference": "https://www.fmz.com/bbs-topic/5447",
            "published_equity_chart": "https://www.fmz.com/upload/asset/2440e3472cba14cd778.png",
            "published_provider_screenshot": "https://www.fmz.com/upload/asset/18bc0cc19ceb00d6bc9.png",
            "bitfinex_candle_request": (
                "https://api-pub.bitfinex.com/v2/candles/trade%3A1h%3AtBTCUSD/hist"
                "?start=1569801600000&end=1587600000000&sort=1&limit=10000"
            ),
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    evidence = build(args.folder)
    out = args.folder / OUTPUT
    blob = (json.dumps(evidence, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf8")
    if args.write:
        out.write_bytes(blob)
    else:
        assert out.read_bytes() == blob
    print(f"Verified source gates, 14 synthetic checks, 22 grouped chart bins and archive outputs. SHA-256 {sha(blob)}")
