# Huobi 2019 quantity units and fill receipts

Huobi's dated API requires quote value on a market buy and base amount on a market sell or limit order. The strategy's missing Buy wrapper receives the negative base balance change. The strategy discards the wrapper result and inserts a local row before committing. Its row cannot corroborate exchange admission, fill, fee or linked settlement. The dated issuer SDK exposes order and fill methods under different names.

Download each capture's final_url in captures-5141.json into a scratch directory as its key with a .body suffix. Copy the manifest there. Run verify_5141_issuer.py with --scratch and --source pointing to the pinned strategy Markdown. The verifier uses Beautiful Soup and checks the seven captured response bodies and original source hashes. [Archived Huobi issuer docs](https://web.archive.org/web/20191119103919id_/https://huobiapi.github.io/docs/spot/v1/en/)
