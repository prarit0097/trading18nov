"""Price a predeclared four-asset short after confirmed WETH liquidations."""
from bisect import bisect_left
from hashlib import sha256
from pathlib import Path

from basket_replay import SYMBOLS
from r6_session_transport import model, pairing
from seasonal_room import decode, read, save
from seasonal_room_checks import grid
from shock_recovery import indexed
from vol_native_history import PERIODS

ROOT = Path(__file__).resolve().parent
THRESHOLD = 100_000 * 10**6


def enrollment(clocks, rows):
    ordered = sorted(rows, key=lambda x: (x["at"], x["block"], x["index"]))
    times = [r["at"] for r in ordered]
    assert len(ordered) == len({(r["block_hash"], r["index"]) for r in ordered})
    offers = []
    for t in clocks:
        start = bisect_left(times,t-1200)
        end = bisect_left(times,t-300)
        visible = [r for r in ordered[start:end] if r["confirmed"] <= t-60]
        debt = sum(r["debt"] for r in visible)
        offers.append(dict(t=t,debt=debt,events=[(r["block"], r["index"]) for r in visible],
                           selected=debt>=THRESHOLD))
    return offers


def run():
    archive = ROOT / "lending_liquidation_chain.json.gz"
    sources = read(archive)
    meta = ROOT / "shock_recovery_inputs.json.gz"
    metadata = read(meta)
    out = dict(protocol=sources["protocol"],archive_sha256=sha256(archive.read_bytes()).hexdigest(),
               products_sha256=sha256(meta.read_bytes()).hexdigest(),orders=0,blocks={})
    for name,(prefix,date) in PERIODS.items():
        record = sources["blocks"][name]
        ticks = grid(date)
        assert record["first"]["before"]["ts"] < ticks[0]-1200 <= record["first"]["at"]["ts"]
        assert record["last"]["before"]["ts"] < ticks[-1]-300 <= record["last"]["at"]["ts"]
        pages = record["ranges"]
        assert pages[0]["start"]==record["first"]["at"]["n"] and pages[-1]["end"]+1==record["last"]["at"]["n"]
        assert all(a["end"]+1==b["start"] for a,b in zip(pages,pages[1:]))
        assert not any("error" in page for page in pages)
        decisions = enrollment(ticks,record["events"])
        picked = [dict(t=r["t"],sides=dict.fromkeys(SYMBOLS,-1)) for r in decisions if r["selected"]]
        block = dict(decisions=decisions,venues={},sources={})
        out["blocks"][name]=block
        for venue in ("demo","production"):
            data = ROOT / f"seasonal_room_{prefix}{venue}.json.gz"
            block["sources"][venue] = sha256(data.read_bytes()).hexdigest()
            raw = read(data)
            tape = indexed(raw["series"]) if venue=="demo" else decode(raw)
            policies = {mode:model(picked,tape,metadata[venue+"_products"],mode) for mode in ("candidate","long")}
            matched = {kind:pairing(policies["candidate"][kind],policies["long"][kind])
                       for kind in ("standalone","chronological")}
            block["venues"][venue] = dict(policies=policies,matched=matched,reverse_equals="long")
        print(name,len(ticks),len(record["events"]),len(picked),flush=True)
    save(ROOT/"lending_liquidation_results.json.gz",out)


if __name__=="__main__":
    run()
