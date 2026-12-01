import ast
from collections import Counter
import csv
from datetime import datetime, timedelta, timezone
from fractions import Fraction
import hashlib
import io
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

root = Path(sys.argv[1])
out = Path(sys.argv[2])
manifest_file = root / 'binance-archive-manifest.json'
manifest_bytes = manifest_file.read_bytes()
manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()
assert manifest_sha == '73c48c88925bf32e9453130281d00bcf9f21358c568330f044501a255fa6c2dc'
manifest = json.loads(manifest_bytes)
source = (root / '4547.md').read_text(encoding='utf-8')
selector = (root / '4548.md').read_text(encoding='utf-8')
core = re.search(r'``` python\r?\n(.*?)\r?\n```', source, re.S).group(1)
universe = next(ast.literal_eval(node.value) for node in ast.parse(core).body
                if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'SYMBOLS' for t in node.targets))
assert len(universe) == len(set(universe)) == 51
assert re.search(r'\|bfCount\|168\|', source)
assert 'record = records[-1]' in selector and 'bfRecord = records[-bfCount]' in selector
assert 'bfCount = _G("bfCount") + 1' in selector
assert 'maxSymbol = symbolList[chgs.index(maxChg)]' in selector
lookback = 168
period = 900_000
majors = {'BTC_USDT', 'ETH_USDT'}
def stamp(iso):
    return int(datetime.fromisoformat(iso).replace(tzinfo=timezone.utc).timestamp()) * 1000
def iso(value):
    return datetime.fromtimestamp(value / 1000, timezone.utc).isoformat()
def filename(symbol, month):
    return f'{symbol.replace("_","")}-15m-{month}.zip'

june = stamp('2022-06-01')
read_begin, read_end = june - (lookback + 1) * period, june + 96 * period
relevant = {}
files = []
for symbol in universe:
    relevant[symbol] = {}
    for month in ['2022-05', '2022-06']:
        name = filename(symbol, month)
        payload = (root / name).read_bytes()
        checksum = hashlib.sha256(payload).hexdigest()
        assert checksum == manifest[name]['sha256']
        files.append(name)
        with ZipFile(io.BytesIO(payload)) as archive, archive.open(archive.namelist()[0]) as raw:
            for fields in csv.reader(io.TextIOWrapper(raw, encoding='utf-8')):
                if not fields[0].isdigit():
                    continue
                clock = int(fields[0])
                if read_begin <= clock < read_end:
                    assert int(fields[6]) == clock + period - 1 and clock not in relevant[symbol]
                    relevant[symbol][clock] = Fraction(fields[1]), int(fields[8])

def evaluate(first, stop):
    wins = Counter()
    major = []
    invalid = []
    sc_trades = []
    for clock in range(first, stop, period):
        candle_now = [relevant[symbol][clock] for symbol in universe]
        candle_then = [relevant[symbol][clock - lookback * period] for symbol in universe]
        zero_trade = [symbol for symbol,now,then in zip(universe,candle_now,candle_then) if now[1] == 0 or then[1] == 0]
        if zero_trade:
            invalid.append({'bar_open_utc':iso(clock),'zero_trade_members':zero_trade})
            continue
        returns=[abs(now[0]-then[0])/then[0] for now,then in zip(candle_now,candle_then)]
        winner=universe[returns.index(max(returns))]
        wins[winner] += 1
        if winner in majors:
            major.append({'bar_open_utc':iso(clock),'symbol':winner})
        sc_trades.append(relevant['SC_USDT'][clock][1])
    return {'evaluated_clocks': (stop-first)//period, 'valid_clocks':sum(wins.values()), 'winner_counts':dict(sorted(wins.items())),
            'invalid_comparisons':invalid, 'major_candidates':major, 'sc_current_candle_min_trades':min(sc_trades,default=None)}

assert all(list(sorted(rows)) == list(range(read_begin,read_end,period)) for rows in relevant.values())
june_open = evaluate(june, read_end)
june_closed_decision = evaluate(june - period, read_end - period)
april_inputs = [filename(s,'2022-04') for s in universe if (root / filename(s,'2022-04')).is_file()]
prior = json.loads((root / 'fmz-native-round75-4547-ghost-trend.json').read_bytes())
assert prior['authored_symbols'] == universe
assert prior['authored_numeric_fmz_defaults']['bfCount'] == lookback
prior_candidates = prior['portfolio_rank_sensitivity']['15m']['earlier_active_basket']['btc_eth_candidates']
assert len(prior_candidates) == 4 and all(x['bar_open_utc'].startswith('2022-06-14') for x in prior_candidates)
assert not june_open['major_candidates'] and not june_closed_decision['major_candidates']
assert june_open['valid_clocks'] == june_closed_decision['valid_clocks'] == 96
report = {'source_revision':prior['source_revision'], 'sc_delisted_utc':prior['sc_delisting_utc'],
          'manifest_sha256':manifest_sha, 'archived_15m_files_verified':len(files),
          'symbols':len(universe), 'lookback_bars':lookback, 'earliest_bar_read_utc':iso(read_begin),
          'june_1_utc_bar_open_clocks':june_open, 'june_1_utc_completed_bar_decision_clocks':june_closed_decision,
          'may_1_calendar_date':{'expected_first_lookback_bar_utc':'2022-04-29T06:00:00+00:00','cached_april_15m_market_count':len(april_inputs),
                                 'matching_april_files':april_inputs},
          'existing_major_candidates_all_dates':[{'symbol':x['symbol'],'bar_open_utc':x['bar_open_utc']} for x in prior_candidates],
          'quote_request':'Skipped because the only warm and serviceable first-of-month date has no BTC or ETH selector wins.',
          'adapter':'Prior calibration remains unresolved for an original June 2022 deployed clock or any subsequent qualified candidate.',
          'results':[]}
out.write_text(json.dumps(report,ensure_ascii=True,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report,ensure_ascii=True))
print('report '+hashlib.sha256(out.read_bytes()).hexdigest())
