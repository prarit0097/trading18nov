# Remaining strategy backtests, round 78

Three strategies gained scored historical scopes. Four pending cases gained new evidence. Of the original 785 cases, **415 have tested scopes, 303 have documented exclusions and 67 remain pending**. The original workbook gained three result rows and now includes 5,767 tested catalogue entries.

## Tested scopes

- **#5966, Hummingbot D-Man V3.** The first ETH signal in the registered screen came from 100 closed three-minute candles. One modeled 0.104 ETH maker entry closed through the native 45-minute time limit. Gross P&L was **−0.21424 USDT**, fees were **0.173916184 USDT** and net P&L was **−0.388156184 USDT**. Closed drawdown was 0.388156184 USDT. Marked drawdown was 1.99159314744 USDT. The test isolates one native executor with explicit ETH settings and a 2,000 USDT controller budget. [Evidence and reproduction](round78-dman5966/README.md)
- **#5982, Hummingbot PMMister.** The 200 USDT configuration completed one matched 0.00011 BTC spot maker cycle before the native position-hold deadline. Gross P&L was **+0.0008536 USDT**, fees were **0.01710001506 USDT** and net P&L was **−0.01624641506 USDT**. Closed drawdown equals the net loss. The 0.00000988 BTC remainder is marked separately. The ETH order reached the source hold branch with exposure still open. [Evidence and reproduction](round78-pmm5982/README.md)

- **#5985, Hummingbot BTC/ETH statistical arbitrage.** A fixed 60-second controller interval and 1-second executor clock closed one paired maker cycle in 39 seconds. The two positions were flat at the end. Gross P&L was **+0.12480 USDT**, modeled fees were **0.062401952 USDT** and net P&L was **+0.062398048 USDT**. Closed drawdown was zero. The default 1-second controller replay did not complete a paired cycle in the tested probes. [Evidence and reproduction](round78-statarb5985/reproduce5985.md)

## Pending scopes

- **#4807, FMZ BTC/CNY ladder hedge.** A historical Huobi book with 150 levels per side now has corroborating ticker and trade evidence. The second venue's matching book, inventory and paired fills remain missing. [Evidence and reproduction](round78-ladder4807/README.md)
- **#4855, FMZ Turtle Soup.** The archived publisher page identifies a BSV/USD preset. The original sizing logic receives no contract multiplier for the BTC and ETH diagnostic keys, including all four historical triggers. The original order helper and eligible BTC or ETH preset remain missing. [Evidence and reproduction](round78-turtle4855/README.md)
- **#6162, Bybit BTC Buy Low.** The issuer examples and 8,747 archived prints support the USDT settlement branch for two related tickets. Their shared expiration yields a modeled **+0.62180822 USDT** on 200 USDT. Actual credited payout, account environment and realized costs remain unverified. [Evidence and reproduction](round78-buy6162/bybit-buy-low-6162-inputs.md)

- **#6163, Bybit Sell High.** Dated MNT order history and the official spot data support the conversion formula. One reconstructed amount matches the next displayed principal. The example is in MNT, and credited BTC or ETH settlement remains unverified. [Evidence and reproduction](round78-sell6163/bybit-sell-high-6163-inputs.md)

## Verification

The [coverage audit](remaining-backtest-round78-coverage.json) accounts for all 70 cases pending at the start of the round. Independent checks verified the three scored replays and the four pending diagnostics. The repository suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.
