# OKCoin two-level depth request

The April and August 2016 spot REST captures both document depth sizes from one to 200. The original bot asks for two prices on each side and reads a third. Its pinned client test fixture matches all twelve values in the venue's undated documentation example. The example uses an unspecified depth size and supplies no historical BTC/CNY market state.

Download the archived responses in captures-5092.json into scratch as their keys plus .body. Run verify_5092_depth.py with --scratch and --fixture pointing to the client fixture used by the Round 79 research. It verifies both original bot revisions, the documented sample payload, the empty markup and the scoped Common Crawl result. [2016 OKCoin China docs](https://web.archive.org/web/20160422200550id_/https://www.okcoin.cn/about/rest_api.do)
