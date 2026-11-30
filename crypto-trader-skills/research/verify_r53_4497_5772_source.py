"""Verify the immutable #4497 and #5772 source history and compiler failures."""

import json
import re
import sys
from decimal import Decimal
from hashlib import sha256
from importlib import import_module
from pathlib import Path
from urllib.parse import quote, unquote

BASELINE_SHA = "b543166d95c4efd6106b7e6974808111e6bc0ecbd57f3744f470bfa3c7184793"
DIAGNOSTICS_SHA = "2799349d663a00a47a09a20fbbba48c71f20ddff60647bcdb7c08ab60988d12e"
ENGINE_SHA = "6c4ad673c8a78e3d31d40ae66908d86423c209fc92d52930c0c6f55853fafcda"
PIN = "7853bb2bf262c4567ac238d3552d97f0e50cb801"
CHANGE = "87a415edf7b08065fbcbfbfefb7351cd929e4dbd"
INITIAL = "286d50b04c5b4ea7750270c2d5318a0201b304d0"
FENCE = chr(96) * 3
CASE = {
    4497: (
        "422794",
        "da53fd0a5bafb8b3d27102bfd75b1c69b3ff7b6d827ae151c94dc04b2e886a6a",
        "d6826bc2d3ca02f184d3e78bd668fa7e5473a5ee643fcbdde1972a2b196fe04c",
    ),
    5772: (
        "429401",
        "ac5060f105c81d9b346868293e7c7dc4d0ceeca09d450129c23c377a424ada38",
        "3e65c88ec1f1f5c32860cf83e96c9b45ff7ec357952e5b3dba9cd27178fce91e",
    ),
}


def checked(path, digest):
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == digest
    return raw


def compile_controls(compiler, raw):
    normalized = raw.replace("\u00a0", " ")
    moved, n = re.subn(
        r"(?m)^ +if useMartin\n((?://[^\n]*\n)?)^if ([^\n]+)$",
        r"\1if useMartin and \2",
        normalized,
    )
    assert n == 2
    out = {}
    for name, script in (
        ("archive bytes", raw),
        ("whitespace only", normalized),
        ("joined nested guard diagnostic", moved),
    ):
        try:
            compiler.compile_script(script)
        except ValueError as e:
            out[name] = str(e)
        else:
            raise AssertionError(f"Unexpected compilation of {name}")
    assert "expected indented block" in out["whitespace only"]
    assert (
        "direction` only supports strategy.long or strategy.short"
        in out["joined nested guard diagnostic"]
    )
    return out


def scope_fixture(ident):
    # Existing one-unit long. No new Bollinger crossover on this same bar.
    average, close, position = Decimal(100), Decimal(89), Decimal(1)
    cost = average * position
    drawdown_gate = (
        close < average * Decimal(".95")
        if ident == 4497
        else (close - cost) / cost * 100 <= -10
    )
    assert drawdown_gate and position > 0
    return {
        "open_long_units": 1,
        "average_entry_price": "100",
        "close": "89",
        "new_entry_crossover": False,
        "use_martin_default": True,
        "averaging_order_intents_if_guard_lifted_to_global": 1,
        "averaging_order_intents_if_guard_kept_under_entry": 0,
        "scope": "Illustrative source-gate discriminator after providing callable directional types. No orders are sent.",
    }


