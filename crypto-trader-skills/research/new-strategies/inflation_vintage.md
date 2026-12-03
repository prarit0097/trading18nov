# U.S. CPI release-vintage direction study

The rule produced 11 directional observations across the 22 CPI-U releases published from January 1, 2025 through December 2, 2026. November 2024 supplied the prior initial reading for the first comparison. These are announced release times and directions, with no assumption about when a trader received the report or executed a trade.

| Release year | Published releases | All long | All short | Observed abstentions | Unknown |
|---|---:|---:|---:|---:|---:|
| 2025 | 11 | 4 | 3 | 3 | 1 |
| 2026 through Dec 2 | 11 | 2 | 2 | 6 | 1 |

Both monthly seasonally adjusted changes must strictly increase from their respective immediately preceding data month's published initial reading for a short, or both strictly decrease for a long. A tie or mixed direction yields an abstention. The comparator is the previous initial print. Economist consensus, year-over-year rates, later revisions and asset prices play no part in constructing this registry.

## Publication and timing

Each official archive entry supplies its reference month, exact report date and 8:30 a.m. Eastern embargo. The builder converts that publisher clock to UTC with the America/New_York time zone and checks its weekday and date against the release URL. The sample splits by publication year. The distinction matters because December readings arrive in January. [BLS CPI release archive](https://www.bls.gov/bls/news-release/cpi.htm)

Both values agree between the latest monthly column in Table A and the last seasonally adjusted monthly column of Table 1 for 22 archived releases, including the November 2024 seed. For March 2025, the archived PDF release text and its Table 1 independently give a headline decline of 0.1% and a core increase of 0.1%. These are two extracts within the same contemporary government publication. A hash identifies the normalized captured source cells, and cannot establish exactly when BLS served a particular byte sequence on release day. [March 2025 CPI, PDF pp. 1 and 8](https://www.bls.gov/news.release/archives/cpi_04102025.pdf)

The government funding lapse left October 2025 without a publication. The December 18 release for November 2025 has two missing monthly cells. Its two-month comparisons cannot supply the missing one-month rates. The January 13 release for December 2025 provides valid current changes but lacks the adjacent November comparator. Both actual releases are marked unknown. October 2025 has no synthetic release time. [November 2025 release](https://www.bls.gov/news.release/archives/cpi_12182025.htm) · [December 2025 release](https://www.bls.gov/news.release/archives/cpi_01132026.htm)

## Reproduction

Run `python inflation_vintage.py` next to the [source records](inflation_vintage_sources.json) and [published event registry](inflation_vintage_events.json). The checker rebuilds the 22 dates, values, adjacent comparisons, directions and normalized individual source-record hashes in memory. Each event links directly to the archived BLS release. A positive side means long and a negative side means short. A numeric zero records a known abstention. A null records unavailable evidence.

There are only 11 directional release events across both years. Four asset observations on the same event share the announcement and cannot be counted as four independent news events.

## Independent workbook check, December 3, 2026

The source and workbook reviewer independently checked the UTC conversions using Windows Eastern Time and reconstructed all classifiable signs with decimal arithmetic. The execution checker reconciled 22 releases, 704 market source pages, 7,598 candles, 16 timing/venue paths and 336 contract-leg reconstructions. The one-minute 2026 production model priced three of four signals, won zero and netted −$1.95178896. Starting with $1,000 in the separate sensitivity priced all seven 2025 production opportunities, with two wins and −$7.193560503 net. These are historical candle simulations. [Execution assumptions](inflation_execution_protocol.md) · [Execution results](inflation_execution_results.json.gz)

The twelfth tab **CPI news timing** records both publication years, all 22 event decisions, prices and controls expressed as modeled basket outcomes, plus unavailable results. The workbook was reopened in both formula and cached-value modes. All 11 preceding worksheet XML parts matched their originals byte for byte, and the same check preserved all previous worksheet values and styles. The added tab matched 447 source fields in 45 rows, including 239 numeric fields, 56 intentional blanks and 26 verified source hyperlinks. The saved workbook SHA-256 is `291ee346d4f837c556389061ebd37824ef10b8f2224be30064e263208b51cb25`. [Research workbook](strategy-research.xlsx)

