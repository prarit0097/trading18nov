"""Verify candidate FXCM reference-month calendars against the existing USOIL proxy."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

UTC = timezone.utc
NY = ZoneInfo("America/New_York")
D = Decimal
NOTICES = {
    "25-07-23": {"USOil": ("2023-09", "21/08/2023"), "NGAS": ("2023-09", "25/08/2023")},
    "22-08-23": {"USOil": ("2023-10", "19/09/2023"), "NGAS": ("2023-10", "25/09/2023")},
    "26-09-23": {"USOil": ("2023-11", "19/10/2023")},
    "24-10-23": {"USOil": ("2023-12", "17/11/2023")},
}
STRATEGIES = {
    1013: (426474, 2, "USOIL"),
    2248: (432892, 2, "USOIL"),
    3845: (439065, 4, "NGAS"),
    4021: (426558, 2, "NGAS"),
}
START = date(2023, 8, 1)
STOP = date(2023, 11, 21)
EIA_URLS = {i: f"https://www.eia.gov/dnav/pet/hist/RCLC{i}D.htm" for i in (1, 2)}

def digest(raw):
    return sha256(raw).hexdigest()

def download(uri):
    try:
        with urlopen(Request(uri, headers={"User-Agent": "Mozilla/5.0"}), timeout=12) as stream:
            return stream.read()
    except HTTPError as error:
        raise RuntimeError(f"{uri}: {error}") from error

def eia_daily(raw):
    output = {}
    for row in BeautifulSoup(raw, "html.parser").select("tr"):
        cells = [c.get_text(" ", strip=True) for c in row.select("td")]
        if len(cells) != 6:
            continue
        match = re.match(r"^(2023) ([A-Za-z]{3})-\s*(\d+)\s+to\s+", cells[0])
        if not match:
            continue
        start = datetime.strptime(" ".join(match.groups()), "%Y %b %d").date()
        for index, value in enumerate(cells[1:]):
            day = start + timedelta(days=index)
            if START <= day <= STOP and re.fullmatch(r"\d+\.\d+", value):
                output[day.isoformat()] = D(value)
    assert len(output) > 74
    return output

def dated_notices():
    # The official client notices were independently available through public browser retrieval.
    # Record the published New York time and date values, without requiring automated site access.
    for key, expected in NOTICES.items():
        for product, (month, raw_day) in expected.items():
            day = datetime.strptime(raw_day, "%d/%m/%Y").date()
            close = datetime.combine(day, time(17, 15), NY)
            yield dict(symbol=product, reference_month=month, expiry_ny=close.isoformat(),
                       expiry_utc=close.astimezone(UTC).isoformat(),
                       notice_url=f"https://www.fxcm.com/il/client-notifications/{key}/")

def publisher(raw, version, symbol):
    soup = BeautifulSoup(raw, "html.parser")
    pre = [p.get_text() for p in soup.find_all("pre") if "/*backtest" in p.get_text()]
    assert len(pre) == 1
    rendered = pre[0].strip()
    if "security(" in rendered:
        source = rendered
    else:
        marker = "window.__reactRouterContext.streamController.enqueue("
        decoder = json.JSONDecoder()
        payload = []
        for script in soup.find_all("script"):
            text = script.string or ""
            if marker in text and "security(" in text:
                serialized, _ = decoder.raw_decode(text.split(marker, 1)[1])
                payload.extend(json.loads(serialized))
        candidates = [value.strip() for value in payload
                      if isinstance(value, str) and "/*backtest" in value and "security(" in value]
        assert len(candidates) == 1
        source = candidates[0]
        assert source.startswith(rendered)
    header = re.search(r"/\*backtest\n(.*?)\*/", source, flags=re.S)[1]
    config = dict(line.split(": ", 1) for line in header.strip().splitlines())
    hosts = json.loads(config["exchanges"])
    assert hosts == [{"eid":"Futures_Binance","currency":"BTC_USDT"}]
    assert f"//@version={version}" in source
    refs = re.findall(r"\bsecurity\('([^']+)',\s*'([^']+)'", source)
    assert refs == [(symbol, "D"), (symbol, "240")], (symbol, refs)
    return {"pine_version": version, "saved_settings": config, "external_symbol_calls": refs,
            "publisher_pine_sha256": digest(source.encode())}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proxy", type=Path, required=True, help="Existing round92 wti-daily.csv")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    jobs = {f"eia-{i}": url for i, url in EIA_URLS.items()}
    jobs.update({f"fmz-{i}": f"https://www.fmz.com/strategy/{spec[0]}" for i, spec in STRATEGIES.items()})
    with ThreadPoolExecutor(max_workers=8) as pool:
        payloads = dict(zip(jobs, pool.map(download, jobs.values()), strict=True))
    expiry = list(dated_notices())
    public_pages = {
        str(i): dict(url=jobs[f"fmz-{i}"], **publisher(payloads[f"fmz-{i}"], version, symbol))
        for i, (_, version, symbol) in STRATEGIES.items()
    }
    daily = {i: eia_daily(payloads[f"eia-{i}"]) for i in (1, 2)}
    raw_proxy = args.proxy.read_bytes()
    proxy = {row["date"]: D(row["close"]) for row in csv.DictReader(StringIO(raw_proxy.decode()))}
    selected = ("2023-08-15", "2023-08-16", "2023-08-17", "2023-08-18", "2023-08-21",
                "2023-08-22", "2023-08-23", "2023-11-10", "2023-11-13", "2023-11-14",
                "2023-11-15", "2023-11-16", "2023-11-17")
    comparison = {
        day: dict(EIA_front=str(daily[1][day]), EIA_second=str(daily[2][day]),
                  previous_proxy_close=str(proxy[day]), front_minus_second=str(daily[1][day]-daily[2][day]))
        for day in selected
    }
    assert all(proxy[date] == daily[1][date] != daily[2][date] for date in selected[:3])
    assert all(proxy[date] == daily[2][date] != daily[1][date] for date in selected[3:6])
    assert all(proxy[date] == daily[1][date] != daily[2][date] for date in selected[7:11])
    assert all(proxy[date] == daily[2][date] != daily[1][date] for date in selected[11:])
    output = {
        "coverage": [
            [1013, "Pending · FXCM candidate dates and early proxy roll verified",
             "FMZ saves only Binance BTC and requests unqualified USOIL. Contemporaneous FXCM notices put September USOil expiry on August 21, 2023. The prior CL proxy already matches EIA second-month settlements August 18–22. The historical FMZ oil binding, timestamps and order records remain unavailable."],
            [2248, "Pending · Candidate oil month held throughout publisher window",
             "Dated FXCM notices place the published BTC short window within its December USOil candidate month. Prior CL daily closes match official EIA front month November 13–15, so a reference-month change inside the window cannot explain the opening mismatch under that candidate. Native oil binding and a settled lifecycle remain unavailable."],
        ],
        "results": [],
        "method": "Direct FMZ publisher pages and dated FXCM IL notices are compared with EIA front/second daily settlements and the exact existing Round 92/93 CL proxy. Equality of daily settlements identifies distinct proxy reference-month prices on the selected dates. The dated notice gives the FXCM IL position-expiry schedule. It neither proves intraday quote continuity around rollover nor identifies the historical FMZ provider.",
        "public_FMZ_saved_settings": public_pages,
        "FXCM_dated_candidate_expiries": expiry,
        "prior_CL_proxy_comparison_usd_per_barrel": comparison,
        "prior_CL_proxy_input_sha256": digest(raw_proxy),
        "official_EIA_daily_settlement_sources": EIA_URLS,
        "primary_documentation": {
            "FMZ_save_scope": "https://www.fmz.com/user-guide/backtesting-system/backtest-configuration-and-saving",
            "FXCM_current_product": "https://www.fxcm.com/eu/help/commodities-usoil/",
            "FXCM_market_data": "https://www.fxcm.com/il/algorithmic-trading/market-data/",
            "EIA_prompt_month_and_daily_settlement": "https://www.eia.gov/todayinenergy/includes/energyfutures_explain.php",
        },
    }
    payload = (json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    args.output.write_bytes(payload)
    print(digest(payload))
    print(json.dumps(comparison, indent=2))

if __name__ == "__main__":
    main()
