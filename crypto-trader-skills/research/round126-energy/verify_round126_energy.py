from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
from urllib.error import HTTPError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen
import zlib

ROOT = Path(__file__).resolve().parent
REPO = Path("E:/coding/code/Trade/crypto-trader-skills")
BASE = "https://tickdata.fxcorporate.com"
COVERAGE = "research/remaining-backtest-round125-coverage.json"
PRIOR = "research/round99-commodity-binding/fmz-commodity-binding-round100.json"
SPECS = {
    1013: (426474, 2, "USOIL", 14, "sel_open = daily_trigger and h4_trigger", 0),
    2248: (432892, 2, "USOIL", 3, "sel_open = sel_trade and not daily_trigger and not h4_trigger", 2),
    3845: (439065, 4, "NGAS", 3, "sel_open = sel_trade and not daily_trigger and not h4_trigger", 2),
    4021: (426558, 2, "NGAS", 3, "sel_open = sel_trade and daily_trigger and h4_trigger", 2),
}
TARGET_WEEKS = {
    "USOil": ((2023, 33), (2023, 34), (2023, 36), (2023, 46)),
    "NGAS": ((2023, 33), (2023, 34), (2023, 36), (2024, 2), (2024, 3)),
}
DOCS = {
    "fxcm-public-tick-catalog": "https://raw.githubusercontent.com/fxcm/MarketData/master/TickData/README.md",
    "sierra-fxcm-reference": "https://www.sierrachart.com/index.php?l=doc/SCRealTimeFOREX.php",
    "sierra-trial-limits": "https://www.sierrachart.com/index.php?l=doc/TrialAccountsAndActivations.php",
    "sierra-fxcm-symbols": "https://www.sierrachart.com/SupportBoard.php?ThreadID=80259",
    "sierra-ngas-historical-check": "https://www.sierrachart.com/SupportBoard.php?ThreadID=81902",
    "fmz-pine-doc": "https://www.fmz.com/doc/9293",
    "quantconnect-cfd-catalog": "https://www.quantconnect.com/docs/v2/writing-algorithms/datasets/quantconnect/cfd-data",
    "getdata-vendor-doc": "https://getdata.finance/documentation",
}
EVIDENCE = (
    COVERAGE, PRIOR,
    "research/round92-2248/fmz-native-round92-2248-usoil-clock.json",
    "research/round93-3845/fmz-native-round95-3845-ngas-four-hour-and-valuation.json",
    "research/round117-usoil/fxcm-usoil-round117-evidence.json",
    "research/round118-ngas/round118-ngas-fxcm-routing-and-h4.json",
    "research/round120-ngas/round120-ngas-authorized-export-boundary.json",
)

def fetch(label, url, role):
    headers = {"User-Agent": "Mozilla/5.0 historical market data research"}
    if role == "tick":
        headers["Range"] = "bytes=0-65535"
    receipt = {"url": url, "role": role}
    try:
        try:
            response = urlopen(Request(url, headers=headers), timeout=12)
        except HTTPError as error:
            response = error
        with response:
            body = response.read(65536 if role == "tick" else 2_500_000)
            final = urlsplit(response.url)
            receipt.update(http=response.code, final_url=urlunsplit((final.scheme, final.netloc, final.path, "", "")),
                           bytes_inspected=len(body), sha256=sha256(body).hexdigest(),
                           content_type=response.headers.get("Content-Type"))
            if response.headers.get("Content-Range"):
                receipt["content_range"] = response.headers["Content-Range"]
    except OSError as error:
        receipt["error"] = f"{type(error).__name__}: {error}"
        return label, receipt, b""
    if role == "tick":
        receipt["access_gateway"] = final.hostname == "fxcorporate.cloudflareaccess.com" and "/access/login/" in final.path
        receipt["gzip"] = body.startswith(b"\x1f\x8b")
        if receipt["gzip"]:
            try:
                rows = zlib.decompressobj(31).decompress(body, 2_000_000).decode("utf-8-sig").splitlines()
                receipt["complete_interpretable_rows"] = len(rows[:-1])
                receipt["first_timestamp_candidate"] = rows[1].split(",")[0]
            except (UnicodeDecodeError, zlib.error, IndexError) as error:
                receipt["parse_error"] = type(error).__name__
    return label, receipt, body

