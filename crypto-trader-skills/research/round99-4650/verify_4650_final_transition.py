"""Verify the authored FMZ chart's final long-to-short transition."""

import argparse
import csv
from collections import Counter
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from hashlib import file_digest
import io
import json
from math import gcd
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

IMAGE_SHA = "344748d52267e5e4fe1f728dfce0b525be5fd66a30ac1468734e3f559c47e3ae"
SOURCE_SHA = "f76283aab8d7edaf96390e79f1ef205368dd728826ed3a7b063084c9f229af7c"
CHECKSUMS = {
    "BTCUSDT-1h-2023-08.zip": "599daa607ff593666036fe742d8272de6e0e9d284cd7d41d6585cf53baa20ca2",
    "BTCUSDT-1m-2023-09.zip": "ea43f6e612b54e165c47ea30955b8d9e825b1d3ad1846f12c03ad0f0fced9029",
}


def verify(path, expected):
    with path.open("rb") as stream:
        assert file_digest(stream, "sha256").hexdigest() == expected, path.name


def rows(path):
    with ZipFile(path) as zipfile, zipfile.open(zipfile.namelist()[0]) as file:
        for row in csv.reader(io.TextIOWrapper(file, encoding="ascii", newline="")):
            if row and row[0].isdigit():
                yield row


def read_bars(path):
    return {datetime.fromtimestamp(int(row[0]) / 1000, UTC): tuple(map(D, row[1:5]))
            for row in rows(path)}


def price(y):
    return D(36000) - (D(y) - D(412)) * D(15000) / D(355)


def marker(image, box, color):
    left, top, right, bottom = box
    points = [(x,y) for x in range(left,right) for y in range(top,bottom)
              if image.getpixel((x,y)) == color]
    return {"exact_pixels":len(points), "dominant_columns":Counter(x for x,_ in points).most_common(2),
            "first_row":min(y for _,y in points),"last_row":max(y for _,y in points)}


def read_chart(image):
    markers = {
        "september_1_long":marker(image, (1195,717,1207,745), (57,96,248)),
        "september_11_close":marker(image, (1255,620,1267,642), (194,41,243)),
        "september_11_short":marker(image, (1255,573,1267,593), (233,60,75)),
    }
    assert [r["exact_pixels"] for r in markers.values()] == [40,37,40]
    assert {x for x,_ in markers["september_11_close"]["dominant_columns"]} == {1260,1261}
    assert {x for x,_ in markers["september_11_short"]["dominant_columns"]} == {1260,1261}
    assert all(image.getpixel((x,1691)) == (160,164,239) for x in range(1341,1392))
    assert all(image.getpixel((x,1697)) == (245,133,160) for x in range(1393,1571))
    take = (0,230,118)
    stop = (255,82,82)
    for x in range(1208,1256):
        assert all(image.getpixel((x,y)) == take for y in (627,628))
        assert all(image.getpixel((x,y)) == stop for y in (669,670))
    return markers, [price("670.5"),price("668.5")], [price("628.5"),price("626.5")]