def main(baseline, archived, existing, out):
    sys.dont_write_bytecode = True
    runtime = existing / "priced-runtime"
    checked(runtime / "pine_compat" / "pine_compat.pyd", ENGINE_SHA)
    sys.path.insert(0, str(runtime))
    compiler = import_module("pine_compat")
    prior = {
        (row["id"], row["mode"]): row["error"]
        for row in json.loads(
            checked(
                existing / "r33-martingale-source-diagnostics.json", DIAGNOSTICS_SHA
            )
        )
    }
    rows = json.loads(checked(baseline, BASELINE_SHA))["disposition"]
    evidence = {}
    for row in rows:
        ident = row["id"]
        if ident not in CASE:
            continue
        number, digest, earliest_digest = CASE[ident]
        assert row["pinned_document_sha256"] == digest and row["status"].startswith(
            "Pending"
        )
        pinned = checked(archived / f"{ident}-pinned.md", digest).decode()
        latest = checked(archived / f"{ident}-latest.md", digest).decode()
        oldest = checked(archived / f"{ident}-initial.md", earliest_digest).decode()
        assert pinned == latest
        assert oldest.count(FENCE + " javascript") == 1
        assert oldest.replace(FENCE + " javascript", FENCE + " pinescript") == latest
        file = unquote(row["source"].split(f"/{PIN}/", 1)[1])
        hist_raw = (archived / f"{ident}-history.json").read_bytes()
        history = json.loads(hist_raw)
        assert [item["sha"] for item in history] == [CHANGE, INITIAL]
        assert len(history) == 2
        compiled_raw = pinned.split(FENCE + " pinescript\n", 1)[1].split(FENCE, 1)[0]
        prior_raw = (existing / f"r33-source-{ident}.pine").read_text(encoding="utf-8")
        assert compiled_raw.strip() == prior_raw.strip()
        checks = compile_controls(compiler, prior_raw)
        assert all(error == prior[ident, key] for key, error in checks.items())
        checks = {
            key: {
                "error_count": len(error.splitlines()),
                "first_error": error.splitlines()[0],
                "diagnostics_sha256": sha256(error.encode()).hexdigest(),
            }
            for key, error in checks.items()
        }
        reason = (
            "Pinned Pine and all public GitHub revisions preserve active malformed averaging blocks "
            "and wrong order-argument types. Compiler controls and the source-scope fixture establish "
            "that whitespace fixes cannot recover a unique executable original."
        )
        evidence[ident] = {
            "source": row["source"],
            "pinned_and_latest_sha256": digest,
            "oldest_sha256": earliest_digest,
            "published_executable_body_sha256": sha256(
                compiled_raw.encode()
            ).hexdigest(),
            "public_github_history_url": f"https://api.github.com/repos/fmzquant/strategies/commits?path={quote(file)}&per_page=100",
            "public_github_history_response_sha256": sha256(hist_raw).hexdigest(),
            "observed_revisions": [
                {
                    "commit": item["sha"],
                    "committer_date": item["commit"]["committer"]["date"],
                }
                for item in history
            ],
            "sole_document_diff": "Code fence language changed from javascript to pinescript; Pine body identical.",
            "publisher_page_probes": {
                f"https://{host}/strategy/{number}": "HTTP 404"
                for host in ("www.fmz.com", "www.fmz.cn")
            },
            "author_forum": {
                "url": "https://www.fmz.com/bbs-topic/10237",
                "author": "Zer3192",
                "updated_as_displayed": "2023-10-19 15:10:47",
                "finding": "Related author example preserves both unpopulated Martin blocks and quoted order directions. The page displayed zero comments.",
            },
            "compiler_controls": checks,
            "scope_fixture": scope_fixture(ident),
            "disposition_reason": reason,
        }
    report = {
        "baseline_sha256": BASELINE_SHA,
        "pinned_pine_compat_binary_sha256": ENGINE_SHA,
        "prior_round33_diagnostic_sha256": DIAGNOSTICS_SHA,
        "cases": evidence,
        "references": [
            "https://www.fmz.com/bbs-topic/10237",
            "https://www.fmz.com/doc/9293",
            "https://www.tradingview.com/pine-script-docs/language/conditional-structures/",
        ],
        "coverage": [
            [
                ident,
                "Excluded · pinned Pine has missing active order logic",
                e["disposition_reason"],
            ]
            for ident, e in evidence.items()
        ],
        "results": [],
        "reentry": "Reconsider a separate author-authorized executable source revision if one becomes accessible.",
    }
    out.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
