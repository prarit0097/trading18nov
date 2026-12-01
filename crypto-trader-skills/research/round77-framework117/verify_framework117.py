"""Verify the original BTCUSDT executor, archived notices and offline order gates."""

import argparse
import ast
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import re
import time
from types import SimpleNamespace as NS

from bs4 import BeautifulSoup

from collect_framework117 import API_BLOB, FILES, FMZ, FMZ_PIN, FMZ_RAW, FORUM, GUIDE, ORIGIN, RAW, REVISION, SITE, SNAPSHOT, THREADS, git_blob, sha


REPORT = "fmz-native-round77-117-btcusdt-executor.json"
FMZ_DOC = "1cb7508860ffc945ebd2c074de33a7b5772bded66bc89f10bfac553110616eba"
FMZ_EXECUTABLE = "1b776a513e368bd9f8ab6f746aeb2fa36b7854ecb8484e1624c07d335a3b1818"
SITE_SHA = "ac50ffb6cf056f650167d648359e28c422382808953394438579953f384e6365"
GUIDE_SHA = "df71fc4c38e5993e732b5efa25ef6e6b329e0a7bd5cf9a7e618a4eb09414c4bd"
TITLE = re.compile(r"量化交易云--(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})--([0-9.]+)--(买入开多|卖出平多|卖出开空|买入平空)--数量：(\d+)")
ACTIONS = {"买入开多": ("long", "open"), "卖出平多": ("long", "close"),
           "卖出开空": ("short", "open"), "买入平空": ("short", "close")}


def read(folder, name):
    return json.loads((folder / name).read_bytes())


def soup(blob):
    return BeautifulSoup(blob, "html.parser")


def sources(folder):
    doc = (folder / "117.md").read_bytes()
    assert sha(doc) == FMZ_DOC and git_blob(doc) == "241bf2dbbeb045fbe58b13cd8ddd96db4f02e99b"
    code = re.search(r"``` python\s+([\s\S]+?)\n```", doc.decode()).group(1).strip()
    assert sha(code.encode()) == FMZ_EXECUTABLE
    fmz = soup((folder / "fmz-321120.html").read_bytes())
    rendered = next(x.get_text().strip() for x in fmz.select("pre") if "from okex.trade import" in x.get_text())
    forum = soup((folder / "fmz-8089.html").read_bytes())
    assert ORIGIN in forum.get_text() and "www.btcusdt.org" in forum.get_text()
    origin, fork = read(folder, "origin.json"), read(folder, "latltt-repo.json")
    assert origin["id"] == fork["parent"]["id"] == fork["source"]["id"] == 408430385
    assert read(folder, "swh-snapshot.json")["branches"]["refs/heads/main"]["target"] == REVISION
    assert any(v["snapshot"] == SNAPSHOT for v in read(folder, "swh-visits.json"))
    for name in ("latltt-commit.json", "juvu-commit.json"):
        commit = read(folder, name)
        assert commit["sha"] == REVISION and commit["commit"]["author"]["date"] == "2021-09-21T06:59:26Z"
    tree = read(folder, "latltt-tree.json")
    assert not tree["truncated"]
    blobs = {row["path"]: row["sha"] for row in tree["tree"] if row["type"] == "blob"}
    raw, marks = {}, {}
    for name in FILES:
        raw[name] = (folder / "legacy" / name).read_bytes()
        assert git_blob(raw[name]) == blobs[name], name
        marks[name] = {"sha256": sha(raw[name]), "git_blob": blobs[name], "url": RAW + name}
    assert raw["okex/api.py"] == (folder / "swh-legacy-api.bin").read_bytes() and git_blob(raw["okex/api.py"]) == API_BLOB
    assert ast.dump(ast.parse(raw["mark.py"])) == ast.dump(ast.parse(code)) == ast.dump(ast.parse(rendered))
    readme = raw["README.md"].decode()
    assert "执行体自身不具备任何交易策略" in readme and "完全依托于云端的运算结果" in readme
    module = ast.parse(raw["okex/api.py"])
    upstream = next(n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == "btcusdt_api")
    assert len(upstream.body) == 2 and ast.unparse(upstream.body[1]) == "return requests.get(btcusdt_api_url).json()"
    assert upstream.body[0].value.value == "http://api.btcusdt.org"
    gui = ast.parse(raw["btcusdt.py"])
    assert any(isinstance(n, ast.Attribute) and n.attr == "btcusdt_api" for n in ast.walk(gui))
    decision = ast.parse(raw["mark.py"])
    assert sum(isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id == "last" for n in ast.walk(decision)) == 2
    assert sum(isinstance(n, ast.Call) and ast.unparse(n.func) == "trade" for n in ast.walk(decision)) == 6
    assert all(name in blobs for name in ("btcusdt.exe", "set_api.exe"))
    return raw, {
        "repository_id": origin["id"], "historical_revision": REVISION, "software_heritage_snapshot": SNAPSHOT,
        "original_origin": ORIGIN, "retained_forks": ["latltt/BTCUSDT", "juvu/BTCUSDT"],
        "creation_and_fork_source_identity_verified": True, "same_executable_as_fmz_and_github_export": True,
        "frozen_path_receipts": marks, "expanded_markdown_sha256": FMZ_DOC, "arbitrary_new_successor_code_used": False,
        "execution_module_role": "Publisher's 2021 README explicitly assigns market decisions to cloud servers. Both GUI and command-line source fetch external direction, size and target positions. The public ticker changes local sizing. Exact recovered trade wrapper places market orders only after the command gate.",
    }


