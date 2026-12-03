"""Export verified per-policy results to CSV for the project workbook."""
import csv
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def write():
    with gzip.open(ROOT/"vol_native_history_results.json.gz", "rt") as file:
        source = json.load(file)
    fields = ["period","execution_venue","policy","portfolio","scheduled","feature_unknown","feature_declined","feature_selected",
              "selected_flat","directional_offers","policy_offers","settled","net_wins","win_rate_known_percent",
              "gross_usd","commission_usd","gross_minus_commission_usd","execution_allowance_usd","net_usd","net_1_5x_costs_usd",
              "terminal_net_usd","terminal_drawdown_usd","unknown_exit","suspended","planning_veto","inactive_prior","entry_insufficient"]
    with (ROOT/"vol_native_history_summary.csv").open("w", newline="", encoding="utf8") as file:
        writer = csv.writer(file,lineterminator="\n")
        writer.writerow(fields)
        for period in ("july","august","november"):
            block = source["blocks"][period]
            c = block["counts"]
            for venue, report in block["venues"].items():
                for policy, evidence in report["policies"].items():
                    for run in ("standalone","chronological"):
                        s = evidence["summary"][run]
                        gross, fee = s["gross"], s["fee"]
                        percent = 100*s["wins"]/s["settled"] if s["settled"] else None
                        record = [period,venue,policy,run,len(block["decisions"]),c["unknown"],c["declined"],c["selected"],
                                  c["selected_flat"],c["directional"],s["offers"],s["settled"],s["wins"],percent,gross,fee,
                                  None if fee is None else gross-fee,s["drag"],s["net"],s["stress"],s.get("terminal_net"),s.get("terminal_dd")]
                        record.extend(s["statuses"].get(key,0) for key in fields[-5:])
                        writer.writerow([round(x,9) if isinstance(x,float) else x for x in record])


if __name__ == "__main__":
    write()
