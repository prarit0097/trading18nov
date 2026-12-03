# Did a coin's divergence from its peers revert after costs?

One basket passed the projection gate across 1,008 scheduled decisions. It lost **$1.36 after modeled costs** on Delta production prices, or **$1.75 at stressed costs**. The corresponding demo planning minute lacked trading activity. No account order was placed.

The rule fits each coin to the other three over 12 earlier five-minute blocks. It uses the next closed block to measure deviations from those relationships and requires a Bitcoin shock plus two positive and two negative deviations. The only cost-qualified clock, November 25 at 08:35 UTC, forecast short BTC and XRP and long ETH and SOL. A full unwind of those deviations projected $1.51407 gross against $1.16292 in stressed costs. Actual modeled gross was −$0.58950. At the same production clock the reverse lost $0.18418 and always-long lost $1.72018 after ordinary costs. These are one-minute public-price estimates with original fixed quantities and protection.

| UTC window | Scheduled decisions | Missing or invalid feature path | BTC move below hurdle | Fit or direction gate failed | Cost gate failed | Cost gate passed |
|---|---:|---:|---:|---:|---:|---:|
| July 14–20 | 504 | 334 | 150 | 8 | 12 | 0 |
| Nov 25–Dec 1 | 504 | 219 | 216 | 34 | 34 | 1 |

Ignoring the projection gate left 12 independent priced production outcomes in July and 35 in November. They netted **−$9.05** and **−$28.45**, or **−$14.23** and **−$42.24 stressed**. In July the candidate outperformed both controls on the same clocks while still losing. In November it lost more than both controls. The corresponding demo diagnostic priced two July and six November baskets. Both lost in aggregate, and both chronological demo outcomes were unknown after entered exits with missing prices.

The dates are reused development data. The 65-minute feature requires consecutive positive-volume bars. Missing paths remain separate from failed signals. The projected full reversion is an assumed price scenario, and the two-long/two-short allocation does not imply dollar or beta neutrality. Three contracts per side and original fees, planning rules, bracket timing and funding exclusions were retained. The market archives do not show an executable bid/ask or a verified fill. This test leaves the rule unqualified. Reproducing the source features needs the original public response cache that supplied the previously archived candles.

An independent decimal-log replay verified all 1,008 classifications and 1,268 priced leg occurrences across the protected candidate and controls. The first missing-feature cause was a zero-volume traded minute at 327 July and 209 November clocks. Seven July and ten November clocks first encountered an absent minute. No clock first failed on invalid prices. A clock can contain more than one cause. These counts use oldest block first, then symbol and minute order.

[Frozen test](peer_beta_protocol.md) · [Replay](peer_beta.py) · [Independent checker](peer_beta_checks.py) · [Results](peer_beta_results.json.gz)
