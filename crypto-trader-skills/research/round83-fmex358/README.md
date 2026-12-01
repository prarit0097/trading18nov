# FMZ #358 FMEX trading-mining lifecycle

The dated 2019 FMZ test shows a 9,261.5 bid, a 9,263 ask, 10-contract intent on each side, both order IDs at zero, and a zero position. Controlled runs reproduce the early script exceeding its position cap and canceling a live bid after a failed replacement. The pinned 2020 and 2023 scripts are identical and stop at an undefined `calcDepth` call. The published test and source controls establish order intent and state transitions. Historical executed orders remain unverified. [Author's launch guide](https://www.fmz.com/digest-topic/4586)

The original FMEX-token mining incentive and the 2020 creditor debt-release programme involve different eligibility and settlement rules. Recomputed examples in the later guide appear in the sealed report. Both paid trading costs and same-account reward credit are missing, so the workbook records source evidence and leaves performance unmeasured. [Evidence and source references](fmz-native-round83-358-fmex-fee-reward-lifecycle.json)

Use `collect_358.py` to stage the public source materials and receipts in an isolated scratch folder. Run `node verify_358_runtime.cjs` and `python build_358_report.py` from that folder to reproduce the controls and canonical evidence. The report records hashes for the archived inputs. The runtime uses only local test data.
