# FMZ #4406 Binance–OKX BTC net hedge

The bounded replay retains the original 1 BTC iceberg and both spread settings. It supplies a 100× OKX lot conversion and one decimal of price precision to match the BTC instruments. The source opens and offsets both perpetual legs in net mode. One of 17 July candidates passed all four recorded depth and price checks. [Publisher strategy](https://www.fmz.com/strategy/437254) · [Detailed result](../fmz-native-round73-4406-perpetual-net-hedge.json)

Create scratch folders named `round73/hedge4406` and `round59/4406` underneath a common directory. Stage the public quote, book and mark inputs using the URLs and digests in the prior [Round 59 report](../fmz-native-round59-4406-okx-binance-swap.json) and the current evidence. Copy the Round 59 report into the Round 73 directory. Save the pinned source as `4406.md`, publisher page as `author.html` and the public exchange metadata with the names recorded in the report.

Copy the scripts into the Round 73 folder and follow the report's reproduction commands. Use a local Node executable named `node.exe` for the Windows AppContainer. The published scripts use LF endings. The original scratch hashes are preserved alongside the published digests. The author’s deployment and unchanged numeric defaults remain separate from the scored BTC scenario.
