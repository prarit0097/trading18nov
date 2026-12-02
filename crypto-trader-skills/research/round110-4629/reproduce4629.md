# FMZ #4629 automatic ETH rotation

The published portfolio code generated an opposing ETH IOC that returned the modeled one-way ETH position to zero. The replay starts with a fresh index and a flat ETH position at 2021-11-01 00:00 UTC and uses all 24 default Binance USD-M perpetuals through 02:00 UTC. The original portfolio account and order admission remain unverified. This is pending research with no scored rows. [FMZ strategy publication](https://www.fmz.com/strategy/322094)

The first modeled short sold 0.004 ETH at 4,287.37 at 00:02:45 UTC. At 00:33:20 UTC the strategy's target was +3.45 USDT and the short position marked at the ask was −17.26 USDT. The gap of 20.71 USDT crossed the 20 USDT buy gate. A target of zero at the same quote would leave the short in place. The available ask was 4,317.30 at zero, 25 and 100 milliseconds of extra delay and 4,317.15 at 250 milliseconds. At the issuer’s baseline 0.04% taker rate per fill, the after-fee loss was 0.133487472 USDT or 0.132887232 USDT at 250 milliseconds. Binance’s funding observations were at 00:00:00.009 and 08:00:00.014 UTC, outside the interval in which the short was held. [Binance fee schedule published September 23, 2021](https://www.binance.com/en-IN/blog/futures/421499824684902239)

The separate FIFO ledger gives the same first close with partial displayed liquidity enabled. Its second 0.002 ETH match earned 0.013042872 USDT in each delay scenario. The 250-millisecond scenario crossed through zero on that second order and ended with a 0.002 ETH short. The full-quantity-only scenario had two returns to flat under each delay and ended with a 0.004 ETH short. The largest ETH midpoint drawdown in that scenario was 0.1804 USDT from a 1,000 USDT modeled wallet. Other symbols contribute to the index and their orders remain inert. Price and available quantity come from archived L1 quotes on the relay receipt clock. Binance’s separate trade tape corroborates the 0.01 USDT price tick and 0.001 ETH quantity increments. [Tardis quote data](https://docs.tardis.dev/downloadable-csv-files/data-types)

The replay provides Python’s JSON module to the host and records the requests before signing. The source has no JSON import and passes a decimal millisecond timestamp into FMZ’s order handoff although Binance expects an integer. The dated host’s global namespace, exact signed timestamp, original cash and matched portfolio execution are open.

## Reproduce

Use Python 3.11 or later and a checkout of the public research repository. Place the four Round 110 scripts together in an empty scratch directory. Run the following from that directory. Set the path on the first line to the checkout’s research folder. The collector uses the existing Round 74 script and verifies the earlier 16-minute prefix across every market. The replay reuses the published Round 92 source loader and checks the pinned source SHA-256. All fetching is public and the replays run offline.

```powershell
$env:ROUND110_4629_RESEARCH = '<checkout>/crypto-trader-skills/research'
$source = 'https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E6%8C%87%E6%95%B0%E5%AF%B9%E5%86%B2%E4%BF%AE%E7%BD%97%E5%9C%BA-001.md'
curl.exe --fail --silent --show-error --location --output source4629.md $source
python collect_4629_extended.py --folder extended-quotes

$venue = 'https://data.binance.vision/data/futures/um'
$archives = @(
    'daily/aggTrades/ETHUSDT/ETHUSDT-aggTrades-2021-11-01.zip',
    'monthly/fundingRate/ETHUSDT/ETHUSDT-fundingRate-2021-11.zip'
)
foreach ($archive in $archives) {
    $name = Split-Path -Leaf $archive
    curl.exe --fail --silent --show-error --location --output $name "$venue/$archive"
    curl.exe --fail --silent --show-error --location --output "$name.CHECKSUM" "$venue/$archive.CHECKSUM"
}

python run_4629_extended.py --output round110-4629-extended-eth.json
python reconcile_4629.py
```

| Evidence | SHA-256 |
|---|---|
| Pinned strategy source | `68054f6cd423202ba1912c49a4c5626c734f2d9327eaab8e6841e66244e62bd6` |
| Quote manifest for 1,622,378 archived rows | `d57932b126418588688b99d3bbc990e21f103c7e74272c398e72e5ab8b3254cb` |
| Binance ETHUSDT aggregate trade archive | `1c89a5b103d5e6ca09b02d4ee16c36e171936f6b9e59e7b82a7651421605763f` |
| Binance ETHUSDT funding archive | `d9a7e22a237717f23d4b0505f14613359b7ea7831b23a78653a891cbbe3d521c` |
| Exact-source trace | `978383a9b16434d73b9e105eb7d9157f5565d51f2ba21fcdff607e8680f33ab6` |
| Compact independent report | `c26802d97f632956020e7cdf8c2ec95d2a620fa439dda42a4acfcaf90df0267c` |


## Public contract filters and adapter evidence

The October 14 and November 13, 2021 Binance futures captures bracket the modeled November 1 session. Their ETHUSDT filters match. The checksummed Binance mark series bounds all 28 IOC prices throughout their entire respective arrival minutes. Both captures list a 0.01 USDT price tick, 0.001 ETH limit quantity step and 5 USDT minimum notional. These are public instrument checks. They leave the original FMZ request fields and original portfolio state unresolved.

From the same scratch folder, run `python verify_exchange_filters4629.py --trace round110-4629-extended-eth.json --scratch filters --out round110-4629-exchange-filters.json --fetch`. Run `python capture.py` and `python verify_4629_io_sources.py` in scratch to recheck the public adapter and Binance REST references. These commands read public data only. Historical page contents can change and the pinned verifier checks their SHA-256 hashes.
