# FMEX depth and mining reward evidence

The February 4, 2020 FMEX documentation preserves a dated BTCUSD_P order-book snapshot and its next update. The resulting depth has five asks and three bids. Those inputs reach the depth limits of both archived #359 variants. The pinned #358 script stops on an undefined `calcDepth` reference. Of five related archived helper bodies, none supplies the four values that this version expects. [FMEX documentation capture](https://web.archive.org/web/20200311155348id_/https://developer.fmex.com/zh.html)

With a separately labeled synthetic deep book, the published #359 size of 10 produces no orders. A 100-unit diagnostic reaches 101 mock contracts. The issuer's standalone maker, taker and position examples have no associated order from either strategy. The author's reward-policy example also leaves an extra factor of 0.5 unexplained in the pinned implementation. Closed trading and reward metrics remain pending. [Author's mining guide](https://www.fmz.com/digest-topic/5843)

## Reproduce

Keep archived source and pages in scratch using the public paths and checksums in the [canonical report](fmz-native-round97-358-359-depth-and-reward.json). The three pinned Markdown inputs go at the relative locations in `stage_fmex358359r97.py`. Run the source census and data staging from scratch, then use the [offline launcher](../round69-bybit1101/sandbox.ps1) for the archived source.

~~~powershell
$launcher = 'path/to/sandbox.ps1'
python fetch_fmex358359r97.py
python stage_fmex358359r97.py
& $launcher -Root (Get-Location).Path -Script 'verify-source358359r97.cjs' -TimeoutSeconds 40
python seal_fmex358359r97.py
~~~
