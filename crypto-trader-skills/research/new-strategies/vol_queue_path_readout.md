# Did the public mark reach the protection levels?

This supplement follows BTC, ETH, SOL and XRP in that order. Each hypothetical short entered at the displayed bid for three contracts. A stop is 1% above the assumed entry and a target is 2% below it, rounded outwards to the exchange tick. A stop excursion means a public testnet mark reached or passed the threshold within the hold. A fill requires other evidence.

| December 3 UTC | Source and quote timing | Recorded public marks | Interpretation |
|---|---|---|---|
| 06:05 | All short. Entry 06:05:38, deadline 06:15:38. Source/queue combination discovered after the outcome. | 300 marks per asset. All marks stayed between the candidate stop and target. Maximum callback interval across assets was 2.134s. The original clock range could not certify publication before callback for 262–264 marks per asset. | All four paths incomplete under the original rule. The profitable fixed endpoint is discovery only. |
| 06:20 | All short was witnessed before queue opening. Entry 06:20:33, deadline 06:30:33. All four books had reported interruptions before deadline. | Positive evidence for stop excursions on **all four** assets. Largest callback gap 17.03–17.25s, with 248–251 mark timestamps per asset outside the timing proof. | First trigger, protected exit price, basket net and actual P&L are unknown. Each side also lacked the exact ten-minute displayed exit. |
| 06:35 | Witnessed source abstained because the preceding XRP five-minute bar traded one contract, below three. Four eligible books appeared at 06:35:32, with displayed quotes available at 06:35:33 and 06:45:33. | The full recording contains 344/344/343/344 mark publications. There is no registered candidate side or protective bracket. | Same-clock all-long comparison only: −$2.570378280 after costs and −$2.9525674200 under stress. It is excluded from strategy win/loss counts. |

## 06:20 adverse excursion detail

| Contract | Displayed entry bid | Short stop | Short target | Highest published mark in hold | In-window stop-crossing publications passing causal timing |
|---|---:|---:|---:|---:|---:|
| BTCUSD | 56,576.0 | 57,141.8 | 55,444.4 | 57,444.41982852 | 9 |
| ETHUSD | 1,585.20 | 1,601.10 | 1,553.45 | 1,604.18162659 | 11 |
| SOLUSD | 68.2660 | 68.9487 | 66.9006 | 69.20528893 | 9 |
| XRPUSD | 0.8995 | 0.9085 | 0.8815 | 0.90974336 | 2 |

The counts describe repeated publications, not separate trades. No recorded mark reached a short target. The mark timestamp represents publication and does not date every input to Delta's index. A recorded callback gap describes the local observation, not the exchange's internal tick history. In this study a qualifying stop/target exit estimate would require an unambiguous first trigger, uninterrupted admissible marks throughout and sufficient executable displayed size at the one-second assumed delay. No private orders were submitted.

The original methods and threshold results are in [the protective-path protocol](vol_queue_path_protocol.md), [06:05 results](vol_queue_path_1796277900_results.json.gz) and [06:20 results](vol_queue_path_1796278800_results.json.gz). [06:35 results](vol_queue_path_1796279700_results.json.gz) and [native marks](vol_queue_path_1796279700_marks.json.gz) preserve that abstention. The owner paused the study before the 07:05 UTC slot. That registered confirmation has no observed source, entry, exit or P&L in this checkpoint.
