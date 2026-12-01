"""Check two public native report trades against Binance archives and published checksums."""
from datetime import UTC, datetime
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import csv
import json
import sys


def load_archive(folder, file, expected):
    path=folder/file
    assert (folder/(file+".CHECKSUM")).read_text().split()[0] == expected
    assert sha256(path.read_bytes()).hexdigest() == expected
    with ZipFile(path) as archive:
        assert archive.testzip() is None
        return list(csv.reader(archive.read(archive.namelist()[0]).decode().splitlines()))


def utc(hour):
    return int(datetime(2022,4,20,hour,tzinfo=UTC).timestamp()*1000)


def main(folder, target):
    source=(folder/"4957.md").read_bytes()
    fingerprint="df33a6ce2ba1b7113244125800abe0dd064bf94b49121effdf22f78d8cdfc0fd"
    assert sha256(source).hexdigest() == fingerprint
    rules=source.decode()
    for required in ("'CRYPTOCAP:TOTAL2'", "input.string('120'", "input(4,",
                     "close[1], lookahead=barmerge.lookahead_on",
                     "RSI_ref / RSI_close", 'strategy.entry("long", strategy.short)'):
        assert required in rules

    prefix="https://data.binance.vision/data/futures/um/"
    archives=[
        ("daily/klines/BTCUSDT/1h/","BTCUSDT-1h-2022-04-20.zip","cf0d711cd371deddad3c451c40e89c91df54e381ba02b0dd64ca4f8059d60d6f"),
        ("daily/markPriceKlines/BTCUSDT/1m/","BTCUSDT-1m-2022-04-20.zip","145731033640a7876d9b6947c5c5afb318e2561a4db02b1e4b3b60fd8ce7da65"),
        ("monthly/fundingRate/BTCUSDT/","BTCUSDT-fundingRate-2022-04.zip","57e2776cc68b3169fc9f8632dad67278f470cd453407a8ebe6c87963c8a31357"),
    ]
    candles,mark,rate=[load_archive(folder,file,digest) for _,file,digest in archives]
    open_prices={int(row[0]):D(row[1]) for row in candles if row[0].isdigit()}
    assert sorted(open_prices)==[utc(h) for h in range(24)]

    # Publicly shown report values, manually transcribed from two terminal closes.
    price_pairs=[(D("41426.5"),D("41449.2")),(D("41449.2"),D("41448.3"))]
    reports=[(6080,8,9,-1,D("119.45"),D("-2711.62")),
             (6081,9,11,1,D("119.32"),D("-107.39"))]
    offsets=[]
    for offset in range(-12,13):
        if all(open_prices.get(utc(start-offset))==p and open_prices.get(utc(stop-offset))==q
               for (_,start,stop,*_),(p,q) in zip(reports,price_pairs,strict=True)
               if 0<=start-offset<24 and 0<=stop-offset<24) and all(
               0<=start-offset<24 and 0<=stop-offset<24 for _,start,stop,*_ in reports):
            offsets.append(offset)
    assert offsets==[2]
    event=next(x for x in rate if x[0]==str(utc(8)+3))
    assert event[1:] == ["8","0.00009543"]
    archive_mark=next(x for x in mark if x[0]==str(utc(8)))
    assert archive_mark[1:4]==["41325.60000000","41327.40000000","41321.34006638"]
    api=json.loads((folder/"funding-rate-api.json").read_bytes())
    assert [(x["symbol"],x["fundingTime"],x["fundingRate"]) for x in api]==[
        ("BTCUSDT",int(event[0]),event[2])]

    fee=D("0.0004")
    gross_total=fee_total=funding_total=D(0)
    conservative_lo=conservative_hi=D(0)
    for (_,_,_,direction,count,gross),(price_in,price_out) in zip(reports,price_pairs,strict=True):
        unit_gross=direction*(price_out-price_in)
        quantity=gross/unit_gross
        assert quantity.quantize(D("0.01"))==count
        volume_cost=(price_in+price_out)*fee
        gross_total+=gross
        fee_total+=quantity*volume_cost
        unit_fund=D(0) if direction<0 else D(event[2])*D(archive_mark[1])
        funding_total-=quantity*unit_fund
        qty_floor=(gross+D("0.005"))/unit_gross
        qty_ceil=(gross-D("0.005"))/unit_gross
        assert qty_floor<=quantity<=qty_ceil
        unit_cost_lo=volume_cost+(D(archive_mark[3])*D(event[2]) if direction>0 else 0)
        unit_cost_hi=volume_cost+(D(archive_mark[2])*D(event[2]) if direction>0 else 0)
        conservative_lo+=gross-D("0.005")-qty_ceil*unit_cost_hi
        conservative_hi+=gross+D("0.005")-qty_floor*unit_cost_lo

    model_net=gross_total-fee_total+funding_total
    assert conservative_lo<=model_net<=conservative_hi<gross_total<0
    gross=D("102066410.09")-D("98120646.37")
    assert gross==D("3945763.72")
    observed_report={
        "period_as_displayed": "2020-01-01 01:00 to 2022-04-20 13:00",
        "market": "BINANCE:BTCUSDTPERP", "bar": "1h", "auxiliary": "CRYPTOCAP:TOTAL2 2h",
        "initial_capital_usdt": 1000000, "size": "100% equity", "pyramiding": 1, "commissions": 0, "slippage_ticks": 0,
        "closed_trades": 6081, "profitable_trades": 3456, "calculated_win_rate": 3456/6081, "open_trades": 1,
        "closed_pnl_report_units": float(gross), "reported_open_pnl": -46941.94, "reported_total_pnl": 3898821.78,
        "closed_drawdown_report_units": 3703798.20, "intrabar_drawdown_report_units": 3703798.46,
        "reported_drawdown_pct": 55.45,
        "note": "Symbol properties display USDT. Summary metric currency renders NONE. Published marks, commissions and fills are from the author-visible simulated report.",
    }
    assert D(str(observed_report["reported_total_pnl"]))==gross+D(str(observed_report["reported_open_pnl"]))
    result={
        "coverage": [[4957, "Pending · Publisher BTC/TOTAL2 report and two fill pairs verified",
                      "Original 1h BTC chart and 2h TOTAL2 yield 6,081 published zero-cost closed trades. Two terminal reversals match Binance UTC opens and their fee/funding bounds are verified. Whole-period after-cost replay and the separate FMZ 2023 window remain unverified."]],
        "results": [], "public_source_url":"https://www.tradingview.com/script/4HXzjfjl-RSI-correlation-with-cryptoindices-strategy-version/",
        "fmz_publication":"https://www.fmz.com/strategy/432350", "pinned_markdown_sha256":fingerprint,
        "published_btc_before_costs":observed_report,
        "independent_diagnostic":{
            "date_utc":"2022-04-20", "closed_trade_ids_checked":[6080,6081], "open_price_points_matched":3,
            "displayed_clock_offset_hours_for_these_points":2,
            "closed_scope_gross_usdt":str(gross_total), "modeled_taker_rate":str(fee),
            "modeled_fees_usdt":str(fee_total.quantize(D(".01"))),
            "funding_signed_usdt":str(funding_total.quantize(D(".01"))),
            "funding_reference":"08:00:00.003 UTC archive rate with same-minute archived mark range",
            "modeled_net_after_fees_and_funding_usdt":str(model_net.quantize(D(".01"))),
            "bounded_net_including_displayed_rounding_and_mark_range_usdt":[
                str(conservative_lo.quantize(D(".01"),rounding="ROUND_FLOOR")),
                str(conservative_hi.quantize(D(".01"),rounding="ROUND_CEILING"))],
            "limits":"Two already-published trades only. Inferred quantity from displayed closed P&L, checked against displayed rounded sizes. No spread or execution slippage. The source signal history and resulting compounding under costs were not recalculated.",
        },
        "public_binance_evidence":[{"url":prefix+route+name,"sha256":digest} for route,name,digest in archives],
    }
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    print("Matched three Binance UTC opens, checked archive and API funding, and bounded two-trade net",
          round(conservative_lo,2),round(conservative_hi,2))


if __name__=="__main__":
    main(*map(Path,sys.argv[1:]))
