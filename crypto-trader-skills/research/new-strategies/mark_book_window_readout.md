# Native four-coin mark and book timing

## Checked recordings

For each cell the three counts are usable four-coin books / fresh four-coin mark publications / both simultaneously, out of 16 adjacent decision choices. The last cell requires every stage to pass. Fresh publication measures when Delta published its mark. The age of its underlying index observations is unknown. These counts use one native market feed and cannot establish margin, fill, or profitability. [Exact rules](mark_book_window_protocol.md) · [Implementation](mark_book_window.py)

| Recording | Decision | One-second-delayed attempt | Ten-minute exit | All three stages |
| --- | ---: | ---: | ---: | ---: |
| [05:35 development](mark_book_window_1796276100_results.json) | 5 / 16 / 5 | 6 / 16 / 6 | 10 / 16 / 10 | 2 / 16 / 2 |
| [06:05 forward](mark_book_window_1796277900_results.json) | 4 / 16 / 4 | 5 / 16 / 5 | 9 / 16 / 9 | 2 / 16 / 2 |
| [06:20 forward](mark_book_window_1796278800_results.json) | 9 / 16 / 9 | 10 / 16 / 10 | 0 / 16 / 0 | 0 / 16 / 0 |
