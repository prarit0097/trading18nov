# Round 79 Deribit dynamic hedge replay

The original FMZ JavaScript runs unchanged. The offline host reads Deribit quotes, depth, option Greeks, marks and funding from public Tardis first-of-month downloads. All order and account methods resolve against in-memory market and account state. There is no connection to a trading account.

## Inputs

The evidence JSON lists precise data URLs and capture hashes for three April, May and June 2021 dates. The archived FMZ source `245.md` and its earlier file-hash witness `fmz-round57-245-deribit-hedge.json` are read from `../../round68/delta245`. The funded account in each counterfactual starts with 0.1 BTC. Native options order commands and normal hedge logic use the archive's original BTC option name and perpetual hedge. The Tardis normalizer source is downloaded as `normalizer.ts` to witness that `funding_rate` comes from `current_funding`. Raw venue files, normalized intermediate fixtures and screenshots are local evidence.

## Reproduce

1. `python make_causal_deribit245.py` builds the three causal 10-second price and funding fixtures. `python make_causal_deribit245.py --full-day` generates the exploratory versions.
2. `node replay_deribit_production245.cjs --native-exit` runs the primary native option sale and perpetual cover. Repeat with `--full-day` for exploratory intervals.
3. `node replay_deribit_production245.cjs` and the `--full-day` variant generate the forced-close diagnostics solely for comparison. Those rows remain outside the score.
4. `python verify_deribit245_production_r79.py` independently validates the published report. It reconstructs source decision quantities, timestamps, availability and contract economics with Decimal. The raw ticker is independently integrated over each held segment, while every timed simulated portfolio mark contributes to intrahold drawdown.
5. `python export_deribit245_r79_workbook.py --verify` checks the generated workbook-compatible companion.

## Scope

Historical Deribit production quotes can test the original strategy code against a specified input scenario. The scored rows use 0.002 BTC threshold, 100 ms simulated order arrival, a manual native option sale at 07:29:30 UTC and two ordinary source polls thereafter. Only May and June are flat using original source actions. After the same procedure, April's 10 USD short remains open. No source-author account orders or defaults are reconstructed by these models. The author did not specify the two trade clocks. Fee assumptions, funding and intrahold marks are documented independently from workbook drawdown, which uses the one completed episode's start and finish. Daily exploratory cases are paired with the same day and do not represent additional independent market samples.
