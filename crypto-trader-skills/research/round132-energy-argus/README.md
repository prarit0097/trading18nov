# FMZ #1013 and #1201 source checks

The original TradingView publication and the FMZ port of #1013 share the same unqualified USOIL daily and four-hour inputs. The original publication used a DWTI chart and different StochRSI smoothing and execution logic. The original FMZ market-data binding and its historical observations remain unresolved. [TradingView publication](https://www.tradingview.com/script/lBUPkGLN-RS-Khizon-DWTI-Strategy-V0/)

The Arquivo.pt response for each tested Argus history URL or landing page reported zero results from 2018 through 2021. The separately dated control returned archived records. The source check leaves #1201 without the historical score series. [Archive checks and exact request URLs](round132-energy-argus-alternative-boundary.json)

Copy the verifier and its two receipt manifests to scratch beside the captured responses. Use the logged response names and hashes. The TradingView Pine files are the content fields extracted from the same responses. Pass a directory containing the four pinned FMZ Markdown files and the project research path.

    python -B verify_alt_receipts.py PINNED_FMZ_DIRECTORY REPOSITORY_RESEARCH_DIRECTORY
