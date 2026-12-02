# FMZ #4547 June 1 morning continuation

The replay resumes from the 04:45 UTC state sealed in Round 116. It uses the original held-position selector, timed 15-second scans, the published three-second polling interval between scans and 40 ms of modeled routing. It checks the complete continuous AXS depth chain from 04:46 through 13:30 and independently reconciles fills and fees to a 1,000 USDT opening cash balance. Prices and costs are conditional on those replay settings.

The primary run closed 17 modeled positions through 13:30 UTC. Eight were positive after modeled fees and funding. Gross P&L was +8.792 USDT, fees 6.523628 USDT, modeled funding −0.047058474099 USDT and net P&L +2.221313525901 USDT. The signed one-minute and execution-time sampled drawdown was 22.6909094 USDT. The account was flat before the modeled KSM entry.

The AXS long held 21 units at the 08:00 funding event. The checksummed issuer rate was +0.0001. A public venue-time mark of 22.40879719 USDT provides the modeled settlement price. The exact account charge mark is unavailable.

At 12:38, the receipt-clock Last first triggered the source 50% reduction at :18.000. The venue-clock Last reached it at :12.000. The fills at the two separately modeled arrival clocks were 23.08 and 23.07 for ten units. Both clock paths closed the remaining eleven units at 23.42. The venue-Last sensitivity net was +2.121353525901 USDT. The original source's numeric truncation gives ten units from the 10.5-unit intermediate amount. [FMZ numeric API](https://www.fmz.com/bbs-topic/5447)

## Reproduction

Keep the [Round 116 inputs](../round116-4547/README.md) in their original scratch layout and place the revised scripts under round117. Run stage_axs_stop_quotes.py with a scratch folder and minute 758 to capture its native tape, or reuse the file from its verified manifest. Run verify_first_stop_axs.py with that folder, the signed AXS archive folder and a scratch output file. Run verify_4547_late_axs.py with --repo and --research-root. Run verify_axs_funded_economics.py with the repo folder, new replay JSON, round116/ghost-issuer and a scratch output path.

KSM and ENS tapes and their evidence receipts are inputs for the next part of the session. The workbook records the verified morning checkpoint. The complete June 1 session and BTC/ETH outcomes remain unscored.

## Late-session market inputs

The verified native tapes cover KSM through 15:00, ENS through 18:15 and PEOPLE through 18:30. The continued AXS tape covers 13:31 through the end of June 1, with two documented reconnects and successful native snapshot bridges around 14:01. Raw tapes remain in scratch. The copied manifests contain capture URLs and hashes and capture scripts retain provider gzip data. The subgroup verifiers require the same scratch layout used by their collectors.

At the 13:30 KSM handoff, receipt-clock top-of-book and venue-time depth report different ask prices. The venue-time depth update occurred before the modeled order arrival and reached the collector afterward. This establishes a separately testable venue-time execution scenario. The common-clock replay reported above ends before opening KSM.

## Separate KSM venue-state extension

The original 13:30 decision used a received Last at 85.63. The exact source submitted 5.7 KSM. The venue-time quote at the modeled arrival showed 7.4 at 85.76. A linked depth packet with exchange time 13:30:15.075 confirmed that ask and reached the collector at 13:30:15.0923419. The collector clock still showed 4.5 at 85.69 at the order arrival of 13:30:15.080. The extension keeps the 40 ms route and values fills on the exchange clock. Source signals still use received data. [Tardis native stream format](https://docs.tardis.dev/historical-data-details/binance-futures)

The KSM long closed, the source reversed short, and the short reduced by 2.9 KSM at the first qualifying 14:38:21 poll. The remaining 2.9 closed before the ENS handoff at 15:00. Across the modeled session prefix, 19 positions closed and nine were positive after costs. Gross P&L was +6.702 USDT, modeled fees 7.292296 USDT, funding −0.047058474099 USDT, and net −0.637354474099 USDT. The sampled drawdown remained 22.6909094 USDT. A causal venue-only route is a separate scenario from the common-clock replay, which stops before KSM.

Run verify_4547_ksm_venue.py with --repo and --research-root from the round117/ksm-replay scratch layout after staging the native KSM files. Add --ksm with the generated KSM replay JSON to the independent economics command and choose a separate output path to reconcile both clock reports and the extension.

The KSM initial validation used four sparse decisions and the later stop study added three more minutes. To recreate the initial receipt in a new scratch folder, use ksm-quote-initial-manifest.json as ksm-quote-manifest.json for verify_ksm.py. Then restore the seven-window manifest before running the stop and venue-state verifiers. If already present, reuse the saved initial validation receipt and the verified expanded manifest.
