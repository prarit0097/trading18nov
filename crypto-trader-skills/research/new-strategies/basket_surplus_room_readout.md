# Does stressed cost coverage require four individually profitable legs?

Across six already-analyzed May–November 2026 blocks, 4,931 fixed ten-minute baskets had at least three contracts recorded in each of the eight traded endpoint candles. The hindsight comparison assumes the four directions are known in advance. It uses identical fee and execution assumptions for all arms, excludes funding, and makes no claim about orders filling, stop chronology, or real returns.

| Period | Priceable at 3 contracts | Best directions clear stress | One common direction clears stress | All four legs individually clear stress |
|---|---:|---:|---:|---:|
| May | 699 | 231 | 217 | 24 |
| June | 732 | 264 | 258 | 114 |
| July | 677 | 130 | 126 | 30 |
| September | 1,037 | 148 | 146 | 47 |
| October | 786 | 293 | 282 | 38 |
| November | 1,000 | 226 | 222 | 78 |
| Total | 4,931 | 1,292 | 1,251 | 331 |

Of the 1,292 potentially profitable stressed baskets, **961 (74.4%)** included at least one flat or losing leg even with optimal hindsight directions. Requiring every leg to cover its own costs screens out most of that hindsight opportunity set. Also, choosing the best common direction after the fact retained 1,251 of the 1,292 eligible baskets. No causal side selection is implied. The replay reproduced the original price availability and ordinary-cost results for the less strict positive-volume envelope in each period. The stricter envelope here still uses minute volume and cannot verify order-level liquidity.

The next experiment distinguishes economic admission at the basket level from execution and risk checks on every leg. It must prove that a contemporaneous leader predicts enough common-direction dollar surplus before placing a demo order. Portfolio, sizing, loss, quote freshness, bracket and margin requirements still apply.

[Original price movement audit](move-budget.json) · [Reproducible decomposition](basket_surplus_room.py) · [Machine-readable results](basket_surplus_room.json)