def main():
    coverage = json.loads((REPO / COVERAGE).read_bytes())
    prior = json.loads((REPO / PRIOR).read_bytes())
    rows = {item["id"]: item for item in coverage["disposition"] if item["id"] in SPECS}
    candidates = {
        f"{symbol}-{year}-W{week}": f"{BASE}/{symbol}/{year}/{week}.csv.gz"
        for symbol, weeks in TARGET_WEEKS.items() for year, week in weeks
    }
    controls = {
        f"EURUSD-{year}-W{week}": f"{BASE}/EURUSD/{year}/{week}.csv.gz"
        for year, week in ((2022, 1), (2023, 34), (2023, 46), (2024, 2))
    }
    jobs = [(name, url, "tick") for name, url in (candidates | controls).items()]
    jobs += [(name, url, "documentation") for name, url in DOCS.items()]
    for strategy_id, (fmz_id, _, _, _, _, _) in SPECS.items():
        pinned = rows[strategy_id]["source"].replace("github.com/", "raw.githubusercontent.com/").replace("/blob/", "/")
        jobs += [
            (f"pinned-{strategy_id}", pinned, "source"),
            (f"fmz-{strategy_id}", f"https://www.fmz.com/strategy/{fmz_id}", "publication"),
        ]
    with ThreadPoolExecutor(max_workers=10) as pool:
        fetched = {label: (receipt, body) for label, receipt, body in pool.map(lambda job: fetch(*job), jobs)}
    receipts = {key: value[0] for key, value in fetched.items()}
    (ROOT / "receipts.json").write_text(json.dumps(receipts, indent=2) + "\n", encoding="utf-8")
    print([(name, receipt.get("http", receipt.get("error")), receipt.get("gzip")) for name, receipt in receipts.items()])
    publisher = runpy.run_path(str(REPO / "research/round99-commodity-binding/verify_commodity_binding.py"))["publisher"]
    source_facts = {}
    for strategy_id, (_, version, symbol, smooth, short, closes) in SPECS.items():
        key = str(strategy_id)
        pin_receipt, body = fetched[f"pinned-{strategy_id}"]
        fmz_receipt, page = fetched[f"fmz-{strategy_id}"]
        assert pin_receipt.get("http") == fmz_receipt.get("http") == 200, key
        assert pin_receipt["sha256"] == rows[strategy_id]["pinned_document_sha256"], key
        pine = re.search(r"(?m)^/\*backtest[\s\S]*?(?=^\x60{3})", body.decode("utf-8")).group().strip()
        config = dict(re.findall(r"(?m)^([a-zA-Z]+): (.+)$", pine.split("*/", 1)[0]))
        assert json.loads(config["exchanges"]) == [{"eid": "Futures_Binance", "currency": "BTC_USDT"}]
        refs = [[s, t] for s, t in re.findall(r"\bsecurity\('([^']+)',\s*'([^']+)'", pine)]
        assert refs == [[symbol, "D"], [symbol, "240"]]
        published = publisher(page, version, symbol)
        assert config == published["saved_settings"]
        assert published["publisher_pine_sha256"] == sha256(pine.encode()).hexdigest()
        assert published["publisher_pine_sha256"] == prior["public_FMZ_saved_settings"][key]["publisher_pine_sha256"]
        orders = re.findall(r"(?m)^strategy\.(?:entry|close)\(.+$", pine)
        assert len(orders) == 2 + closes and short in pine
        for fragment in (
            f"//@version={version}", "_macd = ema(_src, _fast) - ema(_src, _slow)",
            "_signal = sma(_macd, _signal_smooth)", "_macd >= _signal",
            "_stoch = sma(stoch(_rsi, _rsi, _rsi, _stoch_length), _smooth)",
            "_signal = sma(_stoch, _signal_smooth)", "_stoch >= _signal",
        ):
            assert fragment in pine, (key, fragment)
        smoothing = re.findall(r"(?m)^srsi_(?:smooth|signal_smooth) = .*defval=(\d+)\)", pine)
        assert smoothing == [str(smooth)] * 2
        source_facts[key] = {
            "pinned_source": pin_receipt["url"],
            "pinned_document_sha256": pin_receipt["sha256"],
            "publisher": fmz_receipt["url"],
            "publisher_html_sha256": fmz_receipt["sha256"],
            "matching_pine_sha256": published["publisher_pine_sha256"],
            "pine_version": version,
            "configured_chart_market": json.loads(config.pop("exchanges"))[0],
            "configured_chart_window_as_displayed_no_timezone": config,
            "reference_security_calls_in_order": refs,
            "indicator_gate": "On the referenced commodity closes, EMA(12)-EMA(26) >= its SMA(9) AND stochastic RSI >= the SMA of the smoothed stochastic RSI.",
            "stochastic_rsi_lengths": [14, 14, smooth, smooth],
            "source_strategy_declaration": re.search(r"(?m)^(?:// )?strategy\(title=.+$", pine).group(),
            "source_trade_size": re.search(r"(?m)^trade_size = .+$", pine).group(),
            "source_signal_expressions": re.findall(r"(?m)^(?:sel|buy)_(?:open|close) = .+$", pine),
            "source_order_calls_in_order": orders,
            "scope": "In scope via the authored FMZ BTC future deployment. The fixed commodity calls supply signals; strategy orders use the BTC chart. The saved source has no ETH preset.",
        }
    archive = {key: receipts[key] for key in candidates | controls}
    assert all(item.get("access_gateway") and item.get("http") == 200 and not item["gzip"]
               for item in archive.values()), archive
    reason = ("FXCM's tick archive redirected sampled dated {symbol} paths and the documented EURUSD control "
              "to an access portal. Sierra Chart documents FXCM history for both symbols and omits them from its trial. "
              "The authored Binance BTC futures replay still requires native D/H4 inputs and a verified closed lifecycle.")
    report = {
        "round": 126, "schema_version": 1,
        "title": "FMZ oil and natural gas signals on authored Binance BTC futures",
        "observed_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "coverage": [[i, "Pending · BTC deployment verified and FXCM tick archive access-gated",
                      reason.format(symbol=spec[2])] for i, spec in SPECS.items()],
        "results": [], "exclusions": [],
        "source_facts": source_facts,
        "prior_evidence_sha256": {name: sha256((REPO / name).read_bytes()).hexdigest() for name in EVIDENCE},
        "fxcm_public_tick_probes": archive,
        "route_documentation_receipts": {key: receipts[key] for key in DOCS},
        "route_findings": {
            "fxcm_tick_host": "Publisher documents UTC quote ticks for FX symbols only, 2019–2023. Sampled energy files are inferred public archive paths following the documented pattern. The documented positive-control URL and three same-period EURUSD controls all redirected to the same access gateway as the nine candidate files. The HTTP 200 responses were HTML login pages. This verifies a host-level access boundary and yields no evidence on whether the commodity files exist behind it.",
            "sierra_chart": "Service vendor names FXCM and both USOil and NGAS. Default charts use quote midpoints, historical daily bars begin at 17:00 US Eastern, intraday bid/ask recording modes exist, and older intraday history may use 4-second units. Its dated NGAS support thread records prior actual availability as early as August 2022 as of February 2023. The free trial requires verified email, limits the history, and omits both energy symbols. FMZ's own provider and roll policy remain open.",
            "quantconnect": "Current CFD catalogue attributes its historical energy candles to OANDA. The present catalogue cannot establish FXCM lineage.",
            "getdata": "WTI vendor offers a free sample covering only the latest six months. Its catalogued older archive is paid. Methodology describes midpoint candles from FXCM and Capital.com without identifying the individual quote provider in the reviewed documentation.",
            "fmz": "Publisher reference describes separate referenced series and the D/240 bar merge. Its manual states lookahead_off is the default beginning with Pine v3. The specific historical hosted merge still needs attribution.",
        },
        "next_evidence": ("Recover a dated hosted FMZ run or provider configuration, then acquire the provider's D/H4 series "
                          "with warmup, session boundaries, quote basis, rollover rules and historical availability clock. "
                          "An authorised FXCM export can test the candidate once linked to the FMZ resolver."),
    }
    out = ROOT / "round126-energy-authored-scope-and-provider.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(sha256(out.read_bytes()).hexdigest(), out)

if __name__ == "__main__":
    main()
