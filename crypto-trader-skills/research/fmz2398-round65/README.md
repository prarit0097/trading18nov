# FMZ #2398 reproduction

Use a local scratch directory with Python 3.13 and Node. Copy the three scripts here into it. Save the exact pinned FMZ export as 2398.md and the captured publisher page as fmz-134174.html. The entry for #2398 in the coverage audit identifies the pinned URL. The release report gives the expected source hashes and the publisher URL. The staging script requires both sources to match.

Retrieve the public snapshots and trade tapes identified under days in the release report and check their SHA-256 values. Place them under book2398 in this layout, using the venue, market and data kind from each recorded URL.

~~~text
book2398/<venue>-<symbol>-<kind>.csv.gz                 December 2019
book2398/<date>/<venue>-<symbol>-<kind>.csv.gz          all other dates
~~~

From the scratch directory, run the following three commands per date, replacing DAY with 2019-12-01, 2020-02-01, 2020-03-01 or 2020-05-01.

~~~text
python stage2398.py DAY
node replay2398.cjs book2398/tape-DAY.json.gz book2398/first-DAY.json
node replay2398.cjs book2398/tape-DAY.json.gz book2398/repeat-DAY.json
~~~

Run the independent verification in publication order.

~~~text
python verify2398.py 2019-12-01 2020-03-01 2020-05-01 2020-02-01
~~~

This checks deterministic native outputs, causal inputs and closed accounting, then writes the canonical report. Archived inputs and intermediate receipts stay in scratch.