def archive(folder):
    origin = (folder / "wayback-20211127-site.html").read_bytes()
    guide = (folder / "wayback-20211128-guide.html").read_bytes()
    assert sha(origin) == SITE_SHA and sha(guide) == GUIDE_SHA
    home = soup(origin)
    js = next(x.string for x in home.select("script") if "flarum.core.app.load({" in (x.string or ""))
    dat = json.JSONDecoder().raw_decode(js.split("flarum.core.app.load(", 1)[1])[0]["apiDocument"]
    captured = read(folder, "thread-availability.json")
    assert len(captured) == len(THREADS)
    notices, refs = [], set()
    for row in dat["data"]:
        attr = row["attributes"]
        found = TITLE.fullmatch(attr["title"])
        if not found:
            continue
        local, price, side, quantity = found.groups()
        observed = datetime.fromisoformat(attr["createdAt"])
        assert int((datetime.fromisoformat(local) - observed.replace(tzinfo=None)).total_seconds()) == 8 * 3600
        post_id = row["id"]
        assert int(post_id) in THREADS and quantity == "3"
        refs.add(row["relationships"]["firstPost"]["data"]["id"])
        page = captured[post_id]
        if page:
            blob = (folder / f"wayback-thread-{post_id}.html").read_bytes()
            assert sha(blob) == page["sha256"]
            body = soup(blob).select_one("#flarum-content").get_text(" ", strip=True)
            assert body.startswith(attr["title"])
            assert f"交易时间：{local}" in body and f"当前价格：{price}" in body and f"交易数量：{quantity}" in body
        notices.append({"topic_id": int(post_id), "published_utc": observed.isoformat(), "quoted_price": price,
                        "reported_contracts": int(quantity), "position_side": ACTIONS[side][0],
                        "action": ACTIONS[side][1], "direct_topic": page})
    notices.sort(key=lambda row: row["published_utc"])
    assert len(notices) == 16
    assert refs == {"94"}
    referenced = next(r for r in dat["included"] if r["type"] == "posts" and r["id"] == "94")
    assert referenced["attributes"]["createdAt"] == "2021-08-21T23:59:34+00:00"
    pairs = Counter()
    for opened, closed in zip(notices[::2], notices[1::2]):
        assert opened["position_side"] == closed["position_side"] and (opened["action"], closed["action"]) == ("open", "close")
        pairs[opened["position_side"]] += 1
    assert dict(pairs) == {"long": 1, "short": 7}
    missing = [r["topic_id"] for r in notices if r["direct_topic"] is None]
    assert missing == [780, 782], missing
    api_lookup = [read(folder, name) for name in ("archive-api-20211003.json", "archive-http-api-20211128.json")]
    assert all(not result["archived_snapshots"] for result in api_lookup)
    return {"forum_home_sha256": SITE_SHA, "operator_guide_sha256": GUIDE_SHA, "decision_api_archive_lookups": api_lookup,
            "dated_public_announcements": notices, "chronological_open_close_pairs_by_side": dict(pairs),
            "matching_independent_topic_bodies": len(notices) - len(missing), "title_only_ids": missing,
            "scope": "Forum titles align to UTC+8 against creation metadata. The home archive reuses one August first-post record for all notices. Direct topic archive pages restore 14 distinct action descriptions. These are issuer publications, without the original command API rule/position payloads, independently attributable OKX order/fill IDs or account fees."}


