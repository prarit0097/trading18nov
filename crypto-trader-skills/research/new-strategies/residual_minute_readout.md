# One-minute verification of the two March wins

Neither of the two profitable five-minute baskets reproduced as a positive basket under a one-minute check. The analysis covers all four March enrollment attempts logged by the original replay, including the two originally unresolved cases. The eight trade and mark streams for each attempt came from a separate request to Delta India's testnet candle endpoint. All times below are UTC. [Original March result](residual_newdays_readout.md) · [Public one-minute inputs](residual_minute_tape.json)

| Original five-minute result | One-minute trade-trigger net | One-minute mark-trigger net | Evidence |
|---|---:|---:|---|
| First settled basket | −$0.3943 | −$0.5250 | An XRP trade minute opened at $0.0001 after the long entry at $1.4401. The trade-trigger model incurred a gap through the stop. In the mark-trigger model SOL exited at the deadline. |
| Second settled basket | Unknown | Unknown | SOL had no positive-volume entry minute and XRP had no positive-volume deadline minute. |
| Missing XRP entry | Unknown | Unknown | XRP still lacked a positive-volume entry minute. |
| Missing XRP exit | Unknown | Unknown | XRP still lacked a positive-volume deadline minute. |

Both models require an active one-minute entry candle at the exact scheduled minute. The trade-trigger model watches each trade candle, honors adverse opening gaps and prices an ambiguous touch at the stop first. The mark-trigger variant watches each mark candle and uses the following trade minute's open after a trigger, capping favorable target improvement. Both use the original position sizes and costs. The mark variant approximates the timing of an exchange bracket. The extreme XRP price is a reported testnet candle value. Its presence does not establish queue depth or an actual fill for three contracts. The entry-minute open itself may occur later within its minute. These are conditional execution sensitivities; the original five-minute result and the private ledger are preserved. [All legs](residual_minute_results.json) · [Reconciliation](residual_minute_checks.py)

Run `python -B residual_minute.py score` and `python -B residual_minute_checks.py` from this directory. The optional `capture` command checks the public source against the sealed inputs.
