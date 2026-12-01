# Weekly quota checkpoint

The weekly reserve reached 15% before the spring BTC/ETH replays started. Strategy coverage stays at 32 pending. Delta Demo entry holds were verified.

For strategy 4925, six completed quote downloads are recorded in checkpoint.json with sizes and SHA-256 hashes. Keep the March through May 2022 pairing and order assumptions in protocol.md. On resumption, verify the archived hashes and run each of the three dates. Use the pinned source document and rule crosswalk described in the [Round 93 replay](../round93-4925/README.md). Run from the skill-bundle directory.

~~~powershell
$case = 'research/round105-spring4925'
foreach ($date in '2022-03-01','2022-04-01','2022-05-01') {
    python "$case/replay-spring.py" $date 'research/round103-4925/replay_dec4925.py' --prior 'research/round93-4925' --source $pinnedInputs --quote-dir "$scratch/$date" --output "$scratch/$date/replay.json"
    if ($LASTEXITCODE) { throw "Replay failed for $date" }
}
~~~

The February checkpoint remains the latest verified workbook release. In parallel, strategy 4547's exchange dates bound the full original basket's first-of-month candidates to three days already tested. Its historical June 14 candidates still need causal depth and the original adapter. Strategy 643's next probe should use the documented FMZ historical identifier `Futures_OKX` for the six expiring BTC and ETH markets, covering the May 29 21:00 to June 1 00:00 UTC hourly warmup in 2020. That probe has not run. Strategy 5661's first coverage date returned 401 for anonymous quotes and trades. Its March 1, 2024 files downloaded before the reserve and still need a replay check. [FMZ identifiers](https://www.fmz.com/user-guide/backtesting-system/supported-languages-and-exchanges)