def first_minute(bars, start, end, level):
    return next((t, row) for t,row in bars.items() if start<=t<end and row[2]<=level)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publisher-png", type=Path, required=True)
    parser.add_argument("--pinned-document", type=Path, required=True)
    parser.add_argument("--august-hourly", type=Path, required=True)
    parser.add_argument("--september-minute", type=Path, required=True)
    parser.add_argument("--september-trades", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args=parser.parse_args()
    verify(args.publisher_png, IMAGE_SHA)
    verify(args.pinned_document, SOURCE_SHA)
    source=args.pinned_document.read_text(encoding="utf8")
    for command in ('ma = sma(ohlc4, 3)', 'lo = input(-5.0', 'tp = input(5.0', 'sl = input(2.0',
                    'strategy.entry("Long", strategy.long, limit = long)',
                    'strategy.entry("Take", strategy.short, 0,', 'strategy.entry("Stop", strategy.short, 0,'):
        assert command in source
    verify(args.august_hourly,CHECKSUMS[args.august_hourly.name])
    verify(args.september_minute,CHECKSUMS[args.september_minute.name])
    trade_hash=args.september_trades.with_name(args.september_trades.name+".CHECKSUM").read_text().split()[0]
    verify(args.september_trades,trade_hash)
    img=Image.open(args.publisher_png).convert("RGB")
    assert img.size == (1748,1886)
    markers, stop, take = read_chart(img)
    basis=[max(stop[0]/D(".98"), take[0]/D("1.05")),min(stop[1]/D(".98"),take[1]/D("1.05"))]
    start=datetime(2023,9,1,tzinfo=UTC)
    end=datetime(2023,9,12,tzinfo=UTC)
    hourly=read_bars(args.august_hourly)
    minute=read_bars(args.september_minute)
    groups=[[hourly[start-timedelta(days=lag)+timedelta(hours=h)] for h in range(24)] for lag in (1,2,3)]
    limit=D(".95")*sum(group[0][0]+max(row[1] for row in group)+min(row[2] for row in group)+group[-1][3]
                      for group in groups)/12
    entry=first_minute(minute,start,end,limit)
    assert entry[0]==datetime(2023,9,1,15,4,tzinfo=UTC)
    until_end=[row for t,row in minute.items() if entry[0]<=t<end]
    peak=max(row[1] for row in until_end)
    assert peak==D("26451")<take[0] and max(basis[0],entry[1][2])<min(basis[1],entry[1][1])
    earliest, latest = [first_minute(minute,entry[0],end,level) for level in reversed(stop)]
    assert earliest == latest and earliest[0]==datetime(2023,9,11,14,41,tzinfo=UTC)

    price_tick = size_step = number = 0
    origin = None
    off_standard_tick = []
    for row in rows(args.september_trades):
        px,qty=D(row[1]),D(row[2])
        pi, qi = int(px*1000), int(qty*1000)
        assert pi == px*1000 and qi == qty*1000
        if origin is None:
            origin=pi
        price_tick = gcd(price_tick,pi-origin)
        size_step = gcd(size_step,qi)
        number+=1
        if pi % 100:
            off_standard_tick.append(dict(zip(("aggregate_id","price","size","first_id","last_id","time_ms","buyer_maker"), row, strict=True)))
    assert price_tick == 10 and size_step == 1 and len(off_standard_tick) == 12
    output={
        "coverage":[[4650,
          "Pending · authored UTC long close and short reversal dated; settlement unavailable",
          "The archived chart shows a September 1 BTC long and separate September 11 close and short markers. The entire raster stop band first crossed at 14:41 UTC, and no take level was reached. The dated Binance order tick is 0.10 USDT and twelve aggregate prints sit off that lattice. A short opened in this run, while the original close price, quantity, fees and literal-zero normalization are unavailable."]],
        "results":[],
        "pixel_witness":{"markers":markers,"long_band_x":[1341,1391],"short_band_x_verified":[1393,1570],
             "stop_visible_rows":[669,670],"take_visible_rows":[627,628],"one_pixel_margin_stop_band_usdt":stop,
             "one_pixel_margin_take_band_usdt":take,"common_implied_basis_band_usdt":basis},
        "utc_market_order_eligibility":{"first_long_limit_usdt":limit,"first_entry_limit_minute":entry[0].isoformat(),
              "first_entry_limit_minute_ohlc":entry[1],"highest_price_through_close_date":peak,
              "first_minute_through_entire_stop_band":earliest[0].isoformat(),"first_stop_crossing_minute_ohlc":earliest[1],
              "crossing_scope":"Bar eligibility, not modeled or historical account fill confirmation."},
        "precision_witness":{"archive_sha256":trade_hash,"aggregate_trades":number,"observed_price_difference_gcd_usdt":D(price_tick)/1000,
                             "observed_base_size_gcd_btc":D(size_step)/1000,"prior_inferred_short_open_price_usdt":"24961.199",
                             "published_order_tick_usdt":"0.10","off_0_10_usdt_tick_prints":off_standard_tick},
        "source_links":{"publisher":"https://www.fmz.com/strategy/431665",
          "publisher_screenshot":"https://www.fmz.com/upload/asset/d761aeb2d9d27ca74e.png",
          "fmz_pine_doc":"https://www.fmz.com/doc/9293",
          "tradingview_v3_reversal":"https://www.tradingview.com/pine-script-docs/v3/essential/strategies/",
          "traded_prices":"https://data.binance.vision/?prefix=data/futures/um/daily/aggTrades/BTCUSDT/",
          "binance_dated_order_tick":"https://www.binance.com/en/support/announcement/detail/81e6795b0bae49828cbd52479094a987",
          "binance_november_minimum_change":"https://www.binance.com/en/support/announcement/detail/e4384cba297a4bd2a154be644d5d76f9"},
        "input_digests":{"publisher_png":IMAGE_SHA,"pinned_document":SOURCE_SHA,"market_archives":CHECKSUMS},
        "limits":[
           "A chart marker verifies direction and date in the authored simulation and does not show the closing transaction price, filled base quantity, fees or funding.",
           "FMZ's published example logs a close for an opposite 1-unit request at 102379.8 and a separate short open at 102379.6. The two legs may have different prices. The screenshot's inferred short open basis cannot therefore be used as the prior long close receipt.",
           "TradingView v3 documents that reversal adds existing size and targets the requested residual; applying that arithmetic to zero without normalization yields flat. It does not state FMZ's historical planner behavior. The pinned FMZ port is Pine v4 and the historical 2023 FMZ template mentions defaults for omitted sizes.",
           "The two visible order markers and sustained short exclude rejected or close-only behavior for this particular run, conditional on the pinned source being the charted run. They do not identify whether the historical planner applied a minimum, default or another saved setting.",
           "Binance announced a 0.10 USDT valid-order tick from February 2022. The September archive has twelve off-tick aggregates of unknown provenance and a 0.01 USDT full-day price GCD. Neither precision convention admits the inferred 24961.199 short basis as a printed price. The separate November 2023 Binance notional notice shows a prior 5 USDT floor, insufficient to explain a 1 BTC planner minimum."
        ],
    }
    args.output.write_text(json.dumps(output,indent=2,ensure_ascii=False,default=str,sort_keys=True)+"\n",encoding="utf-8",newline="\n")
    print("closed long and subsequent short markers agree; whole-band first crossing",earliest[0].isoformat())
    print(number,D(price_tick)/1000,D(size_step)/1000)


if __name__=="__main__":
    main()

