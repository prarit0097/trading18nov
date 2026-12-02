# FMZ #4629 IOC acknowledgement and position evidence

A January 27, 2022 FMZ archive matches the original 584 executable lines and contains no robot link. Binance's November 2021 futures specification defaults new order responses to ACK and documents a terminal response for special limit orders that specify RESULT. The source sends neither a response type nor a client order ID. [FMZ archive](https://web.archive.org/web/20220127143046id_/https://www.fmz.com/strategy/322094) · [Binance Futures specification](https://web.archive.org/web/20211103091620id_/https://binance-docs.github.io/apidocs/futures/en/)

At the earlier November 1 conditional ETH close, the original code logs the same 0.004 ETH for every non-null fixture reply. Injecting zero, partial and full fills into the next account refresh leaves positions of −0.004, −0.002 and 0 ETH respectively. The source returns Python's built-in function `id` regardless of reply contents. The test establishes the limit of the original logs. A dated signed request and order-linked fill receipts are still needed to score a historical close.

Run from this folder with Python 3.11 or later and Beautiful Soup. Keep the HTML and market inputs in scratch. Reuse the verified Round 110 conditional trace, quote directory and pinned strategy Markdown, following the repository's Round 110 reproduction steps when they need to be regenerated.

```powershell
$research = '<absolute path to crypto-trader-skills/research>'
$round110 = '<absolute path to Round 110 scratch containing the three inputs>'
curl.exe -fLsS -o author-20220127.html 'https://web.archive.org/web/20220127143046id_/https://www.fmz.com/strategy/322094'
curl.exe -fLsS -o binance-2021-archive.html 'https://web.archive.org/web/20211103091620id_/https://binance-docs.github.io/apidocs/futures/en/'
python verify_4629_ioc_ack.py --research "$research" --source "$round110/source4629.md" --trace "$round110/round110-4629-extended-eth.json" --quotes "$round110/extended-quotes" --archive author-20220127.html --venue binance-2021-archive.html --out round127-4629-ioc-ack.json
```

The verifier checks both archive hashes, the pinned Markdown and the inherited trace and quote hashes. Execution uses the original publisher code, the recorded quote and signal fields, and simulated reply and account objects. The fixture sends no API requests.
