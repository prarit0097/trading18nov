# FMZ #5462 July Martingale grid replay

This replay uses the July 17, 2022 source with its published default long-side settings. The source stops at its first order when lowercase `uuid(16)` is unavailable. The offline host supplies a unique 16-character suffix and validates the resulting client identifier before it reaches the local market-order stub. The July strategy body and published inputs are byte-for-byte unchanged. Two compliant ID formats produce identical order times, sizes, prices and P&L. The older February revision is documented separately. [FMZ source](https://www.fmz.com/strategy/345080) · [Original helper search](../round93-5462/fmz-native-round93-5462-native-lineage-helper.md) · [Binance client order ID rules](https://developers.binance.com/docs/derivatives/usds-margined-futures/trade/rest-api/New-Order)

| Market | Closed cycles | Net win rate | Gross P&L | After fees | After fees and funding | Closed drawdown | Marked drawdown |
|---|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 1 | 100% | +3.6708 | +3.3737 | +3.3551 | 0.0000 | 5.2643 |
| ETHUSDT | 1 | 100% | +1.0142 | +0.9347 | +0.9347 | 0.0000 | 0.4701 |

Amounts are in USDT. The replay runs on archived August 1, 2022 Binance USD-M data with 500 USDT synthetic equity. It uses 4 basis points per market fill and the first received quote after the configured 100 ms order delay. Displayed quote size covers each order. An independent pass recomputes the original source's separate position and ticker request times, grid adds and profit trigger. BTC opens 0.004 BTC, adds 0.004 and 0.008, then closes the entire 0.016 BTC. ETH opens and closes 0.059 ETH. The source UI's 7.5 basis point fee estimate would reduce matched-fill net P&L to +3.0951 USDT for BTC and +0.8652 USDT for ETH. One completed cycle per market gives very little evidence about future win rate.

The replay's BTC funding charge uses the official rate and a causal derivative mark. Binance's public historical funding response leaves that settlement mark blank. Closed drawdown uses completed cycles. The separate marked drawdown values include the open position. The original deployed order-ID helper, live account records and exact fill acknowledgments are unavailable. [Market archive](https://github.com/binance/binance-public-data)

## Reproduce

Prepare a Windows scratch folder with the inputs, exact files and hashed decoder from the [Round 86 reproduction](../round86-5462/reproduce5462.md). Keep the archived July markdown, FMZ script, runtime, exchange tapes and original strategy files outside Git. Put this directory's replay script and verifier into the scratch folder. Run the replay through the [offline launcher](../round69-bybit1101/sandbox.ps1). Run the following from scratch after resolving the launcher path.

~~~powershell
$launcher = 'path/to/sandbox.ps1'
$root = (Get-Location).Path
foreach ($market in @('BTCUSDT','ETHUSDT')) {
    $stem = $market.Replace('USDT','').ToLowerInvariant()
    foreach ($test in @('hex remote','base36 remote','hex cache','missing remote')) {
        $id, $profile = $test -split ' '
        $out = if ($id -eq 'missing') { "$stem-missing.json" } else { "$stem-$id-$profile.json" }
        & $launcher -Root $root -Script 'replay_july5462.cjs' -Argument "$market $out $id $profile" -TimeoutSeconds 105
    }
}
python verify_peer5462.py . > verify_peer5462.json
python verify_july5462.py path/to/round86-inputs path/to/round62-inputs path/to/archived-fmz-july.js
~~~

[Replay and verified economics](fmz-round96-5462-july-order-id-replay.json) · [Independent decision audit](verify_peer5462.json)
