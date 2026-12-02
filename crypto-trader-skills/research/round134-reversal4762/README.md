# FMZ #4762 July 1 OKX expiry controls

The fixed first poll and four inherited arrival delays were applied to the original current-week contract and the next-week and quarterly alternatives. Current-week and quarterly quotes at zero and 25 ms show enough for one contract. The exact take-profit prices, 58,690.0458 and 59,127.2184 USD, fall between 0.1 USD ticks. The next-week first ask shows 0.2 contracts, and the later arrivals move above the first order's cap. Public trades below the authored stop for the two full-size candidates appear well before the first strict trade through their targets. An accepted target, a later cancel or reversal, and the final balance require additional execution evidence.

FMZ's OKEX example uses an explicit precision setting. The later adapter reference supplies the contract selectors and lot units. The recovered documents leave the historical automatic price conversion open. OKX's public fee framework places BTC-USD futures in Group 1 at 0.0200 percent maker and 0.0500 percent taker for a regular user. Inverse contract fees use BTC, based on filled contract value divided by fill price. The public account fee endpoint requires account authorization. [FMZ precision example](https://www.fmz.com/strategy/108887) · [FMZ OKX adapter](https://www.fmz.com/syntax-guide/exchanges/cex/okx) · [OKX fee framework](https://www.okx.com/help/updates-to-global-fee-framework) · [Inverse fee calculation](https://www.okx.com/en-us/help/how-to-calculate-the-contract-transaction-fee)

The public settlement and delivery endpoints returned recent records but no July 1 daily settlement or July weekly delivery rows. They returned the September 25 quarter delivery at 83,933.3435920476243962 USD, outside the selected day. Daily settlement is scheduled for 08:00 UTC. The calendar diagnostic ends before it and assigns no fills, fees, funding, settlement or P&L. [Settlement API](https://app.okx.com/docs-v5/en/#public-data-rest-api-get-futures-settlement-history) · [Daily settlement rules](https://www.okx.com/en-gb/help/expiry-futures-daily-settlement-mechanism)

Reuse the staged Round 132 OKX archive and the pinned Round 133 weekly report. The calendar command reads local inputs only. The second command optionally repeats public venue settlement checks. Recent control data change over time.

```powershell
python -B check_calendar.py '<Round 132 OKX market scratch folder>' '<Round 133 weekly report path>'
python -B probe_settlement.py
```

The report records the two input archives, three quote files and their hashes. The fixed scope is described in [protocol.md](protocol.md).
