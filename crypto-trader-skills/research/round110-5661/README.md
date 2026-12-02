# Original KuMEX trigger logic on ETHUSDTM

Five fixed first-of-month sessions between February and June 2024 produced 3,187 causal first-second observations. March provided six above-band observations and no lower breach. May and June provided 114 and eight lower breaches respectively, with no above-band observations. No same-session long entry could precede a later lower breach. Each of the six March upper-band observations passed the unchanged held-short branch into a Buy request with signed quantity -1. These are source calls and no venue order was submitted.

The inspection starts each date flat after its warmup and preserves the symbolic valve. It separately checks for earlier qualifying entries and for a second order on the exit call. The results describe only these public sessions and the original source method calls. Original settings, true API poll times, executable quotes and settled orders remain pending.

Run stage-eth5661.py against a scratch directory containing protocol.md. Run verify-eth5661.py with that scratch directory, [the earlier quote and branch verifier](../round106-5661/verify_march_5661.py) and the pinned FMZ 5661 source. The scanner checks both the raw archive and pinned source hashes. [Published strategy](https://www.fmz.com/strategy/207155) · [KuCoin futures archive](https://docs.tardis.dev/historical-data-details/kucoin-futures)