def bind(raw, env, name):
    original = ast.parse(raw)
    nodes = [node for node in original.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), name, "exec"), env)
    return env


def exercise(raw, trade_row):
    last = Decimal(trade_row["price"])
    assert trade_row["id"] == "128481380" and last == Decimal("61308.1")
    now = int(trade_row["local_timestamp"]) // 1_000_000 + 1

    def fixture(*, pos_name="long", side="buy", position=0, size=4, limit=4, age=12, done="10", price=last, reject=False):
        journal, requests = [], []
        state = {"done": done, "price": price, "reply_code": "1" if reject else "0", "reject_local_account": False}
        signal = {"rule": {"id": 11, "posside": pos_name, "side": side, "sz": size, "uptime": now - age},
                  "pos": {"long": limit, "short": limit}}

        def cloud_get(url):
            requests.append(url)
            assert url == "http://api.btcusdt.org"
            return NS(json=lambda: signal)

        cloud = bind(raw["okex/api.py"], {"requests": NS(get=cloud_get)}, "archived-api.py")["btcusdt_api"]

        def done_write(order_id):
            journal.append(("ack_id", order_id))
            state["done"] = str(order_id)

        def local_account():
            if state["reject_local_account"]:
                raise OSError("synthetic local record missing")
            return {"lever": "3"}

        api = NS(btcusdt_api=cloud, select_acc=local_account, set_acc=lambda value: journal.append(("account_write", json.loads(value))),
                 pos_log_done=lambda: state["done"], set_pos_log_done=done_write,
                 okex_api=lambda: dict(api_key="fixture", secret_key="fixture", passphrase="fixture", flag="1"))

        class CapturedClient:
            def __init__(self, *_ignored):
                pass

            def _request_with_params(self, method, route, params):
                assert method == "POST" and route == "/api/v5/trade/order"
                exposed = {k: v for k, v in params.items() if v is not None}
                journal.append(("order_intent", exposed, state["reply_code"]))
                return {"code": state["reply_code"], "data": []}

        const_ast = ast.parse(raw["okex/consts.py"])
        const = {node.targets[0].id: ast.literal_eval(node.value) for node in const_ast.body
                 if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.targets[0].id in ("POST", "PLACR_ORDER")}
        trade_client = bind(raw["okex/Trade_api.py"], {"Client": CapturedClient, **const}, "archived-Trade_api.py")["TradeAPI"]
        nested = [{"mgnMode": "cross", "posSide": name, "pos": str(position if name == pos_name else 0), "lever": "3"}
                  for name in ("long", "short")]
        account = NS(get_account=lambda: {"code": "0", "data": [{"details": [{"ccy": "USDT", "cashBal": "2000"}]}]},
                     get_positions=lambda *args: {"code": "0", "data": nested})
        def ticker(symbol):
            assert symbol == "BTC-USDT-SWAP"
            return {"data": [{"last": str(state["price"])}]}

        local = NS(time=lambda: now, localtime=time.gmtime, strftime=time.strftime)
        trade = bind(raw["okex/trade.py"],
                     {"api": api, "Trade": NS(TradeAPI=trade_client), "Account": NS(AccountAPI=lambda *_: account),
                      "Market": NS(MarketAPI=lambda *_: NS(get_ticker=ticker)), "time": local,
                      "log": lambda *_: None, "json": json}, "archived-trade.py")
        mark = bind(raw["mark.py"],
                    {"time": local, "log": lambda *_: None, "api": api, "json": json,
                     **{name: trade[name] for name in ("trade", "pos_info", "acc_info", "select_last")}}, "archived-mark.py")
        return mark["main"], journal, requests, state

    def evidence(**kw):
        core, trace, calls, state = fixture(**kw)
        core()
        assert calls == ["http://api.btcusdt.org"]
        return [row for row in trace if row[0] in ("order_intent", "ack_id")], state

    active, _ = evidence()
    assert active[0][1] == {"instId": "BTC-USDT-SWAP", "tdMode": "cross", "side": "buy", "ordType": "market", "sz": 1, "posSide": "long"}
    half, _ = evidence(price=last / 2)
    assert half[0][1]["sz"] == 3 and half[0][1]["side"] == "buy"
    rejected_age, _ = evidence(age=13)
    assert not rejected_age
    future, _ = evidence(age=-60)
    assert future == active
    first_boot, _ = evidence(done="none")
    assert first_boot == [("ack_id", 11)]
    long_flat, _ = evidence(side="sell", position=2)
    assert long_flat[0][1]["sz"] == 2 and long_flat[0][1]["posSide"] == "long"
    short_flat, _ = evidence(pos_name="short", side="buy", position=3)
    assert short_flat[0][1]["sz"] == "3" and short_flat[0][1]["posSide"] == "short"
    core, trace, _, sent = fixture(reject=True)
    core()
    assert [row[0] for row in trace] == ["account_write", "order_intent", "ack_id"] and sent["done"] == "11"
    sent["reply_code"] = "0"
    core()
    assert sum(row[0] == "order_intent" for row in trace) == 1
    return {"origin_network_calls": 0, "archived_real_price_used_for_sizing": str(last), "strategy_inputs_synthetic": True,
            "fresh_12_second_command_intents": active, "synthetic_half_price_command_intents": half,
            "exact_13_second_command_intents": rejected_age, "synthetic_future_command_past_lower_gate": True,
            "first_boot_sets_seen_only": first_boot, "long_close_full_size_2": long_flat,
            "short_close_full_size_3": short_flat, "failure_reply_marked_seen_and_did_not_repeat": True}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, required=True)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    raw, origin = sources(args.folder)
    listed = archive(args.folder)
    market = read(args.folder, "market-first-trade.json")
    result = {
        "coverage": [[117, "Excluded · Published BTCUSDT cloud-command executor",
                       "Original 2021 repository and equivalent FMZ code recovered. The publisher and exact client confirm no local direction/exit decision policy: an OKX executor consumes external rule/position snapshots. 16 archived author notices form 8 announced pairs, with 14 direct pages. They do not establish a standalone historical strategy or authenticated fills and costs."]],
        "results": [], "strategy_id": 117, "catalogue_source_revision": FMZ_PIN,
        "historical_source_provenance": origin, "public_trade_notice_evidence": listed,
        "mechanics_fixture": exercise(raw, market["row"]), "market_sizing_witness": market,
        "sources": {"fmz_listing": FMZ, "publisher_forum": FORUM, "github_archive": FMZ_RAW,
                    "fork": f"https://github.com/latltt/BTCUSDT/tree/{REVISION}",
                    "software_heritage": f"https://archive.softwareheritage.org/api/1/snapshot/{SNAPSHOT}/",
                    "earlier_home_archive": SITE, "earlier_guide_archive": GUIDE},
    }
    blob = (json.dumps(result, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()
    target = args.folder / REPORT
    if args.write:
        target.write_bytes(blob)
    else:
        assert target.read_bytes() == blob
    print("Verified #117 authentic source chain, archived topic notices and exact command gates. SHA", sha(blob))


if __name__ == "__main__":
    main()
