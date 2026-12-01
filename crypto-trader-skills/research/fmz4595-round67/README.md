# FMZ #4595 archival replay

Start with the [entry checkpoint](../fmz-native-round67-4595-eth-quarter-entry.json) for exact source, publisher, original February 2021 trade witness, denied-date response and later ETH-quarter market archive identities. Run the [round 63 ETH quarterly staging](../fmz4910-round63/README.md) to prepare its input, dates and matching official candles. Save the FMZ TA page used for #342 as documented in its [scope report](../fmz-native-round66-342-ema-three-expiry-scope.json). The local paths used by stage.py, extend.py and adapt_host.py are relative to the research scratch layout and refer to those staged inputs and public scripts.

Run stage.py and adapt_host.py after preparing the input files. Use replay.cjs in network-disabled scratch with first4595.json.gz as the argument. Run preflight_report.py to verify entry-only evidence. The [settled report](../fmz-native-round67-4595-eth-quarter-settled.json) lists the five additional official depth capture URLs and receipts. Retrieve those captures and the official matching trade inputs, then run extend.py, compact.py and adapt_extension.py. The compacted input retains all best quotes and full execution depth around the order windows.

Run the extended replay twice, with the same offline host and current working directory.

~~~text
node replay_extended.cjs extended-first.json.gz
node replay_extended.cjs extended-repeat.json.gz
python verify_extended.py
~~~

The extension verifies the authored stop's own order sequence against the recorded archive and independently reconciles inverse economics. The model uses isolated margin. The earlier published 2021 window is retained separately.

The published LF-normalized extended runner was also replayed independently. Its full journal matches the original repeated archival runner, with a different runner-file hash. [Runner comparison proof](published-runner-proof.json)
