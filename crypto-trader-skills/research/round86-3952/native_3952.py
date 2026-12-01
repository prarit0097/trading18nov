from csv import reader
from html import unescape
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import json
import re
import sys

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
sys.path.insert(0, str(ROOT / "runtime"))
import pine_compat

HOUR = 3_600_000
DAY, H4 = 24 * HOUR, 4 * HOUR
START, END = 1691971200000, 1694563200000
SOURCE_SHA = "4d54a899e3638fd582f3fcec3126da7aa72ad1314d0b4915906e99c10dc20624"
QUESTION_SHA = "e95ecf9c1ae2d8684e9d13ff534819c9ff84a36af4adfc5a5c24d5036080f419"
ACCEPTED_SHA = "e679d414adaf31f28b85b1c5d8a0825c78397851ff42e6c040c3623dd7ce4617"
OBSERVERS = '''
plot(confidence, title="Observed confidence")
plot(longCondition ? 1 : 0, title="Observed long")
plot(shortCondition ? 1 : 0, title="Observed short")
plot(closelong ? 1 : 0, title="Observed exit long")
plot(closeshort ? 1 : 0, title="Observed exit short")
plot(strategy.position_size, title="Observed quantity")
plot(strategy.openprofit, title="Observed open profit")
plot(strategy.equity, title="Observed equity")
plot(MACD, title="Observed MACD")
plot(aMACD, title="Observed MACD signal")
'''


def api_item(name):
    items = json.loads((PUBLIC / name).read_bytes())["items"]
    assert len(items) == 1
    return items[0]


def code_block(record):
    code, = [unescape(x) for x in re.findall(r"<pre><code>(.*?)</code></pre>", record["body"], re.S) if "Custom 15m strat" in x]
    return code.replace("\r\n", "\n")


def gate(code, key):
    return "".join(re.search(rf"(?m)^\s*{key}\s*=\s*(.+)$", code).group(1).split())


def shift_security(match):
    call = match[0]
    if "close[1]" in call:
        return call.replace("close[1]", "close[2]")
    return call.replace("close", "close[1]")


def source_cases():
    q, a = api_item("question3952.json"), api_item("answers3952.json")
    qr, ar = api_item("question-revisions3952.json"), api_item("answer-revisions3952.json")
    assert q["question_id"] == 68884014 and a["answer_id"] == q["accepted_answer_id"] == 68884338
    assert a["is_accepted"] and [qr["revision_number"], ar["revision_number"]] == [1, 1]
    assert qr["user"]["user_id"] == q["owner"]["user_id"] == 11996439
    assert ar["user"]["user_id"] == a["owner"]["user_id"] == 16535111
    assert "I have this script and I believe it repaints" in q["body"]
    question, answer = code_block(q), code_block(a)
    assert sha256(question.encode()).hexdigest() == QUESTION_SHA
    assert sha256(answer.encode()).hexdigest() == ACCEPTED_SHA

    raw = (PUBLIC / "source3952.md").read_bytes()
    assert sha256(raw).hexdigest() == SOURCE_SHA
    block, = re.findall(r"(?ms)^\x60{3} pinescript\n(.*?)^\x60{3}", raw.decode())
    fmz, n = re.subn(r"(?ms)^/\*backtest\n.*?^\*/\n*", "", block)
    assert n == 1 and fmz.count("step=0.0001)\x60") == 1
    legacy = fmz.replace("step=0.0001)\x60", "step=0.0001)").replace("syminfo.tickerid", "tickerid")
    gates = ("n1", "n2", "leadLine1", "leadLine2", "LS", "MACD", "aMACD", "closelong", "closeshort", "longCondition", "shortCondition")
    for name in gates:
        assert gate(legacy, name) == gate(question, name) == gate(answer, name), name
    assert gate(legacy, "confidence") == gate(question, "confidence")
    for direction in ("Long", "Short"):
        pat = f'strategy.entry("{direction}",strategy.{direction.lower()}, comment = "{direction.upper()} ETH")'
        assert question.count(pat) == answer.count(pat) == 2
        assert f'\n    strategy.close("{direction}")' in fmz
    assert "security(_symbol, _res, _src[1], lookahead = barmerge.lookahead_on)" in answer
    assert "f_secureSecurity(syminfo.tickerid, 'D', close[1])" in answer
    approach, count = re.subn(r"security\(tickerid, 'D', close(?:\[1\])?\)", shift_security, legacy)
    assert count == 3

    converted = fmz.replace("step=0.0001)\x60", "step=0.0001)")
    for pattern, replacement, count in (
        (r"//@version=2", "//@version=5", 1),
        (r"(?m)^((?:keh|conversionPeriods|basePeriods|laggingSpan2Periods|displacement)\s*=\s*)input\(", r"\1input.int(", 5),
        (r"(?m)^((?:dt|SL|TP)\s*=\s*)input\(", r"\1input.float(", 3),
        (r"\b(wma|cross|highest|lowest|ema)\(", r"ta.\1(", 13),
        (r"\b(round|sqrt|avg)\(", r"math.\1(", 8),
        (r"\b(lime|green|red)\b", r"color.\1", 10),
        (r"(style\s*=\s*)(circles|line)\b", r"\1plot.style_\2", 2),
        (r"\bsecurity\(", "request.security(", 3),
    ):
        converted, n = re.subn(pattern, replacement, converted)
        assert n == count, (pattern, n, count)
    explicit, n = re.subn(
        r"request.security\(syminfo.tickerid, 'D', close(?:\[1\])?\)",
        lambda m: shift_security(m)[:-1] + ", lookahead=barmerge.lookahead_on)", converted,
    )
    assert n == 3
    return {
        "fmz_raw": fmz, "fmz_legacy": legacy, "fmz_author_accepted_timing": approach,
        "upstream_accepted_reverse": answer, "fmz_closed_at_current_boundary": converted, "fmz_timing_v5_control": explicit,
    }, {
        "question_id": q["question_id"], "question_created_epoch": q["creation_date"],
        "question_author": q["owner"]["display_name"], "question_script_sha256": QUESTION_SHA,
        "accepted_answer_id": a["answer_id"], "answer_created_epoch": a["creation_date"],
        "answer_author": a["owner"]["display_name"], "accepted_script_sha256": ACCEPTED_SHA,
        "accepted": a["is_accepted"], "revisions": [qr["revision_number"], ar["revision_number"]],
        "common_gate_checks": list(gates),
    }


