# Workbook scoring for Hummingbot BTC hedge adjustments

The [sealed replay](nonpine-round103-hummingbot-hedge-5994-scaled-inventory.json) tests two starting inventory factors on three previously examined market dates. The 2× and 3× factors were set before this follow-up. Each date and inventory factor resets the portfolio independently.

The workbook scores three sets of closed futures adjustments. It retains the dates and inventory factors in separate rows. The setup order establishes the anchor and is excluded from the scored ledger along with its fee. Positive or negative funding flows are attributed to exposure that departs from the anchor. The original spot holdings and anchor position remain in place. Their P&L is outside these results.

Three other cases only initialized. They remain visible in the evidence and contribute zero closed trades. Closed drawdown is reported in USDT. An account-equity percentage is unavailable because the measurement covers only the post-anchor adjustments.

    python score_5994.py nonpine-round103-hummingbot-hedge-5994-scaled-inventory.json nonpine-round104-hummingbot-hedge-5994-modeled-close.json
