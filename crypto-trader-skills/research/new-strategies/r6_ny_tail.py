"""Observe only prospective clocks of the existing NY calendar after a user resume."""
import json
import time
from positioning_session_observer import sessions
from pilot_lifecycle import exclusive
from round6_enrollment import SCRATCH,registered_directory
import round6_live as live

FIRST=1796307900

def run():
    with exclusive(SCRATCH/"registered-positioning-session-observer"):
        directory=registered_directory(FIRST)
        assert any(first==FIRST and folder==directory for first,folder,_ in sessions())
        assert json.loads((live.ROOT/"round6_live-calibration.json").read_bytes())["alignment_verified"]
        prior={};reserved={};started=time.time()
        for t in range(FIRST,FIRST+5400,300):
            p=directory/f"{t}.json"
            if p.exists():row=json.loads(p.read_bytes())
            elif started>=t-25 or time.time()>=t-25:
                print(t,"missed original prefetch; no receipt written",flush=True)
                continue
            else:
                live.until(t-25);source=live.prefetch(t);live.until(t+2)
                row=live.capture(t,source,prior,reserved=reserved)
                assert not p.exists() and registered_directory(t)==directory
                live.save(p,row)
                print(t,row["findings"]["large_trader_divergence"],row["reasons"],flush=True)
            prior.update(row.get("external",{}).get("fingerprints",{}))
            for name,check in row.get("findings",{}).items():
                if check["status"]=="illustrative_budget_pass":reserved[name]=row["observed_at"]+600

if __name__=="__main__":run()
