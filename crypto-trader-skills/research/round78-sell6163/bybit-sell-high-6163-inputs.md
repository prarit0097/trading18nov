# Bybit Sell High historical settlement evidence

Run `python verify_bybit_sell_high6163_r78.py INPUT_DIRECTORY` against the captured evidence. The script looks for `../buy6162` and `../../round66/dual6162` from the supplied input directory unless `--buy-input` and `--older-btc-input` override these locations.

The report lists all six public MNTUSDT trade-archive URLs and matching public Bybit 1-minute API URLs. Save captures as `MNTUSDT_YYYY-MM-DD.csv.gz` and `mnt-candles-YYYY-MM-DD.json`. Reacquired request response timestamps may differ. Every capture is linked and hashed in the evidence JSON. The FAQ and introduction Wayback URLs on their own lines in the source section supply the archived rule versions. Save those archives under the documented `archive-Dual-Asset-Mining-FAQ-20260304.html` and `archive-Introduction-to-Dual-Asset-20260304.html` names, respectively. The capture manifest records these source-to-file mappings.

The shared Bybit later guide, desktop order history and app order list are pinned through the Round 78 Buy Low evidence. The preexisting December 2023 BTC archive and the issuer source image are pinned under the earlier evidence directory. Screenshots are reviewed manually and should be retained outside the publication. Only independently recomputed economic values, product-specific trade observations, original source URLs and evidence hashes are in the public checkpoint.

The market verifier checks all high, low, turnover and volume values with the archived prints. An API open can use the immediately preceding close, and two candles may choose a different close from the last raw archived print at the same millisecond. This tie does not affect either product's price branch.

The terminal scenario values MNT using the displayed settlement price as the hold benchmark. It neither assumes direct cash credit receipt nor merges MNT observations into the BTC or ETH result score. The next recorded Buy Low principal agrees with the eight-hour payoff to its displayed four places and serves as a separate witness. No accounts, subscriptions or orders are needed to run the verifier.
