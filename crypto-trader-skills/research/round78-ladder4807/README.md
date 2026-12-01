# FMZ #4807 BTC/CNY ladder hedge

The recovered Huobi book contains 150 levels on each side. The dated ticker and detail endpoint corroborate the book. The original hedge makes decisions using both venue books, and the parallel OKCoin snapshot and paired order receipts remain unavailable.

Run `python verify_4807_market.py <scratch> --fetch` to stage the pinned source and public captures. Run `node verify_4807_clock.cjs <scratch>` for the original strategy's order-clock fixture. The report separates the observed Huobi book from the modeled fee and acknowledgement checks. [Detailed evidence](../fmz-native-round78-4807-cny-book-fees.json)
