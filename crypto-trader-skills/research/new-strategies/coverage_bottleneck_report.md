# Which coin prevented four-book coverage?

At the only R6 divergence signal in the two recorded schedules, **all four coins failed the strict timestamp check**. An exchange time ahead of the host receipt affected every leg. In the separate 100 ms clock-disagreement sensitivity, the timing of the checks also mattered. Sampling more frequently recovered brief periods of four-book coverage, but all four legs failed again at the first modeled activation. These are public observations from the Delta testnet. Order fills and net P&L remain unknown. [Per-clock evidence](coverage_bottleneck_results.json)

## Individual and simultaneous availability

The comparison uses both complete 18-decision schedules. Within each decision it checks the latest received quote at 21 offsets, from zero through two seconds in 100 ms steps. Individual availability means each coin passed at least once during that interval, possibly at different instants. Shared availability requires all four to pass at the same instant. Each cell counts decisions out of 18. [Original wait protocol](book_wait_protocol.md)

| Session, clock rule | BTC individually | ETH individually | SOL individually | XRP individually | All individually | All simultaneously |
|---|---:|---:|---:|---:|---:|---:|
| December 2, strict | 11 | 9 | 12 | 10 | 9 | 7 |
| December 2, 100 ms sensitivity | 17 | 18 | 17 | 18 | 16 | 13 |
| December 3, strict | 0 | 0 | 0 | 0 | 0 | 0 |
| December 3, 100 ms sensitivity | 6 | 7 | 6 | 7 | 2 | 2 |

On December 2, the strict four-coin wait failed solely because individually eligible times differed at 20:40 and 21:20 UTC. Across the whole December 2 schedule, dropping BTC or ETH separately from the simultaneous check would increase strict three-coin availability to 9/18. Dropping SOL or XRP separately still gives 7/18. On December 3 all 1,512 strict symbol-time checks failed. Of these, 1,506 first failed chronology and six had ambiguous local ordering. Omitting one coin rescues no strict observation in that session. These omission counts are diagnostics for the original four-coin strategy. [Full reproduction](coverage_bottleneck.py)

## What happened at the signal

On December 3 at 01:40 UTC, each of the 21 sampled instants saw a different latest quote for each symbol. Its publication was still 11.020–24.022 ms ahead of the sampled decision for BTC and SOL, and 39.983–47.972 ms ahead for ETH and XRP. All 84 publications led their own receipts by 65.656–71.739 ms. Even allowing 100 ms for the difference between clocks, the sensitivity still requires publication to have passed by decision time, so no leg passed at these offsets. [Observed timestamps](coverage_bottleneck_results.json)

A retrospective replay of the same two seconds at 1 ms steps found **0 of 2,001** simultaneous instants with strict chronology. Under the 100 ms sensitivity it found **59 of 2,001**, first at +1,244 ms and last at +1,955 ms. Individual eligibility occurred at 637 sampled instants for BTC, 233 for ETH, 635 for SOL and 587 for XRP. At activation 250 ms after the first shared instant, all four failed timestamp ordering. These counts measure sampled times in a single signal and cannot estimate the probability of executing a future trade. An independent check reproduced both results from the raw messages. [Independent verification](coverage_bottleneck_checks.py)

The next measurement should establish a timestamp bound tied to the actual publisher, while recording receipt and decision times on the same host. A future comparison can register an event-driven decision and its 250 ms activation before capture so that sampling phase can be tested without choosing a favorable offset after the fact. The measured offset currently has only a lower bound. The 100 ms sensitivity provides no basis to change the strict admission rule. [Clock calibration](time_calibration_report.md)

To reproduce, run `python -B coverage_bottleneck.py` and `python -B coverage_bottleneck_checks.py` with the original registered sources available. The first command checks the previous schedule and receipt hashes, validates native chunks, matches every prior first-shared wait and compares the full reconstruction with the published JSON. The second independently verifies the 1 ms signal replay on raw public messages.
