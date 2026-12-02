# BTC and ETH stateful replay for FMZ #4426

The published BTC and ETH symbol setting ran over June 1, 2020 with the original sizing and stop rules. The model fixes two dictionary accesses, advances the order and cancel clocks by 40 ms each, and takes up to the native top-of-book size. The signed-capacity version subtracts qualifying prints before each modeled arrival. It recalculates positions before subsequent source decisions. Archived Binance captures before and after the test agree on the 0.01 USDT price tick and 0.001 BTC and ETH size step. [FMZ strategy](https://www.fmz.com/strategy/201963) · [Binance May 31 capture](https://web.archive.org/web/20200531141147id_/https://www.binance.com/en/futures)

The initial run used quotes alone and modeled 33 fills from 40 attempts. Signed prints left five BTC quantities unsupported at their displayed level. With the same source rules and the signed-capacity check integrated, the rerun made 62 attempts and modeled 33 fills. A separate verification found sufficient remaining quoted size for all of those modeled fills. It ended short 0.005 BTC and long 0.231 ETH. The source did not reach a flat portfolio. The dataset supplies model inputs and leaves actual order admissions, matches, and resting-fill settlement unresolved.

Run the following from the report folder. Use a writable scratch directory and the pinned source input directory described in the Round 74 instructions. Pass the repository root to the replay command.

    python -B stage_model4426.py SCRATCH
    python -B stage_prints4426.py SCRATCH
    python -B replay_model4426.py REPOSITORY SCRATCH ROUND74_INPUTS
    python -B audit_prints4426.py SCRATCH
    python -B replay_model4426.py REPOSITORY SCRATCH ROUND74_INPUTS --signed
    python -B audit_prints4426.py SCRATCH round130-4426-signed-replay.json

The replay streams the public quote feeds and saves only the relevant derived report. The official Binance ZIP files stay in scratch. The separate market records and native sequence receipts sit in the native subdirectory. [Round 74 inputs](../round74-hedge4426/README.md) · [Binance data archive](https://github.com/binance/binance-public-data)
