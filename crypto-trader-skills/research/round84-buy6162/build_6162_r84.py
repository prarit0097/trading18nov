from base64 import b32encode
from collections import defaultdict
from csv import DictReader
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_DOWN
from email.utils import parsedate_to_datetime
from hashlib import sha1, sha256
from pathlib import Path
import gzip
import json
import re
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
A = ROOT / "public"
D = Decimal
MEMENTO_NAME = "capture-2-20260618023945.html"
MEMENTO_SHA = "054a0963ef92cdc7cef475cb969299bc79592f9f8cbf12cfe86c19a5169e3eed"
MEMENTO_WARC_SHA1_B32 = "VLSVT335HFJTFN4ORKKIK4XBVUINXPDQ"
MEMENTO_URL = "https://web.archive.org/web/20260618023945id_/https://www.bybit.com/zh-TW/earn/dual-asset-mining/"
MAINDAY = "2026-06-18"
CORE_DAYS = (MAINDAY, "2024-07-09", "2025-10-07", "2026-10-31")

def load(path):
    return json.loads(path.read_bytes())

def ms(iso):
    return int(datetime.fromisoformat(iso).timestamp()) * 1000

def utc(t):
    return datetime.fromtimestamp(int(t) / 1000, tz=timezone.utc).isoformat()

def decimal(x):
    return D(x.replace(",", ""))

def subwindow(day, a, b):
    return [ms(day+"T"+s+"+00:00") for s in (a,b)]

def bounds(values):
    return [min(values), max(values)]

def pair_rows(stem):
    a,b = [load(A / (stem + f"-{host}.json")) for host in ("api.bybit.com", "api.bybitglobal.com")]
    assert a["retCode"] == b["retCode"] == 0
    assert a["result"] == b["result"], stem
    return sorted(a["result"]["list"], key=lambda row:int(row[0]))

