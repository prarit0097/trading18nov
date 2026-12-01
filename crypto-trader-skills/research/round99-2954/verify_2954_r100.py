from argparse import ArgumentParser
from decimal import Decimal
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path

from PIL import Image


D = Decimal
ROOT = Path(__file__).resolve().parent
CHART_URL = 'https://www.fmz.com/upload/asset/195b667574c43be95b7.png'
SOURCE_URL = 'https://www.fmz.com/strategy/430572'
CHART_HASH = 'ed099604f8541a3a733814fcbcc6391c4d82f3d147bd61ff65ed85ba15c3ba36'
ORANGE = (247, 163, 92)
SHORT = (245, 133, 160)
LONG = (160, 164, 239)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def rows(image, x, color, start, end):
    return [y for y in range(start, end) if image.getpixel((x, y)) == color]


def main():
    parser = ArgumentParser()
    parser.add_argument('chart', type=Path)
    parser.add_argument('--output', type=Path, default=ROOT / 'nonpine-round100-2954-trade-volume-boundary.json')
    args = parser.parse_args()
    assert digest(args.chart) == CHART_HASH
    with Image.open(args.chart) as source:
        image = source.convert('RGB')
    hits = [x for x in range(20, 1708) if rows(image, x, ORANGE, 1655, 1708)]
    groups = []
    for _, run in groupby(enumerate(hits), lambda pair: pair[1] - pair[0]):
        xs = [x for _, x in run]
        y_min = min(min(rows(image, x, ORANGE, 1655, 1708)) for x in xs)
        groups.append({'horizontal_span_px': [xs[0], xs[-1]], 'top_solid_orange_row': y_min,
                       'height_to_last_solid_reference_row_px': 1708 - y_min})
    assert [r['horizontal_span_px'] for r in groups] == [[50, 54], [166, 170], [185, 189], [195, 199], [832, 836]]
    heights = [r['height_to_last_solid_reference_row_px'] for r in groups]
    assert heights == [11, 46, 22, 22, 38]

    before_largest = rows(image, 160, SHORT, 1709, 1721)
    after_largest = rows(image, 176, SHORT, 1709, 1721)
    before_terminal = rows(image, 830, SHORT, 1709, 1721)
    assert before_largest == after_largest == before_terminal == list(range(1709, 1720))
    prior_long = rows(image, 191, LONG, 1680, 1707)
    terminal_long = rows(image, 1000, LONG, 1680, 1707)
    assert len(prior_long) == 10 and len(terminal_long) == 26
    position_anchors = D('1'), D('2.336')
    tolerance = D('2')
    # A fixed two-pixel sensitivity covers loss or gain of solid rows at both color edges.
    # The chart uses one Vol/Position axis. Its renderer source and exact scale are unavailable.
    intervals = [(D(h)-tolerance, D(h)+tolerance) for h in (len(before_largest), len(terminal_long))]
    scale_min = max(low / qty for (low, _), qty in zip(intervals, position_anchors))
    scale_max = min(high / qty for (_, high), qty in zip(intervals, position_anchors))
    assert scale_min < scale_max
    for cohort, height in zip(groups, heights):
        cohort['modeled_gross_btc_2px_sensitivity'] = [(D(height)-tolerance)/scale_max, (D(height)+tolerance)/scale_min]
    largest = groups[1]['modeled_gross_btc_2px_sensitivity']
    after = groups[-1]['modeled_gross_btc_2px_sensitivity']
    assert largest[0] > D('3.6') and after[0] <= sum(position_anchors) <= after[1]

    report = {
        'id': 2954,
        'title': 'FMZ ZigZag strategy in-chart order volume',
        'coverage': [[2954, 'Pending · native volume constrains earlier turnover while order records remain absent',
                      'A new exact raster measurement finds orange volume heights of 11, 46, 22, 22 and 38 pixels. The largest cohort has an identical short-position band before and after it. Under the shared chart-axis model it implies substantial two-sided turnover that endpoint holdings alone cannot restore. The short quantity handling, weekly pivot values, within-cohort executions and venue fill capacity remain unverified.']],
        'results': [],
        'metrics': [],
        'native_trade_count_display': 11,
        'chart': {'url': CHART_URL, 'sha256': CHART_HASH},
        'strategy': {'publisher_url': SOURCE_URL},
        'volume_geometry': groups,
        'position_geometry': {'short_solid_rows': len(before_largest), 'earlier_long_solid_rows': len(prior_long),
                              'terminal_long_solid_rows': len(terminal_long), 'largest_cohort_unchanged_short_before_and_after': True},
        'calibration_sensitivity': {
            'assumption': 'Shared linear Vol/Position axis. One-BTC short and 2.336-BTC final long are visual scale anchors. Allow plus or minus two pixels per measured colored height for raster and baseline effects. This is a sensitivity and gives no exact execution quantity.',
            'implied_pixels_per_btc_interval': [scale_min, scale_max],
            'balanced_buy_and_sell_each_btc_if_short_is_exactly_one_on_both_sides': [x / 2 for x in largest],
            'final_reversal_minimum_btc_if_short_one_and_long_2_336': sum(position_anchors),
        },
        'remaining_evidence': 'Obtain the original ordering and executions behind the largest unchanged-position volume cohort and the two adjacent reversal cohorts, with native instrument, settings and time gates. The maximal volume and endpoint states do not determine how it was split. The earlier blue marker is overlapped and its exact quantity is not transcription-grade.',
    }
    args.output.write_bytes((json.dumps(report, indent=2, ensure_ascii=False, default=str) + '\n').encode())
    print(args.output.name, digest(args.output))
    print(heights, largest)


if __name__ == '__main__':
    main()

