# How sensitive was rule 5710's single winning demo basket to entry timing?

On November 27, 2026 at 15:05 UTC, the original model bought three contracts each of BTC, ETH, SOL and XRP. All four opening prints were within their planned buy limits on the demo venue. The candle model earned **$4.88610 at stressed costs**. Moving entry to the next minute while keeping the same 15:15 deadline made this four-leg demo observation unpriceable. XRP recorded zero volume in the 15:06 minute. The other three candidates had measurable prices. This clock was the only qualified demo basket with a completed return among the five November offers in the original study.

| Venue and modeled opening | Base net USD | Stressed net USD | Compatibility with the original four buy limits |
|---|---:|---:|---|
| Demo 15:05 | +5.28240 | +4.88610 | All four opening prices within limits |
| Demo 15:06 | Unknown | Unknown | XRP minute had zero contracts |
| Production 15:05 | +3.82008 | +3.42552 | SOL open exceeded the original limit |
| Production 15:06 | +5.54241 | +5.14861 | All four opening prices within limits |

Production's modeled 15:05 SOL entry was $70.586, above its $70.5782 buy limit. Its low during the rest of the minute reached a compatible price. The candle supplies neither a contemporaneous quote at that price nor the quantity offered to the original immediate-or-cancel order. The planner uses a buy limit when calculating capital reserves, even when a research arm models selling. It supplies no original sell floor. Short-control P&L is a theoretical candle comparison. All short limit fields have therefore been omitted from the result. The four-coin long control gave exactly the candidate results at both clocks because the candidate selected all buys.

On demo at 15:05, SOL supplied $3.08038 of the $4.88610 stressed total. BTC contributed $1.24365, ETH $0.52910 and XRP $0.03297. The little P&L attributable to XRP still depended on its presence because the instruction required four simultaneous legs. Moving one minute changes both exposure and available prices. The 15:06 production sensitivity retains the original USD limit prices only as a comparator. An immediate-or-cancel order would already have expired. No dispatch latency, confirmation times or fills were measured.

## Reproduction

Run `python -B band_execution_check.py` from this folder. It re-identifies the original eligible observation, recomputes the original buy limits and opening reserves, checks entry volumes and rebuilds the three original side assignments. The comparison holds the original deadline, per-coin protection, funding clock, portfolio limits, three contracts and 1.5x fee/drag stress fixed. The delayed opening has nine minutes left. Plans use the original previous-minute close and modeled spread. All archives are repository-local and their SHA-256 fingerprints are recorded in the [result file](band_execution_results.json.gz).

The [registered sensitivity](band_execution_protocol.md) was written before examining the individual clock's price and cap evidence. The previously published aggregate win was already known and motivated this diagnostic. This one reused winner cannot establish a population win rate. [Original study](band_excess_readout.md)
