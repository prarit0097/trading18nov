# Strategy 4925 on February 1, 2022

The strategy ran through the UTC session on two public Binance spot quote archives with the prior BTC/ETH settings and no forced closing orders. Seven modeled orders passed the causal price and displayed size checks. Four sales offset 0.0388 ETH of the first purchase. Their modeled gross P&L was 3.133804 USDT, allocated fees were 0.211402 USDT and net P&L was 2.922402 USDT. The first purchase still held 0.0170441 ETH. The second purchase and initial BTC sale also had no complete offset. Sampled wallet drawdown reached 2.177% (222.891534 USDT). The wallet mark includes starting inventory. The four partial offsets remain diagnostic evidence and the strategy stays pending.

The fixed fee is 0.1% per trade in the received asset. The dated exchange filters in the harness serve as witnesses. An exact February exchange-info response and the historical weighted-price check were unavailable. [Binance archive coverage](https://docs.tardis.dev/historical-data-details/binance) · [Published strategy](https://www.fmz.com/strategy/329093)

## Reproduce

From the repository root of the skill bundle, prepare a scratch directory containing the BTC and ETH archives at `btc/binance-quotes.csv.gz` and `eth/binance-quotes.csv.gz`. Use the URLs and SHA-256 receipts in `february-replay.json`. Prepare a separate input directory containing the same pinned strategy document and rule crosswalk described in [the earlier replay](../round93-4925/README.md).

~~~powershell
$case = 'research/round104-february4925'
python "$case/replay-february.py" 'research/round103-4925/replay_dec4925.py' --prior 'research/round93-4925' --source $pinnedInputs --quote-dir $scratch --output "$scratch/february-replay.json"
Copy-Item -LiteralPath "$case/preregistration.md" -Destination $scratch
python "$case/verify-february.py" $scratch
~~~

The verification script reads both raw archives independently. It checks receipt clocks, fills, fees, wallet marks and drawdown with decimal arithmetic. It also checks which ETH sales drew from the original buy.
