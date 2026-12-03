# BTC–ETH disagreement resolution did not cover four-leg costs

The preregistered continuation rule found 92 agreements with positive residual room across 1,008 clocks. Only four also cleared the original 26.7 bp cost-distance requirement. The protected production candle model priced all four with one after-cost winner. It lost **$3.51388** after base fees and execution allowance and **$5.12472** at stressed costs. No eligible native demo basket had a fully priced exit. One November demo model entered but could not resolve the XRP closing minute, so chronological native P&L is unknown.

| UTC window | Cost-qualified signals | Native priced / unresolved exits | Production priced / base wins | Production base net USD | Production stressed net USD |
|---|---:|---:|---:|---:|---:|
| July 14–20 | 1 | 0 / 0 | 1 / 0 | −0.27454 | −0.71406 |
| Nov 25–Dec 1 | 3 | 0 / 1 | 3 / 1 | −3.23934 | −4.41066 |

Before the cost-distance check, July and November each lost seven clocks to missing features. Sequencing failed at 445 and 441 clocks, and positive residual room failed at seven and nine. Each period had 44 positive residual signals below the cost threshold. The three gated demo pre-entry misses were inactive planning minutes. On identical production priced clocks the July reversal net was −$1.48354, and always-long was identical to the candidate. November reverse and always-long net were −$1.46752 and −$0.24292. November candidate chronological drawdown was $5.59699.

Without the cost-distance screen, two July and four November demo baskets had priced standalone outcomes with stressed net −$2.73849 and −$6.57252. Production priced 39 and 38 with stressed net −$50.41775 and −$48.29894. Both venues had unresolved chronological exits in both ungated periods. These separately funded opportunities do not establish a continuous equity path.

A November 27 clock at 20:35 IST overlaps the isolated Band Return #5710 winner. This rule chose the opposite direction at that exact clock. Its production short lost $5.81451 stressed and its native closed result was unavailable. Both rules used one market event. Current or historical candle range cannot verify displayed size, a short-side executable limit, queue priority or protective order acceptance. [Earlier catalogue clock join](catalogue_day_selector_readout.md)

The independent verifier reconstructed all 1,008 classifications and 1,060 priced protected leg occurrences across the candidate and matched control modes. Drawdown and P&L are model estimates. No account fill, new live registration or promotion. [Frozen test](anchor_resolution_protocol.md) · [Raw-source replay](anchor_resolution.py) · [Verifier](anchor_resolution_checks.py) · [Results](anchor_resolution_results.json.gz)
