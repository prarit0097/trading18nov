"""Compare the archived FMZ publication with the pinned #4629 executable."""

import argparse
import ast
from hashlib import sha256
import json
from pathlib import Path
import re

from bs4 import BeautifulSoup

EXPECTED_SCRIPT = "a9dec930fa8c870d83c910634c0114186268f304cea063b4d7ce633cc2d6c87f"
SOURCES = ("fmz-20211016.html", "fmz-current.html", "github-2023-04.md", "github-2023-07.md")


def verified(root, meta):
    payload = (root / meta["name"]).read_bytes()
    assert len(payload) == meta["bytes"] and sha256(payload).hexdigest() == meta["sha256"]
    return payload.decode("utf-8")


def source(raw, html):
    if html:
        extract = BeautifulSoup(raw, "html.parser").find("pre").get_text()
    else:
        extract = re.search(r"(?ms)^\x60\x60\x60 python\s*\n(.*?)^\x60\x60\x60", raw)[1]
    return "\n".join(line.rstrip() for line in extract.splitlines()).strip() + "\n"


def calls(node):
    return [item.func.id if isinstance(item.func, ast.Name) else item.func.attr
            for item in ast.walk(node) if isinstance(item, ast.Call) and isinstance(item.func, (ast.Name, ast.Attribute))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scratch", type=Path)
    args = parser.parse_args()
    folder = args.scratch
    manifest = json.loads((folder / "public-input-manifest.json").read_bytes())
    raw = {row["name"]: verified(folder, row) for row in manifest}
    witness = {}
    for name in SOURCES:
        text = source(raw[name], name.endswith(".html"))
        witness[name] = {"normalized_executable_sha256":sha256(text.encode()).hexdigest(),
                         "source_lines":len(text.splitlines())}
    assert set(rec["normalized_executable_sha256"] for rec in witness.values()) == {EXPECTED_SCRIPT}
    assert set(rec["source_lines"] for rec in witness.values()) == {584}
    assert sha256(raw["github-2023-07.md"].encode()).hexdigest() == "68054f6cd423202ba1912c49a4c5626c734f2d9327eaab8e6841e66244e62bd6"
    approved_text = source(raw[SOURCES[0]], True)
    tree = ast.parse(approved_text)
    compiled = {node.name:node for node in tree.body if isinstance(node, ast.FunctionDef)}
    referenced_identifiers = {item.id for item in ast.walk(tree) if isinstance(item, ast.Name)}
    for name in ("GetCommand","onexit","oncommand","OnCommand","__import__","eval","exec"):
        assert name not in referenced_identifiers and name not in compiled
    status = compiled["UpdateStatus"]
    prompts = [n.value for n in ast.walk(status) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    assert "button" in prompts and "cmd" in prompts and any("投降" in label for label in prompts)
    stop_calls = calls(compiled["StopLoss"])
    assert set(stop_calls) == {"Log","UpdateAccount","UpdateTick","Sleep","exit"}
    order_source = ast.get_source_segment(approved_text, compiled["Trade"])
    assert "type=LIMIT&timeInForce=IOC" in order_source
    assert "positionSide=" not in order_source and "reduceOnly=" not in order_source
    assert "SetPositionMode" not in calls(tree)
    account_source = ast.get_source_segment(approved_text, compiled["UpdateAccount"])
    assert "positionSide" in account_source and "BOTH" in account_source
    assert "GetAccount()" in account_source and "GetRawJSON()" in account_source
    assert "_G('init_balance')" in account_source
    author = BeautifulSoup(raw["author-profile.html"], "html.parser").get_text(" ",strip=True)
    assert re.search(r"Strategies\s+4\s+Lives\s+0\b", author)
    current = BeautifulSoup(raw["fmz-current.html"], "html.parser").get_text(" ",strip=True)
    assert re.search(r"All comments\s+\(\s*0\s*\)",current)
    assert "GetCommand" in raw["button-contract.html"] and "coverAll" in raw["button-contract.html"]
    archived = BeautifulSoup(raw[SOURCES[0]], "html.parser")
    assert archived.find("a",href="/strategy/322449") and "322449" not in approved_text
    report={
       "coverage":[[4629,
          "Pending · 2021 publisher source and inert manual exit handoff verified",
          "The October 16, 2021 FMZ archive matches the current publication and both 2023 repository revisions over all 584 executable lines. It renders a surrender button but supplies no command receiver under FMZ's published interaction model. The related market-close plug-in is separate. The source relies on persistent startup balance and one-way account state. The public author profile lists zero public lives and no original seed or admitted fills were recovered."]],
       "results":[],
       "public_input_witnesses":manifest,
       "executable_revision_match":witness,
       "author_profile":{"listed_strategies":4,"public_lives":0,"publisher_comments":0},
       "source_reachability":{"stop_calls":sorted(set(stop_calls)),"button_rendered":True,"command_receiver":False,
          "exit_callback":False,"separate_plugin_referenced_by_executable":False,
          "requires_one_way_position_rows":True,"declares_position_mode_change":False,
          "uses_strategy_persistent_init_balance":True,"bootstrap_if_unset":"Current venue wallet balance",
          "order_fields_seen":["symbol","side","type","timeInForce","quantity","price","timestamp"]},
       "references":{
          "fmz_interactive_commands":"https://www.fmz.com/user-guide/writing-strategies/interactive-controls",
          "fmz_2020_button_api":"https://www.fmz.com/bbs-topic/5447",
          "offered_related_gcc_plugin":"https://www.fmz.com/strategy/322449",
          "github_file_history":"https://github.com/fmzquant/strategies/commits/master/%E6%8C%87%E6%95%B0%E5%AF%B9%E5%86%B2%E4%BF%AE%E7%BD%97%E5%9C%BA-001.md"
       },
       "qualification_boundary":"Original dated position rows and persisted init_balance/InitPrice, account and symbol rules, admitted and settled order receipts, and realized wallet effects are still needed. Public quotes and asserted counters cannot substitute for them. No prior intent or equity-stop case was replayed."
    }
    out = folder / "fmz-native-round102-4629-archived-button-handoff.json"
    out.write_text(json.dumps(report,indent=2,ensure_ascii=False,sort_keys=True)+"\n",encoding="utf-8",newline="\n")
    print(sha256(out.read_bytes()).hexdigest(),out.name)


if __name__=="__main__":
    main()

