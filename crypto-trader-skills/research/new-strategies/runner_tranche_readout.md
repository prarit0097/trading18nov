# Which workbook winners could afford a short-horizon test?

The fixed score required 30 closed lots and positive P&L after 1.5× fees and execution allowance. Of 16,002 configurations with both original windows, **617 passed when selected using the reference window alone; 27 of those 617 also passed the later window (4.4%)**. Looking in the opposite order, 143 passed the later window alone and 27 of those 143 passed the reference window (18.9%). Only the reference-to-later ordering follows historical time. These counts include related markets and rules; they measure repeatability of the original screen, not future trading odds. Adverse terminal marks reduced the 27 originals to 19 configurations across 17 distinct IDs. [Terminal mark reconstruction](openlot_readout.md)

Three original mechanisms had directly observable order IDs, a stated timing rule, and an unambiguous earlier test of ten-minute entries. For the affordability comparison we used the original family entry times during November 28–December 1, 2026, with one fresh $136.80 model balance per clock. We required four eligible core coin plans, positive prior activity, three contracts in each entry minute and the opening risk reserve. The counts establish historical model capacity at those clocks. They do not establish fills or positive expected returns.

| Original family and event | Original stressed P&L with adverse terminal marks, reference / later¹ | Native demo ten-minute entry stress net, November 12–18 / November 28–December 2 | Distinct clocks passing four-coin opening checks in four common days |
|---|---:|---:|---:|
| 1961, dual-RSI with a 1.5% averaging order | +20,721 / +11,761 | −$8.41 / −$1.32 | 3 / 14 |
| 5364, Supertrend with a 2% partial profit and remaining lots | +204 / +31 | −$7.90 / −$5.44 | 4 / 17 |
| 4122, Bollinger re-entry with cancellable stop orders | +176 / +79 | −$5.49 / −$4.64 | 0 / 8 |

¹ These are pooled BTC/ETH results in the original strategy's own size after charging stressed costs and marking outstanding lots at the adverse end-of-segment extreme. Raw dollars are not comparable at a fixed risk. Sources 1961 and 5364 supplied historical affordable entry clocks under the four-coin model. The audit only tested a new event for 5364. [Original native transfer results](openlot_census_results.json.gz) · [Screen and historical capacity calculation](runner_tranche_checks.py)

## Does the remaining position continue after the first take-profit?

For family 5364, a source signal required a genuine **modeled TP1 exit and an open remainder with the same original entry**. We reconstructed the original strategy on native 15-minute BTC and ETH bars. At each offered clock we reran the broker on a prefix ending five minutes before the planned entry. The separate price test applied three contracts each to BTC, ETH, SOL and XRP. The money below comes from public candle models.

| Fixed transfer dates (UTC) | Signals / scheduled | Venue | Priced baskets / wins | Gross | Fees | Allowance | Net | 1.5× cost net | Reversed net | All-long net |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| July 14–20, 2026 | 3 / 504 | Demo | 0 / 0 | — | — | — | — | — | — | — |
| July 14–20, 2026 | 3 / 504 | Production | 3 / 0 | −$2.66 | $1.70 | $0.87 | −$5.24 | −$6.52 | +$0.09 | −$3.32 |
| August 14–20, 2026 | 1 / 504 | Demo | 1 / 1 | +$3.18 | $0.61 | $0.31 | +$2.25 | +$1.79 | −$4.05 | +$2.25 |
| August 14–20, 2026 | 1 / 504 | Production | 1 / 1 | +$3.46 | $0.60 | $0.30 | +$2.56 | +$2.11 | −$5.90 | +$2.56 |

In July, two native baskets lacked positive prior activity and one lacked sufficient entry-minute size. One August clock lacked a complete source bar; the other 502 unused August clocks had no first partial release. All reported standalone and running-account totals agree in these short blocks. The single August result was a long call confirmed by both native anchors at 15:05 UTC on August 19. It exactly matched staying long on that clock. The production model lost on all three earlier July opportunities. These samples provide no basis to advance this rule to demo execution.

The August native model had all 11 mark observations per coin and sufficient reported trade size at the required entry and modeled exits. SOL reported fewer than three contracts in minutes +3 and +6. A stricter requirement for full trade size throughout would classify the native basket as unobservable. The independent calculation rebuilt source releases from the full lot ledger, reproduced all settled signed bracket prices and cash amounts, and checked each diagnostic endpoint using the original archived minute packs. This is a source-specific historical comparison. Other studies had already used the market dates. No untouched four-coin calendar block was confirmed in the local archive. No orders were submitted. [Frozen protocol](runner_tranche_protocol.md) · [Original event ledgers and results](runner_tranche_results.json.gz) · [Replay](runner_tranche.py) · [Independent verification](runner_tranche_checks.py)