def market(day):
    source = A / f"BTCUSDT_{day}.csv.gz"
    # Wider [07:29,08:01) covers both exact displayed minute and the official 08:00 clocks.
    t29,t01 = subwindow(day, "07:29:00", "08:01:00")
    t30,t00 = subwindow(day, "07:30:00", "08:00:00")
    parts = defaultdict(list)
    prior = None
    quote_before_window = None
    seen_ids = set()
    with gzip.open(source, "rt", encoding="utf8", newline="") as archive:
        for row in DictReader(archive):
            t = int(row["timestamp"])
            if t < t29:
                quote_before_window = row
                continue
            if t >= t01:
                break
            key = (t, int(row["id"]))
            assert prior is None or prior < key, (day, prior, key)
            prior = key
            assert key[1] not in seen_ids
            seen_ids.add(key[1])
            row_data = (t,D(row["price"]), D(row["volume"]), row["side"], key[1])
            parts[t // 60_000 * 60_000].append(row_data)
    assert quote_before_window
    assert list(parts) == list(range(t29, t01, 60_000)), day
    candles = {int(r[0]): tuple(D(v) for v in r[1:]) for r in pair_rows("window-"+day)}
    prices_close = []
    volumes_differences = []
    price_mismatches = []
    prior_close = D(quote_before_window["price"])
    carry_forward_ohlc = 0
    window_prices = []
    for minute, events in parts.items():
        opening, h, l, close, volume, turnover = candles[minute]
        actual = [p for _,p,_,_,_ in events]
        raw_ohlc = (actual[0], max(actual), min(actual), actual[-1])
        carried_ohlc = (prior_close, max(prior_close, max(actual)), min(prior_close, min(actual)), actual[-1])
        if (opening,h,l,close) != raw_ohlc:
            if (opening,h,l,close) == carried_ohlc:
                carry_forward_ohlc += 1
            else:
                price_mismatches.append({"time":utc(minute), "candle":list(map(str,(opening,h,l,close))),
                                         "raw":list(map(str,raw_ohlc)), "carry":list(map(str,carried_ohlc))})
        prior_close = D(actual[-1])
        q = sum(event[2] for event in events)
        quote = sum(event[1]*event[2] for event in events)
        if q != volume or quote != turnover:
            volumes_differences.append({
                "time": utc(minute), "trade_base": str(q), "kline_base": str(volume),
                "trade_quote": str(quote), "kline_quote": str(turnover),
            })
        if t30 <= minute < t00:
            prices_close.append(close)
            window_prices.extend(events)
    assert len(prices_close) == 30
    assert not price_mismatches and not volumes_differences, (day, price_mismatches, volumes_differences)
    all_events = [row for _, group in sorted(parts.items()) for row in group]
    full = [r for r in all_events if t29 <= r[0] < t01]
    volume = sum(r[2] for r in window_prices)
    calc_vwap = sum(r[1] * r[2] for r in window_prices) / volume
    raw_avg = sum(r[1] for r in window_prices) / len(window_prices)
    close_avg = sum(prices_close) / len(prices_close)
    price_prior = [row for row in full if row[0] < t30][-1][1]
    weighted = 0
    t_prev = t30
    for row in window_prices:
        weighted += (row[0]-t_prev)*price_prior
        price_prior, t_prev = row[1], row[0]
    weighted += (t00-t_prev)*price_prior
    lower, upper = bounds([row[1] for row in full])
    candle_low = min(value[2] for t,value in candles.items() if t29<=t<t01)
    candle_high = max(value[1] for t,value in candles.items() if t29<=t<t01)
    return {
        "date": day,
        "spot_raw_price_union_min_max": [str(lower), str(upper)],
        "spot_30min_raw_min_max": [str(v) for v in bounds([row[1] for row in window_prices])],
        "spot_30min_print_count": len(window_prices), "spot_32min_print_count": len(full),
        "spot_30min_buy_sell_print_counts": {
            side:sum(r[3].lower()==side for r in window_prices) for side in ("buy","sell")
        },
        "matching_ohlc_minutes": 32 - len(price_mismatches),
        "minutes_with_prior_close_in_ohlc":carry_forward_ohlc,
        "unreconciled_ohlc":price_mismatches,
        "spot_wider_print_and_ohlc_union_min_max":[str(min(lower,candle_low)),str(max(upper,candle_high))],
        "quote_or_base_volume_difference_count": len(volumes_differences),
        "wider_window_utc": [utc(t29),utc(t01)],
        "full_window_utc": [utc(t30),utc(t00)],
        "diagnostic_estimators_usdt": {
            "raw_vwap":str(calc_vwap), "raw_print_average":str(raw_avg),
            "mean_of_30_spot_minute_closes":str(close_avg),
            "millisecond_weighted_spot_last_print":str(weighted / (t00-t30)),
        },
        "fundamental_limit": "Neither the candle series nor individual trades is the platform's published official product fixing or booked account cashflow.",
    }

def extract_product(meta):
    data = (A / MEMENTO_NAME).read_bytes()
    assert sha256(data).hexdigest() == MEMENTO_SHA
    assert b32encode(sha1(data).digest()).decode() == MEMENTO_WARC_SHA1_B32
    assert meta["cdx_base32_sha1"] == MEMENTO_WARC_SHA1_B32
    a,b = [parsedate_to_datetime(meta[k]) for k in ("memento_datetime","archive_response")]
    assert a == b == datetime.fromisoformat("2026-06-18T02:39:45+00:00")
    html = BeautifulSoup(data.decode("utf-8"), "html.parser")
    plain = " ".join(html.stripped_strings)
    expression = (
        r"申購金額 (100) USDT 目標價格 (64,791\.3) 結算\(UTC\) 8 H (2026-06-18 07:59)"
        r" APR (644\.63) % 指數價格 (64,791\.57).*?BTC (0\.00155250) (0\.00154341) \+ (0\.00000908)"
    )
    principle, strike, clock, apr, index_displayed, total, base, coupon = re.search(expression, plain).groups()
    assert "平均指數價格" in data.decode("utf8")
    preview = {
        "principal_usdt": principle, "strike_usdt_per_btc": str(decimal(strike)),
        "maturity_label_utc": clock, "term_hours": 8,
        "display_apr_percent": apr, "display_index_usdt_per_btc": str(decimal(index_displayed)),
        "published_conditional_btc_proceeds": total, "conditional_btc_principal_component": base,
        "conditional_btc_yield_component": coupon,
    }
    table = max(html.find_all("table"), key=lambda x:len(x.find_all("tr")))
    rows = []
    for row in table.find_all("tr"):
        fields = [c.get_text(" ", strip=True) for c in row.find_all("td")]
        assert len(fields)==5 and (fields[1],fields[2],fields[4])==("2026-06-18 07:59","8 時","立即購買")
        strike_value=fields[0].split()[-2]
        rows.append({
            "strike_usdt_per_btc": str(decimal(strike_value)),
            "display_apr_percent": fields[3].rstrip("%"),
            "vip_only": fields[0].startswith("VIP"),
            "term_hours": 8, "maturity_label_utc": fields[1],
        })
    assert len(rows)==15 and sum(x["vip_only"] for x in rows)==8
    assert rows[8]["strike_usdt_per_btc"]==preview["strike_usdt_per_btc"]
    assert rows[8]["display_apr_percent"]=="644.64"
    return preview, rows

def model(offer, low, high, amount):
    k = D(offer["strike_usdt_per_btc"])
    apr = D(offer["display_apr_percent"])/100
    accrued = amount * apr * D(offer["term_hours"]) / (24*365)
    pay_usdt = amount + accrued
    pay_btc = pay_usdt / k
    if high <= k:
        branch = "BTC"
    elif low > k:
        branch = "USDT"
    else:
        branch = "indeterminate across the observed envelope"
    return {
        "implied_accrued_amount_usdt_at_strike": str(accrued),
        "conditional_gross_usdt_payout": str(pay_usdt),
        "conditional_gross_btc_payout": str(pay_btc),
        "conditional_btc_payout_marked_gross_pnl_range_usdt": [
            str(pay_btc * low - amount), str(pay_btc * high - amount)
        ],
        "settlement_branch_under_reference_envelope": branch,
    }

def capture_index():
    price = D("64791.57")
    spot = pair_rows("spot-capture")
    index = pair_rows("index-capture")
    low = min(D(row[3]) for row in spot+index)
    high = max(D(row[2]) for row in spot+index)
    assert price > high
    return {
        "near_capture_one_minute_joint_range_usdt": [str(low),str(high)],
        "quote_index_display": str(price),
        "freshness_boundary": "Displayed quote index is above every public spot or linear index candle high in 02:38–02:41 UTC. Capture predates expiry, but it does not certify an executable quote at 02:39:45 or exact quote generation time.",
        "reference_data_window_utc": [utc(spot[0][0]), utc(int(spot[-1][0])+60_000)],
    }

def main():
    memento = load(ROOT / "memento6162.json")
    market_files = load(ROOT / "market-archive6162.json")
    faq = load(ROOT / "faq-images6162.json")
    probe = load(ROOT / "probe-manifest.json")
    for key, item in (market_files | faq | probe).items():
        if "sha256" in item:
            assert sha256((A / key).read_bytes()).hexdigest()==item["sha256"]
    preview, listing = extract_product(memento[MEMENTO_NAME])
    markets = {day:market(day) for day in CORE_DAYS}
    mainmarket = markets[MAINDAY]
    indexrows=pair_rows("index-expiry")
    wide_start,wide_end=subwindow(MAINDAY, "07:29:00","08:01:00")
    start, end = subwindow(MAINDAY, "07:30:00", "08:00:00")
    index_all=[r for r in indexrows if wide_start<=int(r[0])<wide_end]
    index_selected=[r for r in indexrows if start<=int(r[0])<end]
    assert len(index_all)==32 and len(index_selected)==30
    min_index, max_index=min(D(r[3]) for r in index_all),max(D(r[2]) for r in index_all)
    spot_min, spot_max = [D(p) for p in mainmarket["spot_wider_print_and_ohlc_union_min_max"]]
    overall_min,overall_max=min(spot_min,min_index),max(spot_max,max_index)
    mainmarket["linear_index_tracing_diagnostic"] = {
        "index_minute_candle_count_30min": len(index_selected), "index_minute_candle_count_wide": len(index_all),
        "wide_low_high": [str(min_index),str(max_index)],
        "thirty_minute_average_of_minute_closes":str(sum(D(r[4]) for r in index_selected)/len(index_selected)),
    }
    mainmarket["joint_spot_and_reference_index_wider_envelope"]=[str(overall_min),str(overall_max)]
    amount = D(preview["principal_usdt"])
    scenario=model(preview,overall_min,overall_max,amount)
    one_sat = D(".00000001")
    display_round = lambda s:D(s).quantize(one_sat,rounding=ROUND_DOWN)
    modeled_btc=display_round(scenario["conditional_gross_btc_payout"])
    modeled_coupon=display_round(D(scenario["conditional_gross_btc_payout"])-amount / D(preview["strike_usdt_per_btc"]))
    assert modeled_btc==D(preview["published_conditional_btc_proceeds"])
    assert modeled_coupon==D(preview["conditional_btc_yield_component"])
    assert (amount/D(preview["strike_usdt_per_btc"])).quantize(one_sat,rounding=ROUND_DOWN)==D(preview["conditional_btc_principal_component"])
    assert scenario["settlement_branch_under_reference_envelope"]=="BTC"
    preview |= scenario
    preview["marked_break_even_price_using_displayed_btc_payout_usdt_per_btc"]=str(amount/modeled_btc)
    preview["marked_pnl_range_at_published_btc_amount_using_joint_envelope_usdt"]=[
        str(modeled_btc*bound-amount) for bound in (overall_min,overall_max)
    ]
    proxy_prices = {
        key: D(value) for key, value in mainmarket["diagnostic_estimators_usdt"].items()
    }
    proxy_prices["mean_of_30_linear_index_minute_closes"] = D(
        mainmarket["linear_index_tracing_diagnostic"]["thirty_minute_average_of_minute_closes"]
    )
    preview["illustrative_mark_values_by_estimator_before_unverified_costs"] = {
        key: str(modeled_btc * value - amount) for key, value in proxy_prices.items()
    }
    preview["branch_and_reconciliation"] = (
        "Every tested available price is below the displayed 64791.3 strike. The publisher's BTC branch formula matches the archived "
        "display to eight decimals. The exact official product fixing, native booked credit, accepted APR, exact fee and executable final "
        "quote were not witnessed. BTC marked P&L spans gain and loss across the conservative observed envelope."
    )
    offers = [row | model(row,overall_min,overall_max,amount) for row in listing]
    # Quote-set comparison only. These are alternative offers sharing a single expiry.
    reg = [r for r in offers if not r["vip_only"]]
    assert [r["settlement_branch_under_reference_envelope"] for r in reg[:3]]==[
        "BTC","indeterminate across the observed envelope","USDT"
    ]

    trial_presets={
        "2024-07-09": ("faq-04.png", "1000", [("55695","444.55"),("54500","245.73"),("54000","174.97"),("53000","127.49"),("52500","38.15")]),
        "2025-10-07": ("faq-05.png", "100", [("124000","221.22"),("123500","190.82"),("123000","138.86"),
                                            ("122500","98.91"),("122000","97.72"),("121500","69.47"),("123445","225.18")]),
    }
    exact_entry = pair_rows("entry-2025-10-06")
    entry_limits = [min(D(x[3]) for x in exact_entry), max(D(x[2]) for x in exact_entry)]
    assert D("123931.67") > entry_limits[1]
    trial_cases={}
    for date,(name,investment,source_offers) in trial_presets.items():
        spot_floor,spot_ceiling = [D(x) for x in markets[date]["spot_wider_print_and_ohlc_union_min_max"]]
        models=[]
        for strike,rate in source_offers:
            row={"strike_usdt_per_btc":strike,"display_apr_percent":rate,"term_hours":24}
            modeled=model(row,spot_floor,spot_ceiling,D(investment))
            credit_usdt=D(modeled["implied_accrued_amount_usdt_at_strike"])
            models.append(row | {
                "conditional_credit_if_usdt_only": str(credit_usdt),
                "conditional_credit_if_btc_only": str(credit_usdt/D(strike)),
                "spot_range_only_branch":modeled["settlement_branch_under_reference_envelope"],
            })
        trial_cases[date] = {
            "image": faq[name], "displayed_voucher_principal_usdt": investment,
            "implied_reward_only_models": models,
            "scope": "Public tutorial illustration and corresponding independently observed mainnet spot data. Coupon principal is excluded by the current help centre disclosure. Captured screenshots do not prove any offer was accepted or a branded testnet image was tied to production. No payout score.",
        }
    trial_cases["2025-10-07"]["adjacent_unbound_confirmation"] = {
        "image": faq["faq-07.png"], "displayed_order_time_utc": "2025-10-06 08:06",
        "displayed_amount": "100 USDT Trial Fund", "displayed_apr_percent": "205.02",
        "displayed_maturity_utc": "2025-10-07 07:59",
        "offer_screen_index": "123931.67", "near_confirmation_spot_min_max":[str(v) for v in entry_limits],
        "boundary": "Confirmation image leaves asset and strike invisible, and its shown APR does not match any extracted offer row. Market state does not tie that confirmation to the quote preview.",
    }
    mnt={
        "assets":[faq["faq-06.png"],faq["faq-08.png"]],
        "scope":"Paired official 66.6667-USDT MNT Trial Fund tutorial panels, separate from BTC catalogue case.",
        "illustrated_checkout_estimate":{"strike":"1.2903","apr_percent":"1019.70","clock_utc":"2025-11-03 08:09"},
        "illustrated_active_state":{"strike":"1.2885","apr_percent":"1017.00","clock_utc":"2025-11-03 08:10:06",
                                     "maturity_utc":"2025-11-04 07:59:59","state":"Active","settlement_price":"unshown","actual_proceeds":"unshown"},
        "interpretation":"Guide panels differ between indicative and active selections; do not treat their serial linkage as a proven single backend order. Assets are served by the issuer's testnet file host. This corroborates the documented distinction among displayed offers, successful subscription and booked terminal credits.",
    }
    payload={
        "id":6162,"title":"Bybit Dual Asset BTC Buy Low",
        "coverage":[[6162,"Pending · contemporaneous Bybit BTC Buy Low offer to maturity verified",
            "A timestamped public mainnet issuer archive fixes an 8-hour BTC Buy Low preview (100 USDT, 64,791.3 strike, 644.63% display APR). Full public spot and index data put the price below strike and the authored 0.00155250 BTC conditional payout reproduces exactly to display precision. Actual fixing, accepted rate, booking and fee evidence remain missing. The public model is unscored."]],
        "results": [],
        "metrics": [],
        "exact_mainnet_public_offer":{
            "source":"https://www.bybit.com/zh-TW/earn/dual-asset-mining/","memento":MEMENTO_URL,
            "capture_utc":"2026-06-18T02:39:45+00:00","origin_date_matches_memento":True,
            "body_sha256":MEMENTO_SHA,"archive_cdx_payload_sha1_base32":MEMENTO_WARC_SHA1_B32,
            "preview":preview,"listed_offer_rows":offers,"capture_quote_freshness_check":capture_index(),
            "declared_method_differences":"Captured June UI uses an average index-price description while later issuer terms say spot market price. Check both independently. July 22 2026 terms effective date is later than the June 18 product, so their no-separate-fee policy is not applied retroactively.",
        },
        "maturity_market_evidence":markets,
        "separate_issuer_tutorial_trial_fund_controls":trial_cases,
        "separate_mnt_preview_vs_active_controls":mnt,
        "official_order_verification_fields":{
            "order":"https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/order",
            "position":"https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/position",
            "tax_csv_fields":"https://bybit-exchange.github.io/docs/tax/explain#5-dualasset-swap-history",
            "scope":"The authenticated order, position and tax-export schema can bind the actual accepted APY, strike and official settlement fields. The public fixture is a different testnet ETH order snapshot with blank price, zero proceeds and Active position. Existing account permissions were not involved.",
        },
        "source_notes":{
            "same_guide_image_urls":{"guide_locales_with_the_exact_17_en_image_urls":[
                name for name,item in probe.items() if name.startswith("guide-")
                and item.get("image_candidates")==probe["guide-en.html"]["image_candidates"]
            ]},
            "earlier_archive_probe_counts":{"requested_captures":len(memento),"fetched_http_200":sum(x.get("status")==200 for x in memento.values())},
            "public_docs_only":True,"current_terms":"https://www.bybit.com/common-static/compliance/legal/BYBIT/bf25b3dc46f6202a02c4f14b54682151.pdf",
            "public_market_archive":"https://public.bybit.com/spot/BTCUSDT/",
        },
        "remaining_dependency":"A terminal BTC Buy Low receipt showing accepted order key, BTC/USDT, principal, confirmed APR precision and duration, maturity/clock, Bybit's actual product settlement reference, credited amount/asset/fee and wallet posting. The June offer image can anchor payoff scenarios and branch certainty under its evidenced public price bounds, never a credited P&L or independent win rate.",
        "market_file_receipts":market_files,
        "faq_file_receipts":faq,
    }
    path=ROOT / "nonpine-round84-bybit-buy-low-6162.json"
    path.write_text(json.dumps(payload,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
    print(path,sha256(path.read_bytes()).hexdigest())
    for day,r in markets.items(): print(day,r["spot_30min_print_count"],r["spot_raw_price_union_min_max"],r["diagnostic_estimators_usdt"])
    print("Scope 15 offers from archived issuer public page, modeled preview mark range",
          preview["marked_pnl_range_at_published_btc_amount_using_joint_envelope_usdt"])
    print("All branch labels", [r["settlement_branch_under_reference_envelope"] for r in offers])

if __name__ == "__main__":
    main()