def archive_rows(market, timeframe):
    for month in ("2023-08", "2023-09"):
        path = PUBLIC / f"{market}-{timeframe}-{month}.zip"
        with ZipFile(path) as archive:
            for r in reader(archive.read(archive.namelist()[0]).decode().splitlines()):
                if r[0].isdigit():
                    yield [int(r[0]), *(float(x) for x in r[1:6])]


def aggregate(rows, width):
    parts = [rows[i:i + width] for i in range(0, len(rows), width)]
    assert all(len(p) == width for p in parts)
    return [[p[0][0], p[0][1], max(r[2] for r in p), min(r[3] for r in p), p[-1][4], sum(r[5] for r in p)] for p in parts]


def pine_rows(rows):
    return [dict(zip(("time", "open", "high", "low", "close", "volume"), r, strict=True)) for r in rows]


def make_input(market):
    hours = [r for r in archive_rows(market, "1h") if START <= r[0] < END]
    qh = [r for r in archive_rows(market, "15m") if START <= r[0] < END]
    assert [r[0] for r in hours] == list(range(START, END, HOUR))
    assert [r[0] for r in qh] == list(range(START, END, HOUR // 4))
    assert all(a[:5] == b[:5] for a, b in zip(hours, aggregate(qh, 4), strict=True))
    days0, chart = aggregate(hours, 24), aggregate(hours, 4)
    daily = [r for r in archive_rows(market, "1d") if START - 2 * DAY <= r[0] < END]
    assert all(a[:5] == b[:5] for a, b in zip(daily[2:], days0, strict=True))
    return chart, daily, days0


def run():
    sources, provenance = source_cases()
    results = {}
    for market in ("BTCUSDT", "ETHUSDT"):
        chart, daily, days0 = make_input(market)
        symbol = f"BINANCE:{market}"
        outputs = {}
        for mode, code in sources.items():
            feed = days0 if mode in ("fmz_raw", "fmz_legacy", "fmz_closed_at_current_boundary") else daily
            opts = {
                "chart_symbol": symbol, "chart_timeframe": "240",
                "request_bars": {
                    f"{symbol}:D": pine_rows(feed),
                    "$chart": {
                        "minMove": 1, "priceScale": 10 if market == "BTCUSDT" else 100,
                        "pointValue": 1, "quantityStep": "0.001", "minContract": "0.001", "currency": "USDT",
                    },
                },
            }
            try:
                outputs[mode] = pine_compat.run_script(code + OBSERVERS, pine_rows(chart), **opts)
            except ValueError as error:
                outputs[mode] = {"exceptions": str(error).splitlines()}
        receipts = {k: sha256(v.encode()).hexdigest() for k, v in sources.items()}
        results[market] = {"chart": chart, "daily": daily, "source_case_sha256": receipts, "outputs": outputs}
    binary, = (ROOT / "runtime" / "pine_compat").glob("*.pyd")
    payload = {
        "engine_sha256": sha256(binary.read_bytes()).hexdigest(), "source_provenance": provenance, "markets": results,
    }
    (ROOT / "native3952.json").write_bytes((json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8"))


if __name__ == "__main__":
    try:
        run()
    except Exception:
        import traceback
        (ROOT / "engine-error3952.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise
