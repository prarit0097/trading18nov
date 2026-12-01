# FMZ #4426 BTC and ETH order-scope check

The published configuration trades 19 named altcoins. Its BTC price supplies the benchmark, and its ETH price is unused. The two automated order paths use the configured symbol list. The command handler can send orders for another symbol after receiving a human command.

Four runs of the pinned signal code use the same 192 five-second polls on 1 June 2020, with quotes admitted by historical receipt time. Adding BTC through the published symbol setting yields 59 BTC buy intents. Adding BTC and ETH yields 56 BTC buy intents. No BTC sell or ETH intent occurs. The fixed BTC-to-itself ratio equals one, so BTC signals in the extension arise from movements in the rest of the basket. These are signals with seeded zero holdings. The unchanged source requests cancellation only after an order ID is returned and raises in ordinary Python post-send bookkeeping. The missing account records and absence of a close prevent scoring.

Stage the inputs with the preceding [collector](../round74-hedge4426/README.md). Then run:

    python verify_4426_scope.py <round74-input-folder> <scratch-folder> ../round74-hedge4426 <report.json>

The script retrieves the extra public ETH quote slice on its first run and checks the exact previously captured market slice digests. On a repeat run it uses the locally cached ETH slice. [Published Python strategy](https://www.fmz.com/strategy/201963) · [FMZ API documentation](https://www.fmz.com/bbs-topic/5447)
