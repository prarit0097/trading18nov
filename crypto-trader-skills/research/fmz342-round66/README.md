# FMZ #342 scope reproduction

Copy this directory into scratch. The [scope report](../fmz-native-round66-342-ema-three-expiry-scope.json) records the publisher and exact asset archives. Save the pinned source as 342.md, the publisher HTML as publisher.html, the original FMZ indicator article as fmz-ta-page.html and the authored clock sibling as clock-sibling.md. Keep the original pinned catalogue row in pinned-catalog.json. Retrieve the 18 market files under the recorded filenames.

Run the following from scratch. Pass the pinned FMZ repository archive and [prior clock report](../fmz-native-round63-342-ema-clock-recovery.json) by path. Execute the native checks in a network-disabled environment.

~~~text
python helpers.py fmz.zip
python stage_market.py
node audit.cjs expanded-native-first.json
node audit.cjs expanded-native-repeat.json
python verify.py fmz-native-round63-342-ema-clock-recovery.json
~~~

The verifier checks the unchanged program's requests against independently calculated EMA values. No orders or fills are created by these controls.
