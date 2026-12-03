# Our strategies — Delta demo research ki working diary

**Maqsad:** `stratergies.xlsx` ke historical tests aur `trade1.xlsx` ke actual demo fills se teen naye trading rules banana, phir dekhna ki kya woh alag market periods mein fees, execution costs aur risk ke baad profit repeat kar sakte hain. Ab tak **0/3 strategies** ne yeh Delta demo par prove kiya hai. Market mein har private strategy ka pata lagana mumkin nahi hai. Isliye originality ka record hamare catalogue, dated rules aur implementation ke against hai.

## Is file ko kaise padhein

- **[Kaun si Excel se kya liya](#excel-aur-source-data)** mein actual source files, tabs aur assumptions hain.
- **[Faisle aur nateeje](#faisle-aur-nateeje)** mein current decisions aur unka reason hai. Iske neeche kaam ka dated record maintain hota hai.
- **[Detailed research record](#detailed-research-record)** mein original workbook analysis, campaign ki chronology aur individual research notes isi file mein padh sakte hain. Har expandable entry se original source bhi khulta hai. Purani entries us samay ki state dikhati hain. Latest verified update ko upar padhein.
- **[Implementation aur evidence index](#implementation-aur-evidence-index)** se strategy code, data, tests, schedules aur result files khulte hain. Raw prices ko P&L samajhne se pehle unka source aur execution method dekhein.

**Is waqt sabse zaroori finding.** Original demo ledger mein 65 baskets ke 209 trades ka fees aur funding ke baad kul nateeja **−$23.90** tha. Darj entry aur exit prices ko fixed rakhkar, har coin ke liye baad mein behtar long/short chunne par bhi **30/65 baskets** apni fees cover nahi kar paate. Yeh ek din ki diagnostic calculation hai. Isliye ab naye rules ko do sawalon par test karte hain: kya woh sahi direction chunte hain, aur kya us waqt price mein itna move hai ki chaaron legs ki costs cover ho sakein? [Original fills](crypto-trader-skills/research/new-strategies/fill_reference_checks_readout.md) · [Direction aur costs ka audit](crypto-trader-skills/research/new-strategies/payoff_frontier_readout.md)

## Excel aur source data

| Source | Kahan dekhein | Research mein kaise use hua |
|---|---|---|
| [stratergies.xlsx](crypto-trader-skills/outputs/01a1df70-6789-76b0-9431-f0c905a7987a/stratergies.xlsx) | **All strategies**, **Delta backtests**, **Test coverage**, **Test results**, **Popularity**, **Start here** | 6,184 catalogue entries aur 33,965 replay rows. 5,821 entries tested, 334 excluded, 17 existing reports aur 12 pending. Original 785-entry group mein 469 tested aur 304 excluded hue. Market, timeframe, size, costs, unsettled exposure aur sample size match karke shortlist banayi. |
| [trade1.xlsx](crypto-trader-skills/outputs/01a1df70-6789-76b0-9431-f0c905a7987a/trade1.xlsx) | **Trades** per-order fills aur P&L; **Reviews** ten-trade reviews; **Exit research** matched 15/30-minute estimates; **Overview** totals | 19 November 2026 IST ko 65 baskets mein 209 verified three-contract long trades. 49 wins, 160 losses, gross −$2.064, fees $21.80788456, funding −$0.02931362, net **−$23.90119818**. Isi data se fees, direction, holding time aur entry-price hypotheses nikli. |
| [strategy-research.xlsx](crypto-trader-skills/research/new-strategies/strategy-research.xlsx) | **Strategy summary**, **Window results**, **Coverage**, **Rounds 6 to 9**, **Binance proxy**, **Liquidation event clock**, **UTC and residual tests**, **December 3 research**, **Venue and signal checks**, **Costs and strategy selection**, **Signals and payoff limits**, **CPI news timing**, **Trade selection evidence**, **Entry and exit comparisons** | Naye experiments ke results aur unke denominators. Realized fills, modeled baskets, reference-price observations aur missing exits ka hisaab alag hai. |

[Workbook verification](crypto-trader-skills/research/workbook-analysis-2026-12-03.md) mein Excel snapshots ke hashes, comparable rows aur sample exclusions hain. [Catalogue handoff](crypto-trader-skills/research/strategy-backtest-handoff.md) mein purane campaign ki closing state hai. Purani `backtests/stratergies.xlsx` copy ko nayi canonical workbook ke saath double-count mat karein.

**Current rule.** Is diary mein purane quota decisions bhi hain. Naya owner-confirmed rule 15% remaining par stop karna hai; pehle rule ko hatane wali archived entry supersede ho chuki hai.

## Kaam kaise hota hai

1. Pehle workbook se ek testable idea nikala jata hai. Date, universe, bar close, entry, stop, target, maximum hold, fees, comparison aur missing-data rules scoring se pehle define karte hain. Agar same dates pehle explore hue hain to result mein woh likhte hain.
2. Delta India testnet ke trade candles, marks, books aur volume se dekhte hain ki planned order ka real chance tha ya nahi. Kuch rules Binance spot/perpetuals, Deribit volatility ya official release times ko input banate hain. Venue, frequency, clock aur contract quantities ko source ke saath record karte hain.
3. Recent four-coin studies mein aam design 3 contracts per coin, 1% stop, 2% target, 10-minute deadline, up to 5× leverage, 80% modeled cash allocation aur $136.80 illustrative test capital hai. Fee aur execution allowance aam taur par har side 5.9 aur 3 basis points; stress test mein 1.5×. Planned risk fees samet $10 per leg aur din ka $30 limit. Har study ka registered protocol authoritative hai. Ye dollar capital historical comparison ke liye hai.
4. Ek signal ke against always-long, reversed ya protocol-specific control same entry windows par check hota hai. Missing fills, incomplete exits aur unverified fees ka outcome unknown rehta hai. Ek hi basket ke chaar legs ya ek hi price path ke 600 possible exits ko independent trades nahi ginte.
5. Actual demo entry ke liye registered account-eligible rule, timely prices, displayed depth, fresh authenticated account state, margin aur risk checks chahiye. Demo P&L ko actual fills aur wallet fees/funding se reconcile karte hain. Analyst/reviewer source par independent replay karta hai. Verified result se agla experiment, rejection ya limited demo admission decide hota hai.
6. Kisi reported weekly ya five-hour quota ki remaining reading **15% ya kam** ho to goal-owned work aur new entries rokte hain, owned exposure secure karte hain, checkpoint save/push karke goal pause karte hain. Five-hour reading unavailable ho to uski limitation alag likhte hain. [Project rules](AGENTS.md)

## Faisle aur nateeje

| Research question | Verified evidence | Faisla |
|---|---|---|
| Kya sirf fees kam karne se original demo profitable tha? | 418 entry/exit fills reconcile hue. Sirf closing fee hataane par 68/209 wins aur net −$13.00. Saari commission hataane ke baad bhi funding samet −$2.09. | Higher win rate akela kaafi nahi tha. Costs aur gross directional edge dono test karte hain. |
| Kya hold 30 minutes karna better tha? | 75 common entries mein actual timed net −$12.08, modeled 15m −$14.71, modeled 30m −$14.73. 30m modeled winners 20 vs actual 15. | Matched sample ne longer hold se improvement support nahi ki. |
| Kya historical winners ko combine karne se transferable edge mila? | #3506 Bear Power + #3874 Volatility Band ki 245 primary proposals mein 25 baskets price ho sake, 2 wins aur net −$23.00; 18 aur exits unknown. | Demo mein promote nahi kiya. |
| Kya relative price move se agla direction predict hua? | 20 dates, 101 fully priced standalone baskets, 7 wins. Gross −$20.17 aur costs ke baad −$104.42; 55 aur exits missing. | Dono blocks lose hue. 98 matched opportunities mein 45 par kisi bhi direction se net profit nahi tha. |
| Entry-price check ka koi fayda dikha? | March ke 140 signals mein 94 ka entry price classify nahi hua. 24 retained aur 22 rejected mein respectively 5 aur 8 exits priced; portfolio gates ke baad sirf ek-ek poora outcome. | Entry ke waqt target tak bacha expected move dobara naapne ka prospective comparison register kiya. |
| Kya original book signals ya best exit ne kaam kiya? | 18/18 positioning decisions mein zero divergence signals/fills. Teeno depth-replenishment windows mein zero signals. Do entry windows ke 540 observable exit seconds par hindsight mein bhi best four-coin direction costs cover nahi kar saki. | Missing time aur quote-size risk alag rakha. Is sample se account profitability conclude nahi hoti. |
| Kya options volatility se kuch rare opportunities mili? | January–October ke 7,296 hourly checks mein 10 signals, paanch long/paanch short, teen dates. Delta testnet ki 24 daily aur 54 alternate queries khaali; positive control 60/60 candles. | Delta par in das signals ka win rate aur P&L unknown hai. Underlying Binance price ka comparison alag record hota hai. |

**Latest handoff, 06:19 UTC.** 06:05 ke actual demo market quotes par ek purane volatility rule ki pehle se darj direction all-short thi. Nayi entry timing ke saath modeled net +$2.12 aaya. Dono rules ko is result ko dekhkar joda tha; isliye ise discovery rakha hai. Teen forward clocks pehle se lock hue. Verified profitable demo strategies **0/3**.

## Dated work log aur handoff

- **3 December 2026, 03:55 UTC.** Historical rules, catalogue transfer, live liquidity observations aur fee accounting cross-check hue. Koi nayi verified demo fill nahi hui. Raw restricted account records local rehte hain. Neeche study-wise original calculations, code aur data references diye hain.
- **3 December, 04:00 UTC ke aas-paas.** 132 future residual clocks ke liye 04:05 UTC se 4 December 23:35 UTC tak fixed schedule hai. Original signal ke baad expected return ko actual bid/ask par recheck karna hai. Ek independent collector har scheduled clock par source abstain karne par bhi quotes lega, taaki missed opportunities aur missing books dono measure ho sakein. London 07:55–09:20 UTC aur New York 14:25–15:50 UTC positioning windows pehle se registered hain. In dono ke liye mila kar pehle wala single demo cohort budget hai.
- **Isi checkpoint par.** C: par jagah khatam thi. Project drive par Git ki ek purani temporary pack file ko checksum match karke F: par preserve kiya gaya, jisse project drive par lagbhag 302 MB available hue. Source histories aur private credentials public journal ke bahar rakhe jaate hain.
- **03:55 UTC par planned agla kaam (04:05 ka result neeche hai).** First prospective receipts check karna, option-event direction ko alternate venue par alag verify karna, aur ETH/SOL/XRP/DOGE basket par BTC spot/perpetual confirmation test karna. Har completed result, failure, source limitation aur agla decision yahin add hoga.

### 3 December 2026, 04:05 UTC · Naye verified results

- **Cross-venue direction.** Ten fixed options signals mein Binance perpetual endpoints par 15/40 individual coin directions sahi the. Basket gross 3/10 baar positive aur costs ke baad 1/10. Gross −12.3891 USDT, net −21.3400 USDT, stressed −25.8155 USDT. Ye das observations sirf teen dates se hain. Actual Delta P&L missing hai. [Inputs, costs aur matched controls](crypto-trader-skills/research/new-strategies/option_external_readout.md)
- **Chaar altcoins.** BTC spot aur BTC perpetual ki confirmed move par ETH, SOL, XRP aur DOGE ka lag test kiya. 2,016 clocks mein 71 signals hue. DOGE use karne se affordable cases 46/71 se 71/71 hue. Lekin sirf ek basket ka poora modeled exit mila (+$1.03717) aur ek exit unresolved tha. Direction/reference-price results dono blocks mein negative the. Demo admission approve nahi hua. [Rule aur result](crypto-trader-skills/research/new-strategies/alt_anchor_readout.md)
- **Live test ka pehla registered clock.** 132 mein se pehla residual decision history adhuri hone ki wajah se abstain hua. Independent control ki entry mein ETH/SOL/XRP ki quotes usable thin, BTC ki nahi. Chaar-coin entry aur net P&L unknown. Bachi hui 131 decisions scheduled hain. Verifier fake ten-minute pairs, badli hui receipts aur galat schedule reject karta hai; 13 tests pass hue. [Residual comparison](crypto-trader-skills/research/new-strategies/repricing_forward_results.json) · [Unconditional control](crypto-trader-skills/research/new-strategies/abstention_results.json) · [Verification](crypto-trader-skills/research/new-strategies/abstention_verified.py)
- **File maintenance.** Har research checkpoint mein pehle yahan short decision aur uske sources add karne hain. Phir public evidence stage karke [journal updater](crypto-trader-skills/research/new-strategies/update_strategy_record.py) chalana hai aur `--check` se verify karna hai. Yeh neeche ke original notes aur file index refresh karta hai aur upar ki dated diary preserve karta hai. Raw private account records aur secrets local rahenge.

### 3 December, 04:10 UTC · Registered comparisons

The demo ledger's 65 original baskets are the fixed sample for a buyer-support filter using Binance taker turnover and preceding returns. The result will report actual net after fees and a separate ten-day Delta demo replay. Three existing candidates are also being retested using public production prices to investigate missing or unrepresentative demo candle prices: the 71 BTC-confirmed alt baskets, 266 July/August positioning signals and 140 March entry-repricing signals. All comparisons retain their original decision timestamps. Only public prices are read from production. [Buyer support](crypto-trader-skills/research/new-strategies/buyer_support_protocol.md) · [Alt basket](crypto-trader-skills/research/new-strategies/alt_public_protocol.md) · [March comparison](crypto-trader-skills/research/new-strategies/repricing_public_protocol.md)

### 3 December 2026, 04:24 UTC · Excel se nikle ideas ka independent replay

| Kya test kiya | Kya mila | Agla faisla |
|---|---|---|
| [trade1.xlsx ka buyer-support filter](crypto-trader-skills/research/new-strategies/buyer_support_readout.md) | 65 actual demo baskets mein se filter ne 7 chune. 3 profitable, gross −$1.27050, fees $1.8400324, net −$3.1105324. Signals mein use hui candle exchange order se kam se kam 62.85 seconds pehle close hui thi. Baad ke 720 historical clocks par 52 signals, sirf 5 priceable exits, 3 wins, net +$4.1480. Sabse achha modeled outcome hataane par −$1.1743. | 5 observable exits ki win rate ko sabhi 52 par lagu nahi kar sakte. [Verification and coverage](crypto-trader-skills/research/new-strategies/buyer_support_checks_readout.md) |
| [Positioning](crypto-trader-skills/research/new-strategies/positioning_public_readout.md) aur [alt basket](crypto-trader-skills/research/new-strategies/alt_public_readout.md) | Delta India production ke public prices par 266 purane positioning signals replay hue. July 2/23 wins, net −$18.92; August 4/12, net −$1.08. August ke wahi 7 priceable demo cases production par +$5.23 the, lekin 5 aur observable cases include karne se total loss tha. Alt basket ke 71 signals mein 42 complete, 10 wins, gross +$1.56, net −$22.98. | Adhure demo price records se winners select ho sakte hain. Public market ka result historical simulation hai. |
| [March entry repricing](crypto-trader-skills/research/new-strategies/repricing_public_readout.md) | 140 original forecasts ke public replay mein recalibrated target ne kisi eligible entry ko reject nahi kiya. 135 individually priceable baskets mein 9 wins, net −$114.38. Purane retained sample ke wahi 5 clocks public prices par 1 win, net −$4.19. | Actual entry par bache hue move aur total costs ka forward comparison registered rules par hi chalega. |
| [Peer-dip limit order](crypto-trader-skills/research/new-strategies/peer_public_readout.md) | 119 inferred demo entries ka net +$7.41 tha. Entry-minute open se modeled bid tak $255.54 ka price benefit tha, uske baad gross move −$223.72. Production mein relative bid cross karne wale 79 mein 9 modeled wins aur net −$22.63; teenon blocks negative. | Candle ka bid cross karna actual fill ka saboot nahi hai. |
| [Coinbase USD aur Binance USDT](crypto-trader-skills/research/new-strategies/dual_usd_checks_readout.md) | 1,440 decisions, 8 proposals. Saat mein recent Delta trade candle missing thi; aathven mein BTC target cross kar chuka tha. Model entries 0. Mark-price comparison par 0/8 wins, −$8.68; reverse aur always-long bhi dono blocks mein aggregate negative the. | Tradable win rate unknown. Actual USDT/USD conversion aur individual veto reasons audit mein hain. |
| [Funding](crypto-trader-skills/research/new-strategies/carry_window_readout.md) aur [passive quotes](crypto-trader-skills/research/new-strategies/passive_room_checks_readout.md) | Teen mahino ke 2,160 hourly screens mein favorable directions pehle se maloom maan kar bhi maximum funding modeled costs ka 11.05% tha. Dec 3 ke 811 relaxed-timing seconds mein ek second par spread minus commission +$0.08836 tha. Execution allowance ke baad wahi −$0.00094. | Funding-only ya chaar-coin passive pilot ko in samples se support nahi mila. |
| [Live residual decisions](crypto-trader-skills/research/new-strategies/repricing_forward_results.json) aur [independent quotes](crypto-trader-skills/research/new-strategies/abstention_results.json) | 04:05 par history adhuri aur 04:20 par expected move costs se kam. 2/132 decisions, zero signals. Dono entries mein chaaron quotes nahi mili. Pehla exit incomplete tha aur doosre ka deadline 04:30 UTC tha. | Publisher ab cutoff par file aur observation dono ka time check karta hai. Disk-write time aur receipt time mein 3.4 ms difference ki wajah se valid data reject hone ki bug fix hui. 14 tests pass. |

[Research Excel](crypto-trader-skills/research/new-strategies/strategy-research.xlsx) mein nauva tab **Venue and signal checks** add hua. Usme 39 research rows aur 305 numeric fields verify hue. Pehle aath tabs ki XML byte-for-byte match hui. Yeh checkpoint naye account fills report nahi karta. Teenon requested strategies ki demo qualification abhi pending hai. Agle registered London aur New York decision windows UTC 07:55–09:20 aur 14:25–15:50 hain.

### 3 December 2026, 04:40 UTC · Actual fills, market direction aur signal quality

- **Actual demo loss kis hissa se aaya?** [trade1.xlsx ke 209 trades](crypto-trader-skills/research/new-strategies/fill_reference_readout.md) ke unhi entry/exit moments par spot movement +$0.50834, mark-minus-spot change −$0.11744, actual entries aur exits ka mark se fark −$2.45490, fees $21.80788 aur funding −$0.02931 tha. Kul net −$23.90120. 418 fills aur 632 wallet postings independently match hue. 139 entries mein pehle ka bid/ask mila; order-book size save nahi thi. Pichhle settled trade ke hisaab se 13 baskets select hue: 4 profitable, net −$4.30023. [Independent fill aur quote comparison](crypto-trader-skills/research/new-strategies/fill_reference_checks_readout.md)
- **Historical winners kitne credible hain?** Comparable 384 catalogue strategies ne BTC aur ETH par wahi 42 calendar dates use ki. Do strategies chaaron market-period combinations mein costs ke baad positive thi; dono mein kuch positions unsettled thin. Sab positions settled hone ki condition par 0/384 repeat positives. 768 pooled rows bhi unhi asset results ko dobara dikhati hain. [Excel selection audit](crypto-trader-skills/research/new-strategies/catalogue_uncertainty_readout.md)
- **Market kaafi move kab karta hai?** 2,160 July/August market clocks mein past movements se banaye gate ne kuch opportunities pehchaani. July mein future direction pehle se maloom maan kar bhi sirf 57/148 selected vs 125/896 declined, August mein 225/428 vs 132/634 clocks costs cover karte. Pichhli movement ko follow karne par selected clocks mein July −$131.91 aur August −$326.43. Directional edge establish nahi hua. Agle 129 pehle se scheduled demo decision times ke liye isi gate ka [prospective bid/ask comparison](crypto-trader-skills/research/new-strategies/vol_forward_protocol.md) 05:05 UTC se register hua. [Historical results](crypto-trader-skills/research/new-strategies/vol_budget_readout.md)
- **Chaar coins ke common shock ke baad** strong closes long aur weak closes short kiye. 45/1,440 signals bane. Production candles par 3/44 profitable, net −$35.86; testnet ke saaton measurable baskets negative. [Rule, comparison aur account drawdown](crypto-trader-skills/research/new-strategies/shock_recovery_readout.md)
- **Bade aur chhote BTC prints ki opposite buying/selling.** 20 din ke 42,425,710 Binance aggregate records independently replay hue. Sirf 9/1,440 clocks par dono groups consistently opposite the aur price ne bade prints ko confirm kiya. Production par 1/8 profitable, net −$7.63; ek aur exit unknown. Demo ke ek modeled basket ka net +$0.11734, stressed −$0.29649. [Sources, original ZIP hashes aur outcomes](crypto-trader-skills/research/new-strategies/btc_print_readout.md)
- **Live observation.** 04:35 UTC tak 3/132 residual decisions par signal nahi aaya. Teeno independent quote entries mein chaar coins saath eligible nahi the. 04:20 wale clock ka exit packet 3.33 seconds baad mila, jab deadline 3 seconds thi. 04:35 wale clock ka exit 04:45:30 UTC par due hai. Koi actual order nahi laga. [Signals](crypto-trader-skills/research/new-strategies/repricing_forward_results.json) · [Timing and depth](crypto-trader-skills/research/new-strategies/abstention_results.json)
- **Excel aur agla kaam.** [Research workbook](crypto-trader-skills/research/new-strategies/strategy-research.xlsx) ke dasven tab **Costs and strategy selection** mein paanch studies ke results hain. Pehle nau tabs ki XML byte-for-byte match hui, 7,474 existing cells aur 150 naye result cells verify hue. 2025 ki do fixed date ranges par sirf data coverage check karna aur euro/tokenized-gold USD impulse ko independent research input ke roop mein test karna register hua. [Coverage protocol](crypto-trader-skills/research/new-strategies/holdout_calendar_protocol.md) · [Dollar-reference protocol](crypto-trader-skills/research/new-strategies/dollar_anchor_protocol.md)

### 3 December 2026, 04:51 UTC · Kya direction ya zyada virtual balance se nateeja badla?

| Sawal | Evidence aur decision |
|---|---|
| Agar direction har baar pehle se maloom hoti? | Original 65 baskets ke wahi fills aur actual fees rakhkar, ek hi common side ke saath maximum 32/65 winners aur har coin ki alag perfect side se 35/65 winners ho sakte the. 30 baskets mein koi combination bhi costs cover nahi karta. Wahi BTC/ETH/SOL/XRP wale 31 baskets mein aur bhi kam, 14/31 aur 16/31. Sirf direction badalne ke saath har clock lena repeatable profit ka saboot nahi deta. [Actual workbook aur fill reconciliation](crypto-trader-skills/research/new-strategies/payoff_frontier_readout.md) |
| Kya naye directions, hamesha-long ki tulna mein zyada jeete? | Same 45 production signal times par shock-recovery ko 3 known wins aur always-long ko 9. Ek missing exit ke dono possible outcomes maan kar bhi candidate 5–7 wins peeche. Inhi 44 measurable pairs mein candidate ka dollar loss lagbhag $2.01 kam tha. BTC print rule ke 9 demo offers par dono ke ek-ek win, baaki 8 ne entry nahi li. [Independently risk-checked paired offers](crypto-trader-skills/research/new-strategies/offer_comparison_readout.md) |
| Kya dollar ki direction se crypto trade mila? | Euro aur tokenized gold ke USD prices 135 weekday clocks par compare hue. Ek hi signal tha. Us short basket ne production model par −$3.08 kiya. Usi clock par long +$1.46 tha. Demo pehle ke trade volume ki kami se entry nahi le saka. [Sources aur controls](crypto-trader-skills/research/new-strategies/dollar_anchor_readout.md) |
| 2025 ka data kitna usable hai? | Dono pehle se fixed 15-day blocks mein 480 requests verify hui. September mein 973/1,080 aur November mein 980/1,080 production clocks par poora history aur path mila. Testnet ki 240 requests successful par khaali thin. 2025 test 2026 ke ledger se seekhe rule ka purane bazaar mein check hai, prospective account validation nahi. [Date aur venue inventory](crypto-trader-skills/research/new-strategies/holdout_calendar_readout.md) |
| Quarterly futures aur perpetual ke price difference se naya signal? | Chaar windows ke 3,600 clocks par 521 signals. 2026 production mein complete independent baskets 38/204 wins, gross −$41.10 aur net −$209.66. Demo candles par 9/28, net −$33.23; dono simulated account paths missing exits se suspend hue. 2025 ke 298 signals par original virtual capital se combined margin available nahi tha. [Frozen rules aur audit](crypto-trader-skills/research/new-strategies/calendar_impulse_readout.md) |
| Margin milne par kya wahi rule profitable hua? | Sirf research capital $136.80 se $1,000 rakhne par 2025 production mein 295 naye baskets measurable hue, 63 profitable. Inka gross +$18.01 aur fees/drag ke baad −$505.42. Wahi 3 contracts, leverage, $10/$30 risk aur fee model rakhe. Demo account par paisa ya leverage badalne ki zarurat is test se establish nahi hui. [Cash sensitivity aur audit](crypto-trader-skills/research/new-strategies/calendar_cash_readout.md) |

**Live state.** Teeno elapsed residual clocks par signal nahi aaya. 04:35 clock ka exit ab aa gaya: koi bhi coin us waqt valid quote conditions pass nahi kar saka. Native volatility transfer ki 129-clock registration aur 8 verification tests poore hue, pehla future comparison 05:05 UTC (10:35 IST) hai. Delta India testnet par authenticated check mein us waqt zero margined positions aur zero open/pending orders the. London aur New York observer sirf public receipts save karta hai. Pehla time-eligible London slot 08:05 UTC (13:35 IST) aur New York slot 14:25 UTC (19:55 IST) hai; actual trade ke liye original 60-second window ke andar signal, book, account aur risk checks chahiye. 40 controller aur recovery tests pass hue. [Quote coverage](crypto-trader-skills/research/new-strategies/abstention_results.json) · [129-clock study](crypto-trader-skills/research/new-strategies/vol_forward_readout.md) · [Account execution handoff](crypto-trader-skills/research/new-strategies/positioning_session_handoff.md)

### 3 December 2026, 04:55 UTC · Shared missing exit ka audit aur R6 improvement test

- Shock-recovery rule ke ek missing production exit mein dono policies ka XRP leg poori tarah identical tha. Same modeled fill maan kar woh relative return mein cancel hota hai. Isliye 45 offers mein candidate ke **5–6 fewer winners** the aur dollar result always-long se **$3.67685 behtar** tha. Absolute P&L ab bhi unknown hai; individual missing exits ko independent rakhne par purana 5–7 range valid hai. [Matched-leg audit](crypto-trader-skills/research/new-strategies/offer_comparison_checks_readout.md)
- Existing positioning signal ko volatility filter ke saath jodkar sabhi 266 original clocks par dobara test kiya. 262 signals pass ho gaye. July production net −$18.92 se −$19.30 ho gaya, August −$1.08 raha. Demo par dono blocks mein wahi 13 aur 7 settlements aur unresolved exits rahe. Filter se actual demo admission rule badalne ka evidence nahi mila. [Same signals, independently funded portfolios](crypto-trader-skills/research/new-strategies/positioning_vol_readout.md)
- Naye Excel tab **Signals and payoff limits** ke 34 rows, 216 numeric entries aur 7 source links verify hue; purane das tabs ki XML byte-for-byte match hui. 2025 cash comparison mein original 298 production vetoes 5× par combined margin ki wajah se the. Zyada simulated margin par milne wale additional outcomes ko separately compare kiya. [Research workbook](crypto-trader-skills/research/new-strategies/strategy-research.xlsx) · [Margin audit](crypto-trader-skills/research/new-strategies/calendar_cash_checks_results.json)
- Next news rule headline aur core CPI ke first published month-on-month changes se direction nikaalta hai. One-minute aur five-minute delays, ek hafte pehle ka same-time control, dono venues aur missing-data handling price outcomes se pehle freeze kiye. Original bulletin ki release time aur real-time delivery alag cheezein hain. [Test design](crypto-trader-skills/research/new-strategies/inflation_execution_protocol.md)

### 3 December 2026, 05:02 UTC · Official CPI release ka signal

- BLS ke 22 releases se pehli baar published headline aur core monthly CPI nikale. Pichhle mahine ki original reading se dono badhein to chaaron coins short, dono ghatein to long. Is rule ne 6 long aur 5 short diye. Baaki 9 baar tie/disagreement tha aur 2 baar pichhla ya current data adhura tha. [Dates, inputs aur rule](crypto-trader-skills/research/new-strategies/inflation_vintage.md)
- Original $136.80 model mein release ke ek minute baad 2025 ke saaton production proposals portfolio planning mein ruke. 2026 mein production ke 4 mein se 3 baskets price hue: 0 winners, gross +$0.5214, fees $1.63953, estimated execution cost $0.83366, net **−$1.95179**. Inhi teen release dates ke seven-day controls ka net −$3.95824 tha. Event dates par relative improvement ke bawajood teenon trades loss mein the. Testnet par original cash ke saath koi basket settle nahi hua, isliye demo win rate unknown hai. [Timing, venue, larger-cash sensitivity aur verification](crypto-trader-skills/research/new-strategies/inflation_execution_readout.md)
- 704 cached market responses, 7,598 candles, 16 comparisons aur 336 modeled leg reconstructions independently verify hue. Yeh simulation tha. Is rule ko demo order ki permission nahi mili. [Calculation](crypto-trader-skills/research/new-strategies/inflation_execution.py) · [Independent checks](crypto-trader-skills/research/new-strategies/inflation_execution_checks.py)
- **Kya news 5 seconds mein milne se nateeja badalta?** Wahi 11 events aur fixed 5, 30, 60 second delays check kiye. BTC/ETH ki sabhi 44 historical requests khaali thin. Dono venues ne SOL/XRP aur chaaron mark symbols ka five-second interval reject kiya. Ek doosri fixed date par BTC/ETH ki 531 candles mili. Isliye historical events par tez entry ka gross ya net faayda unknown hai. 84 asli API responses aur timing/cost checks verify hue. [Evidence aur limits](crypto-trader-skills/research/new-strategies/inflation_latency_readout.md)

- **Excel aur reproducibility.** Research workbook ke naye **CPI news timing** tab mein 45 evidence rows hain. Sabhi 11 purane sheets ke XML byte-for-byte match hue. Is tab ki seema minute-level test hai; five-second availability ka result upar linked hai. Dono official vintage JSON files ki line endings fix ki gayin taaki Windows checkout par bhi unke source hashes reproduce ho sakein.

### 3 December 2026, 05:05 UTC · Pehla forward volatility observation

05:05 UTC (10:35 IST) par history mein trade volume kam tha. Native volatility rule ka pehla 1/129 observation unknown raha. 05:05:30 ke entry check mein chaaron mein se sirf XRPUSD ka order book usable tha. Original residual rule ke pehle 4/132 decisions par koi signal nahi. Us waqt 128 clocks future the aur is observation ka exit 05:15:30 UTC par due tha. Koi order ya verified P&L record nahi hua. Teeno published snapshots offline independently replay hue. [Residual](crypto-trader-skills/research/new-strategies/repricing_forward_results.json) · [Entry/exit coverage](crypto-trader-skills/research/new-strategies/abstention_results.json) · [Volatility](crypto-trader-skills/research/new-strategies/vol_forward_results.json)

### 3 December 2026, 05:16 UTC · Profit ki probability ka progress

- **Goal ka denominator.** Teen alag strategies ke liye repeatable after-cost Delta demo performance chahiye. Verified numerator abhi zero hai. Research mein kitne tests hue ya market kitni baar move hua, inhe goal completion mein count nahi karte.
- **Trend ko follow karna.** Jab chaaron coins ki directions do lagataar ten-minute intervals mein same rahin aur dono moves estimated fees cover kar gaye, 2,160 clocks mein 89 signals bane. July mein chronological production model ne 5/21 jeete aur −$20.75 hua. August mein 4/10, +$4.29 tha, par 1.5× costs par −$0.34. Dono demo replays ek unknown exit ke baad suspend hue. [Protocol, costs aur controls](crypto-trader-skills/research/new-strategies/trend_room_readout.md)
- **Teen peers ke khilaaf sabse bada dollar leg.** July/August mein 2,160 clocks par saat August signals. Un sab par production margin budget se kam tha; bas reference price dekhne par 0/7 winners, −$17.39. November ke do alag blocks mein 1,440 clocks par ek signal. SOL sahi direction mein gaya, lekin poore production basket ka net −$0.83953 tha. Demo par SOL ke entry minute mein zero traded contracts the. [Pehla audit](crypto-trader-skills/research/new-strategies/breadth_gap_checks_readout.md) · [Baad ki dates](crypto-trader-skills/research/new-strategies/breadth_transfer_readout.md)
- **Learning using only data saved before entry.** Original ledger ke 55 historical Excel versions se 65 baskets mein se 24 ko entry se pehle score kar sake. Behtar maane gaye 11 mein se 3 aur baaki 13 mein se 3 mein direction sahi chunne par fees cover ho sakti thi. Farq +4.2 percentage points tha, uska 95% interval −30.0 se +37.1 points. Selected actual long trades ka loss $2.89 tha; same planned risk benchmark ka loss $3.47. [Source commits, timing, uncertainty aur comparison](crypto-trader-skills/research/new-strategies/frontier_predict_readout.md)
- **Live execution.** Chaaron completed clock pairs ki 8 quote observations mein wahi exact quotes instantaneous feed par bhi ek saath fresh nahi hote. 05:15 UTC ke authenticated demo check mein zero open orders aur positions thin. Public observer future London aur New York windows record karta hai; private controller ko fresh eligible minute ke andar alag se invoke karna padta hai. [Quote timing](crypto-trader-skills/research/new-strategies/book_clock_room.md) · [Operability check](crypto-trader-skills/research/new-strategies/r6_operability_check.md)

- **R6 session history.** 19 November se 2 December tak pehle se chune 14 din aur dono windows ke 504 clocks par original rule replay kiya. 14 London aur 48 New York signals aaye. Kam se kam ek signal London mein 4/14 din aur New York mein 11/14 din mila. Native minute data se 62 hypothetical baskets mein 14 exits price hue, 4 winners, in 14 ka net −$12.42. Nau additional entries ke exits unknown the. Yeh 78.6% New York figure session mein signal milne ki historical frequency hai; trade ki win probability unknown hai. [Daily breakdown, source fallback aur risk outcomes](crypto-trader-skills/research/new-strategies/r6_clock_history_readout.md)

- R6 ke independent check ne 504 clocks, 28 sessions aur 14 settled baskets ki fees aur risk arithmetic reproduce ki. Thirteen din ke liye 104 official ZIPs verify hue; 2 December ke chaar symbols ki input rows official REST se reconstruct hui. Us din ko hatane par London 4/13 aur New York 10/13 din signal mila. [Independent audit](crypto-trader-skills/research/new-strategies/r6_clock_history_checks.py)

- [Research workbook](crypto-trader-skills/research/new-strategies/strategy-research.xlsx) ke **Trade selection evidence** tab mein 33 evidence rows aur 7 source links hain. Pehle 12 tabs ke worksheet files byte-for-byte verify hue. Is tab mein dono R6 session frequencies, unknown exits aur actual collector timing bhi hain.

### 3 December 2026, 05:35 UTC · Fees, missing exits aur feed clock

- **Purane R6 signals ka doosra venue.** Delta India ki public production candles mein pehle se fixed sabhi 62 baskets price hue. 21/62 jeete, gross +$8.1141, modeled fees $32.4798 aur execution drag $16.5152 ke baad **−$40.8809**. Ek position wale chronological model mein 37 baskets, 13 winners aur −$23.1609 net tha. 14 comparable demo/production clocks par nateeje −$12.42 aur −$11.36 the. [Full comparison](crypto-trader-skills/research/new-strategies/r6_session_transport_readout.md)
- **Kya nau missing exits verify hue?** 10 legs mein 3 SOL aur 7 XRP ke exits par teen contracts ki price verify nahi hui. Sirf ek SOL contract $69.461 par dikha. In 9 baskets ki 26 baaki legs ke available prices se koi complete P&L establish nahi hua. Sabhi 23 model-admitted baskets mein hindsight winning fraction ka possible range **4/23 se 13/23**, ya 17.4%–56.5%, hai. [Exchange evidence](crypto-trader-skills/research/new-strategies/r6_exit_trace_readout.md)
- **Ek mauka mile to?** Har din ke pehle public signal ko bina future data ke chuna: 12 offers mein 10 activity/volume par ruke, ek known +$0.50 aur ek unknown exit. Sirf prior data se eligible pehla offer lene par 3 known settlements (2 winners, +$0.39) aur 2 unknown the. Dono policies ka poore 14 din mein sabse pehla selected offer 19 November ka unknown exit tha. [Selection aur bounds](crypto-trader-skills/research/new-strategies/r6_first_offer_readout.md)
- **Do entry rules.** Positioning signal par price pullback ke baad 328 mein se 43 offers select hue. July production net −$0.54, August +$6.53 (sirf do priced), November −$4.25. Workbook strategy #1829 ke actual ETH entry conditions se 123 later signals aaye. Pichhle alag dinon mein fees cover karne ki shart ne sabko reject kiya. Unfiltered 112 priced production baskets ka known net −$90.22 tha, aur 3 exits unknown. [Pullback](crypto-trader-skills/research/new-strategies/position_pullback_readout.md) · [Workbook se derived rule](crypto-trader-skills/research/new-strategies/renewal_pattern_readout.md)
- **Live clock ki asli dikkat.** Host time ke muqabale do NTP providers ka common interval +198.19 se +248.68 ms tha. Windows ka time service check ke waqt band tha. Ek alag 80-second recording ko contemporaneous measurements se bracket kiya: unadjusted timing par zero aur measured interval ke sab offsets par **41/70 four-coin snapshots** usable the. 29 clocks phir bhi required conditions fail hue. Isse purane timestamps, pilot orders ya closed P&L revise nahi kiye. [Host comparison](crypto-trader-skills/research/new-strategies/observer_clock_readout.md) · [Native capture](crypto-trader-skills/research/new-strategies/aligned_books_readout.md)
- **Agla fixed test.** 05:35 UTC clock ke liye alag read-only public recorder set hua. 05:35:30 aur 05:45:30 ki quotes test hongi; decision ke baad milne wala calibration result us decision ko qualify nahi kar sakta. Is checkpoint tak 6/132 original residual clocks elapsed the: 5 no signal aur 1 unavailable decision. [Registered pair](crypto-trader-skills/research/new-strategies/aligned_pair_protocol.md) · [Original observations](crypto-trader-skills/research/new-strategies/repricing_forward_results.json)

### 3 December 2026, 05:43 UTC · Win rate aur actual dollar result ki tulna

- **Kitni fees R6 afford kar sakta tha?** 62 production simulations ke entry+exit turnover $55,050.52 par gross profit $8.1141 tha. Kul P&L ko zero par lane ki maximum cost **1.4739 bp per side** thi. Inhi prices par aadhe se zyada baskets jeetne ke liye cost **0.5751 bp se kam** chahiye thi. 8.9 bp par $40.88 loss aur hypothetical 2.36 bp par bhi $4.88 loss tha. Yeh fixed-price comparison hai. [Cost thresholds](crypto-trader-skills/research/new-strategies/r6_cost_hurdle_readout.md)
- **Pehle profit book karne ka exit.** Same 62 entries par one-minute-delay portfolio exit ne winners 21 se 24 kar diye. Saath hi loss $40.88 se **$42.11** ho gaya. Sequential account ka loss $23.16 se $24.19 hua. Demo ke dono methods ke same 12 priced clocks par 3–3 winners mile. Applied rule promotion ke layak nahi. [Exit timing aur controls](crypto-trader-skills/research/new-strategies/r6_exit_lock_readout.md)
- **Options se direction.** Deribit BTC aur ETH historical options ki 10,958 trades mein se 2,334 ne eligibility clear ki. 40 scheduled clocks par 6 signals. Production mein pehle period ke 5 mein 1 winner aur net −$5.17; doosre ka ek winner +$1.31. Native testnet par 2 hi baskets price hue aur dono profitable the. In 2 modeled results se profitable skill prove nahi hui. [Original data aur replay](crypto-trader-skills/research/new-strategies/option_flow_readout.md)
- **05:35 data failure.** BTC mark ki request par HTTP 502 mila. Baaki saaton original series positive coverage ke saath mili. Baad mein wahi official route se poori series mili, lekin 209.72 seconds deadline ke baad. Replay mein signal fees ke hurdle se neeche tha. Us waqt ka decision unavailable hi hai. [Original receipt aur later check](crypto-trader-skills/research/new-strategies/residual_gap_readout.md)
- **Reproduction aur workbook.** Verified public inputs use karne wali teen files ke line endings Git mein fix kiye; Windows aur doosre checkouts mein recorded byte hashes preserve honge. Research workbook ki 14th sheet mein original 13 sheets preserve karke R6 ke scenario costs aur entry/exit comparisons save kiye gaye.

### 3 December 2026, 05:46 UTC · Entry aur exit ka poora 10-minute test

Public feed ne ek connection mein 29,107 records capture kiye. 05:35:30 UTC entry par ETH ka market update 4.030264 seconds purana tha; 05:45:30 exit par 3.898156 seconds. Dono jagah BTC, SOL aur XRP ne freshness check pass kiya. ETH ke liye limit 3 seconds thi. Independent replay ne dono exact times par book sequence, prices aur rejection ka reason verify kiya. Original decision mein BTC mark service ka error tha. Isliye actual signal, P&L aur win-rate ka koi naya observation add nahi hua. Quoted 41/70 purane test ki coverage hai, ye trade wins nahi hain. [Protocol](crypto-trader-skills/research/new-strategies/aligned_pair_protocol.md) · [Evidence](crypto-trader-skills/research/new-strategies/aligned_pair_evidence.json.gz) · [Results](crypto-trader-skills/research/new-strategies/aligned_pair_results.json) · [Independent check](crypto-trader-skills/research/new-strategies/aligned_pair_checks.py)

Original forward schedule par 6/132 decisions elapsed hain. 5 par signal nahi bana aur ek ka data incomplete tha. Independent four-book snapshot schedule ke sabhi 6 entries incomplete the; 5 exits incomplete aur 1 late tha. Agla scheduled residual observation 06:05 UTC hai; R6 ka agla London decision 08:05 UTC hai. Demo results mein sirf exchange-verified fills count honge. [Forward observations](crypto-trader-skills/research/new-strategies/repricing_forward_results.json) · [Session handoff](crypto-trader-skills/research/new-strategies/positioning_session_handoff.md)

Workbook ki 14th sheet **Entry and exit comparisons** mein options, R6 aur dono forward endpoints ki results save hain. Pehli 13 worksheets ka XML byte-for-byte same tha. Sheet 14 ki pehle se saved 562 values, styles aur links bhi preserve hue. [Workbook](crypto-trader-skills/research/new-strategies/strategy-research.xlsx)

### 3 December 2026, 05:57 UTC · New directions and execution

- **Spot jump fade.** 336 hourly decisions, 19 high-volume jumps aur 3 reversal signals. In teenon ke liye takriban $120.41–$130.26 production collateral chahiye tha, jabki modeled margin budget $109.44 tha. Demo mein ek margin veto aur do cases mein SOL ya XRP ka pichhla trade minute inactive tha. Zero priced baskets; September ka positive aur October ka negative mark-only result simulated trade ki kamai nahi hai. [Har timestamp, source aur controls](crypto-trader-skills/research/new-strategies/jump_recovery_readout.md)
- **Weakest coin ko short karna.** Ledger ke 93 attempts mein 34 complete four-coin fills aur 33 complete ranks mile. Sabhi compared directions ke risk checks pass karne wale saat mein 0/7 aur modeled −$4.36 versus actual longs 2/7 aur −$2.76. Agle das din ke native testnet replay mein 52 comparable baskets par candidate −$74.73 (8 wins), original long rule −$48.34 (11 wins). Do sequential accounts ke admitted exits unknown the. Same-price hypothetical inversion ko exchange fill count nahi kiya. [Matched evidence aur verification](crypto-trader-skills/research/new-strategies/ledger_polarity_readout.md)
- **Kya do second rukna kaafi hai?** 05:35:32 UTC mein chaaron market books eligible hue. 05:35:33 par chaaron mein entry nahi milti, bhale hi 600 seconds baad chaaron exit quotes eligible the. 06:05 aur 06:20 ke alag, pehle se registered public recordings ab is rule ka forward test karenge. Pichhle capture ka development result alag hai. [Readout](crypto-trader-skills/research/new-strategies/quote_queue_readout.md) · [Frozen protocol](crypto-trader-skills/research/new-strategies/quote_queue_protocol.md)
- **Account check.** Read-only India testnet check par zero open orders aur zero positions thin. Raw account records private hain. Weekly reserve check par 42% baaki tha; separate five-hour figure uplabdh nahi tha.

### 3 December 2026, 06:09 UTC · Seasonal screen, learned forecast, Treasury demand and executable prices

- **Seasonal selection.** July, August aur November ke 30 later days mein 2,160 slots aur 36 residual signals. Filter ne sirf November ke do signals rakhe. Demo mein zero closed baskets. Production proxy par 1/2 profitable, total +$0.06588 aur increased costs par −$0.73518. July ke 10 selected clocks mein 3 par movement stressed costs cover kar sakti thi; us waqt selected directional opportunity ek bhi nahi thi. [November](crypto-trader-skills/research/new-strategies/seasonal_room_readout.md) · [July–August](crypto-trader-skills/research/new-strategies/seasonal_room_transfer_readout.md)
- **Historical forecast.** August ke 15 din ke 522 observations par fit kiya. October aur November ke 2,160 clocks par 1,690 usable predictions, sirf 3 projected gains stress-cost hurdle se bade, teeno all-long. Do October proposals ke liye collateral kam tha. Ek November protected basket ne base par −$1.63334 aur stress par −$2.10801 diya. Independent fit aur per-leg check pass. [Ridge forecast](crypto-trader-skills/research/new-strategies/ridge_forecast_readout.md)
- **Treasury auctions.** 45 official US note auction documents aur 42 eligible NYSE opens ki reconstruction mein chaar direction signals. Standalone production mein 0/4 wins. July −$1.01 aur November −$11.79; November ke running account ka loss −$8.34. Demo mein do priceable baskets aur dono loss. [Dates, controls and sources](crypto-trader-skills/research/new-strategies/treasury_demand_readout.md)
- **Actual book timing.** 05:35 development capture ke 16 aas-paas seconds mein do poore projected entry/exit pairs. Un dono ka best hindsight sign all-short tha. Sabse accha net +$1.10670 aur stress par +$0.72256. In overlapping seconds mein ek bhi causal strategy direction nahi bani. 06:04 ke teen read-only current-broker samples mein ek saath chaar fresh markets nahi mile. [Market opportunities](crypto-trader-skills/research/new-strategies/quote_opportunity_readout.md) · [Current broker path](crypto-trader-skills/research/new-strategies/r6_quote_latency_readout.md)
- **Forward 06:05.** Original residual ne is slot mein signal nahi diya. Current total 7/132 decisions, 6 abstentions aur 1 unavailable. Alag shallow-book rule mein chaaron decision quotes +37s par mili aur +38s attempt par bhi fresh thin. +35s prior snapshot par ETH aur SOL ki quotes purani thin isliye direction unavailable thi. Is checkpoint par exit abhi future hai.
- **Excel.** Research workbook ka naya 15th tab **Ledger and forecast tests** upar ke research comparisons aur source links rakhta hai; pehle 14 tabs ke XML, formulas aur pehle ke entries verify hue. [Research workbook](crypto-trader-skills/research/new-strategies/strategy-research.xlsx)

### 3 December 2026, 06:19 UTC · A positive discovery and locked confirmation

- **Naya sawal.** 06:05 ke original volatility source ne slot ke 3.66 seconds baad all-short direction di. Naye queue method ne +37s par decision, +38s par entry aur +638s par exit quotes capture ki. Pairing baad mein ki. Base modeled +$2.12184 aur stressed +$1.74336, same-clock all-long −$3.97736. Purana fixed-time REST result ab bhi unpriced hai. Koi account order, P&L ya independent confirmation nahi. [Discovery](crypto-trader-skills/research/new-strategies/vol_queue_1796277900_results.json) · [Market comparison](crypto-trader-skills/research/new-strategies/quote_queue_readout.md)
- **Confirmation.** 06:20, 06:35 aur 07:05 UTC slots predeclare kiye. Har slot par +12s mein original raw receipt ko hash ke saath seal karna hai; +30s queue khulne se pehle recording aur timing verify karni hai. Unknown source, missing entry, rejected risk aur missing exit apni category mein rahenge. [Frozen rule](crypto-trader-skills/research/new-strategies/vol_queue_protocol.md)
- **Execution economics.** Five-product pool mein DOGE add karne se September/October ke do extra production baskets bane aur dono haare; do later blocks par 2/9 wins aur −$7.29778. Actual demo mein koi eligible settlement nahi. MCP mein market reads ko aakhir mein lene se median book delay 0.686s se 0.053s hua, lekin dono methods mein 0/4 complete basket pass. [Roster](crypto-trader-skills/research/new-strategies/jump_roster_readout.md) · [Balanced timing check](crypto-trader-skills/research/new-strategies/r6_quote_schedule_readout.md)

<!-- strategy-record:generated -->

## Detailed research record

Workbook audit aur campaign chronology pehle hain. Neeche har public research note ka poora text aur original link hai. Historical checkpoints ke numbers ko jodne se double-counting ho sakti hai.

<details>
<summary>Strategy and demo workbook analysis</summary>

Original file · [workbook-analysis-2026-12-03.md](crypto-trader-skills/research/workbook-analysis-2026-12-03.md)

**3 December 2026, IST** · Source checkpoint `e1a2999dc1a30204a5b62a83a0131ce8803fce4e`

#### Main findings

- **The Delta demo campaign had negative expectancy on its recorded day.** All 209 trades closed, with 49 winners, 160 losers and −$23.90 net. Commissions explain most of the loss, and P&L also remained negative with commissions set to zero.
- **Longer modeled holds did not improve net P&L in the comparable sample.** On the same 75 entries, the 30-minute estimates produced more winners and a larger net loss than actual timed exits.
- **The historical catalogue can support a shortlist.** Its run rows span different instruments, venues, costs and fill models. Two-window screens narrow the candidates materially, and the comparable Delta directional tests yielded zero repeat after-cost winners.
- **The reviews produced a hypothesis for testing.** The frozen four-READY filter has mixed or losing retrospective evidence. The prospective comparison remains in collection.

#### Source integrity and scope

| Workbook | Verified grain | What the counts mean |
| --- | --- | --- |
| `stratergies.xlsx` | 6,184 catalogue entries and 33,965 replay rows | 5,821 tested, 334 excluded, 17 existing reports and 12 pending. The original 785-entry cohort contains 469 tested, 304 excluded and 12 pending. |
| `trade1.xlsx` | 209 verified closed Delta India testnet orders | All 209 were three-contract longs. First fills and exits span 19 November 2026 IST. 65 baskets and one trading day constrain inference. |

The canonical historical workbook is the top-level `stratergies.xlsx` linked below. The nested `backtests/stratergies.xlsx` is an earlier snapshot. The canonical data have no duplicate full replay rows or duplicate comparable run descriptors. 33,455 rows directly identify 5,737 catalogue IDs. Of the 510 rows with blank IDs, 504 associate by group and rule name with 84 legacy tested catalogue entries, and six are the Always long benchmark. Reuse the legacy association with explicit group and rule checks.

Across the canonical replay table, 4,895 rows have no closes, 5,615 have 1–9, and 22,206 have a nonzero **Unsettled** count. A blank win rate means the closed-trade rate is undefined. Separate realized fields can include cash flows from unsettled exposure. 42 zero-close rows have nonzero values in the separate realized fields. Replay arithmetic reconciled for gross less fees and after-cost P&L including recorded funding. The workbook contains 172 market labels, with spot, linear and inverse derivatives and different quote currencies. Use individual BTC or ETH runs for per-market analysis and avoid counting pooled runs again. [Historical workbook](crypto-trader-skills/outputs/01a1df70-6789-76b0-9431-f0c905a7987a/stratergies.xlsx) · [Campaign closeout](crypto-trader-skills/research/strategy-backtest-handoff.md)

#### What happened in the Delta demo

| Measure | Observed value |
| --- | ---: |
| Gross trade P&L | −$2.06400000 |
| Commission | $21.80788456 |
| Signed funding | −$0.02931362 |
| Net trade P&L | −$23.90119818 |
| After-cost win rate | 49 / 209 = 23.44% |
| Net expectancy per closed trade | −$0.11436 |
| Mean winner / mean loser | +$0.13582 / −$0.19098 |
| Profit factor | 0.218 |
| Maximum cumulative closed-trade drawdown | $24.20854 |

Gross winners numbered 91. Fees and funding moved 42 of them below zero. Removing only the recorded commissions leaves −$2.09331. The observed average win and loss sizes imply a break-even win rate of 58.44% if those payoffs were held constant. This is an arithmetic threshold for the sample.

| Coin | Closed trades | Net winners | Commission | Net P&L |
| --- | ---: | ---: | ---: | ---: |
| BTC | 47 | 10 | $9.4657 | −$9.0078 |
| ETH | 61 | 16 | $3.4733 | −$2.7295 |
| SOL | 36 | 8 | $8.5878 | −$11.6178 |
| XRP | 60 | 15 | $0.1862 | −$0.2753 |
| DOGE | 5 | 0 | $0.0949 | −$0.2708 |

BTC and SOL accounted for 39.7% of trades and 82.8% of commission. Three contracts represented different notionals across coins, so these dollar totals describe the campaign's exposure mix. 14 of 65 entered baskets were net positive. Per-trade outcomes within a basket share market exposure. All exits were tagged as timed exits. Median first-fill-to-last-exit time was 604.42 seconds, the 95th percentile was 612.06 seconds, and the longest was 752.26 seconds. Drawdown here uses realized closes, without marking intratrade exposure. [Demo workbook](crypto-trader-skills/outputs/01a1df70-6789-76b0-9431-f0c905a7987a/trade1.xlsx)

#### Holding period and four-READY evidence

| Exit comparison | Matched orders | Actual timed net | Modeled longer net | Mean change per order |
| --- | ---: | ---: | ---: | ---: |
| 15-minute estimate | 131 | −$15.4386 | −$21.4670 | −$0.04602 |
| 30-minute estimate | 96 | −$14.1682 | −$18.5757 | −$0.04591 |
| 15-minute estimate on common cohort | 75 | −$12.0814 | −$14.7141 | −$0.03510 |
| 30-minute estimate on common cohort | 75 | −$12.0814 | −$14.7297 | −$0.03531 |

On the 75 common orders across 39 baskets, win counts were 15 actual, 13 modeled at 15 minutes and 20 modeled at 30 minutes. The missing estimates cover 78 orders at 15 minutes and 113 at 30 minutes. The estimates use workbook evidence status and paired order IDs. The 113 unavailable 30-minute cases include 71 funding ambiguities, 41 empty deadline trade minutes and one ambiguous boundary-minute bracket touch. These coverage gaps depend on time and market activity.

The recorded demo version selected feasible coins by turnover. The breakout label came from five-minute closed candles and was informational for the baseline entry rule. The Time Machine was outside that entry decision. There were 193 WAIT entries, 15 READY entries and one with an unavailable signal. WAIT netted −$18.77 and READY netted −$4.14. One executed basket contained four aligned READY fills. All four lost and the basket netted −$2.08012. Entry selection, asset mix and time make these observational subgroups unsuitable as a causal estimate of the filter. The 20 completed ten-trade reviews cover 200 distinct orders, with 19 losing groups and one net-positive group. Nine orders remain below the next review threshold. The recorded decisions were 19 retains and one candidate test, with no strategy promotion.

The October 21–November 3 pilot retained 860 of 3,360 windows, using a coverage filter that included deadline-bar activity. Four-READY had 36.84% wins across 76 modeled positions and −$0.1424 per fill at base costs. Its relative advantage in mean net P&L reversed under the higher cost setting. The separate September–October comparison had 21 usable dates, with 37 candidate fills. Four-READY had 16.22% wins and −$0.2381 per fill against baseline's 17.90% and −$0.1298. Both comparisons inform the design, while the registered 84-day window from 20 November 2026 to 12 February 2027, end exclusive, is the prospective test. The saved project state was collecting, with 23 complete decision snapshots, 20 deadline-book records and a 12-hour-20-minute capture gap. The registered comparison keeps the 10-minute exit. [Exit research and Reviews](crypto-trader-skills/outputs/01a1df70-6789-76b0-9431-f0c905a7987a/trade1.xlsx) · [Initial pilot](crypto-trader-skills/runs/trade1/research-ready-pilot.md) · [Separate 28-day comparison](crypto-trader-skills/research/delta-october-comparison.json) · [Prior campaign diagnosis](result1.md)

#### Historical results that can be compared

##### Delta fixed-hold cohort

Among the 13 directional rules on five-minute signals and ten-minute holds, the pooled BTC + ETH replay had three net-positive rules in Reference and one in Later. The BTC-only counts were zero and one. ETH-only counts were four and zero. **Zero repeated in both windows in the same market.** For example, pooled SMA20/50 went from +$486.28 on 212 closes to −$193.11 on 103.

The broader 510 legacy rows contain 255 matched scenario pairs, including the always-long baseline, 13 directional rules, relative-value rules, Jesse ports and TA-Lib patterns. 59 were gross positive in both windows. Zero were positive in both windows after recorded fees, and zero after all modeled costs. The windows were 23 September–20 October and 21 October–3 November 2026 IST. The original directional replay models entries from five-minute candles and uses nominal 5.9 bp commission and 3 bp execution drag per side. The demo has observed fills and a different entry rule and exposure mix. [Historical workbook, Delta backtests](crypto-trader-skills/outputs/01a1df70-6789-76b0-9431-f0c905a7987a/stratergies.xlsx)

##### Broad catalogue screen

Pair labels `Reference` with `Later`, and `Binance · Reference` with `Binance · Later`. Require identical catalogue ID, group, rule, market, exit rule, archive interval, order family, replay interval, Pine version and recorded repair. This produced 16,002 paired configurations. The small-sample and fee sensitivity below uses positive after-cost P&L in each window.

| Minimum closes per window | Eligible pairs | Positive pairs in both | Distinct IDs among positive pairs | Still positive with 50% extra recorded commissions and execution cost |
| ---: | ---: | ---: | ---: | ---: |
| 10 | 10,235 | 344 | 227 | 239 |
| 30 | 6,399 | 67 | 57 | 27 |
| 50 | 4,476 | 32 | 26 | 11 |
| 100 | 2,229 | 12 | 11 | 3 |

At 30 closes per window, the 27 stressed pairs span 24 IDs. The stress applies extra recorded fees and modeled execution drag to the same fills, with funding unchanged. It approximates cost sensitivity on the archived results. Only 11 of the 67 base-positive pairs have zero unsettled positions in both windows, and only two meet that condition and pass cost stress. The 134 positive-pair legs have blank funding and separate realized fields, and 96 legs have one or more unsettled positions. The screen uses the workbook's modeled net results on closed trades or lots. The windows have unequal lengths, and matching metadata can be blank on both legs. Overlapping assets and configurations share trades, and both windows were used for the screen. These are candidate counts for a later independent evaluation, with no pooled dollar ranking across quote currencies. [Historical workbook, Delta backtests](crypto-trader-skills/outputs/01a1df70-6789-76b0-9431-f0c905a7987a/stratergies.xlsx)

##### Separate Binance 30-minute sensitivity

Round 3's main workbook rows are on the 15-minute chart interval. Its separate 30-minute sensitivity in the companion report had 46 matched cases. Bear Power (#3506) was positive in both windows for BTC and ETH at 30 minutes. The BTC result had eight and four closes. The pooled 30-minute result was +34.70 and +61.33 USDT. At 15 minutes the pooled result was −37.79 and −107.90 USDT. Momentum MA Breakout (#1698) was positive in both ETH 30-minute windows and negative in both BTC windows. Its 20 later ETH closes were all winners, with one unsettled position. These outcomes show market and timeframe sensitivity. Compare using the workbook's **Replay interval** column. [Round 3 companion 30-minute results](crypto-trader-skills/research/fmz-round3-liquid-30m.json)

The workbook's distinct 338-rule Binance USD-M 30-minute study contains 2,028 rows. It had six pooled repeats, three BTC repeats and eight ETH repeats at base costs. The only rule positive in both windows for both single assets was #3874. It had 7 closes in each later asset run and 25.55% reference pooled realized drawdown. Its source order size was one full coin per entry, so its dollar P&L reflects a much larger position than the default fixed notional. In that study, the two pooled repeats with at least 20 closes per window were #1829 and #4885. Each was driven by one asset, and the weakest positive window had little additional fee headroom. A 30-minute chart interval in these studies describes signal/replay data frequency. The 30-minute exit estimates above measure time from a particular demo entry. [Larger 30-minute source study](crypto-trader-skills/research/delta-pine-liquid-replay.json)

#### Verification record

The analysis ran in three passes. First we checked workbook provenance, unique keys and coverage. Then we recomputed the demo ledger, matched reviews by entry-order ID and reconciled historical fee and funding identities. Finally we repeated comparisons on identical entry IDs, repeated market configurations and cost and sample-size thresholds. Independent reviewers checked the demo ledger, historical workbook integrity, matched backtest cohorts, exit and READY evidence, and the broad screen.

Demo drawdown is the largest drop from peak cumulative net P&L including the zero starting point, with rows sorted by last UTC exit fill. Demo reported win rates are strictly positive net closes divided by verified closes. Individual history pairs retain source units, and the cost stress deducts half the sum of recorded fees and execution cost from each reported net value. Source workbook SHA-256 values are recorded below.

| Workbook | SHA-256 |
| --- | --- |
| `stratergies.xlsx` | `01e035a2dcba1a23ca2d25c987faa98eb0d708b68dc3ca419d332889f0cfe8be` |
| `trade1.xlsx` | `e929537728f08b5dfd7ada145cb994a7d42ed86cd642573d0cc6f4ac791c4bba` |

</details>

<details>
<summary>Delta demo strategy research · 3 December 2026 IST</summary>

Original file · [campaign-checkpoint.md](crypto-trader-skills/research/new-strategies/campaign-checkpoint.md)

The target is three independently constructed strategies with repeatable, after-cost performance on the Delta demo account. The first nine research rounds evaluated 21 rules or policies. Later tests below cover additional candidates and their controls. As of December 3 at 03:55 UTC, the campaign has qualified zero of three strategies. The latest completed 18-decision account window produced no fills. The most recent research workbook includes both the catalogue vote and the relative-market-response comparison. The project defines originality by its dated rule, source code and comparison with the studied catalogue. Unpublished strategies and all possible market rules cannot be enumerated. An observed win rate is sample evidence; any claim about future profitability needs new observations.

#### What the experiments establish

| Round | Main question | Observed result |
| --- | --- | --- |
| 1 · trade candles | Do peer catch-up, failed breaks or compression predict the next ten minutes after costs? | In November, all three lost net. The funding-boundary correction excluded exact-hour entries as well as crossings. |
| 2 · trade vs mark | Does a local print lag, premium or absorption pattern clear both legs' costs? | May mark-lead earned $7.59, then lost $1.31 in June and $0.93 in July. None passed all blocks. All 90 resolved model fills reconciled. |
| 3 · passive entry | Can a better entry price overcome fees and adverse selection? | The three model accounts generated 782 resolved round-3 extension trades. Gross combined cash P&L was −$0.13, commissions $143.55, modeled exit drag $36.52 and net −$180.20. The rules sometimes use the same market events. These totals describe the experiment, not an executable portfolio. |
| 4 · executable books | Is there room to profit at the observed bid/ask with three contracts of visible depth? | Of 504 eligible historical symbol-slots, 31 had a complete 61-second window. No candidate had sufficient projected room at those decision times. The November 20 IST archive overlaps the first day of the previous four-READY study. This feasibility check is exploratory. |
| 5 · coordinated four-coin baskets | Does trading BTC, ETH, SOL and XRP as a single decision improve outcomes? | The November repeat produced nine closed rotation baskets, zero winners and −$9.49 net. Trend breadth closed five baskets with two winners and −$7.27 net, plus one unresolved basket. Common discount proposed none. |

The 24 unresolved exits in the round-3 extension all had a deadline minute with zero traded volume. The next active minute began 1–8 minutes later. Late conditional repricing by period totaled −$2.28, −$0.45 and +$1.94. Those estimates cannot establish a fill at ten minutes. Applying the current published maker rate to entry and taker rate to exit, with the historical tax and exit-slippage assumptions, still produced net losses for all three rules in both April and June in that extension. The original conservative results are preserved. [Fee sensitivity](crypto-trader-skills/research/new-strategies/fee-sensitivity.json) · [Late price sensitivity](crypto-trader-skills/research/new-strategies/deadline-sensitivity.json)

#### Live evidence and execution

The December capture logs public books, marks, displayed contract sizes, exchange and receipt clocks, aggressor direction and traded quantities. The forward checker records the signal at decision time and the book again at placement time. A separate checker matches subsequent opposite-aggressor prints to the limit under a strict receipt-time cutoff. The existing live test observed two four-symbol passive quote proposals at 01:11 IST, each with four prices eligible in that snapshot. Those eight proposed orders were recorded as public observations. Account order IDs, actual filled sizes, commissions, funding and realized P&L require an authenticated exchange round-trip. Historical and public-only values must not be inserted into the demo fills ledger.

Each experiment retains its failed cases. Rules selected after seeing a period need independent future evidence. The gate for claiming profitability, the smaller controlled demo test that measures execution quality, and the account's hard exposure limits serve different purposes. Before submitting a bounded demo experiment, require a registered experimental rule and fresh four-symbol signal, verified india_testnet account, flat inventory, current per-product terms and leverage, authorized combined margin and daily loss, protected partial fills, owned-order cancellation at expiry and timed reduce-only exits. A risk preflight alone does not constitute a test result.

[Workbook with all 21 candidates](crypto-trader-skills/research/new-strategies/strategy-research.xlsx) · [Original workbook analysis](crypto-trader-skills/research/workbook-analysis-2026-12-03.md) · [Passive fill diagnosis](crypto-trader-skills/research/new-strategies/passive-diagnosis.md) · [Book audit](crypto-trader-skills/research/new-strategies/book-audit.md) · [Basket repeat results](crypto-trader-skills/research/new-strategies/basket-repeat.json)

#### Ten-minute friction and forward observations

Across 5,339 non-overlapping ten-minute four-market intervals with observable traded endpoints in six periods, the four-leg model had enough price movement to cover modeled costs in 2,116 intervals (39.63%) even if the direction of every leg was chosen with hindsight. This ceiling applies to mandatory entry on that fixed clock with deadline exits. A selective entry, bracket exit or passive execution has a different opportunity set. The three-day-block interval for modeled peer-dip net per resolved trade spanned roughly -0.24 to +0.43 USD. [Movement and cost diagnostic](crypto-trader-skills/research/new-strategies/move-budget.json) · [Win and expectancy uncertainty](crypto-trader-skills/research/new-strategies/win-uncertainty.json)

The first v2 forward placement had eight proposals across two rules. No eligible opposite-aggressor trade printed through any of their limits before expiry. All eight observation windows were covered. The exchange account had zero positions and zero orders at its authenticated check. [Sealed public receipt audit](crypto-trader-skills/research/new-strategies/passive-first-receipts.json) · [Controlled execution study](crypto-trader-skills/research/new-strategies/execution-study.md)

#### External futures positioning and cross-venue quotes

Round 6 brought the tested count to 18 candidates. Its three external positioning rules used the two source workbooks, 204 verified Binance archives and four Delta testnet markets. The independent tally reconciled 35 simulated four-coin baskets and 140 legs. Large-trader divergence earned $0.041 in July and $5.35 in August at base costs. July's result became a $5.54 loss under higher costs. In September all 216 proposals exceeded the margin budget even at 5x leverage. No strategy has yet qualified. The companion workbook includes the three positioning candidates. Their cost and coverage breakdowns are in the [round 6 results](crypto-trader-skills/research/new-strategies/round6-report.md).

A separate cross-venue check matched 17 symbol observations at six prospective-capture decision times. Just one timestamp had observations on all four coins. SOL's demo premium persisted through all three observable ten-minute exits, which each lost 22–26 basis points after modeled costs. There were zero simultaneous four-coin opportunities above the registered diagnostic cost allowance. [Cross-venue evidence](crypto-trader-skills/research/new-strategies/crossvenue-observations.md)


#### Frozen probability model

Round 7 trained one four-action policy on May–July and then evaluated the frozen model on three later blocks. Its 3,720 training labels represent counterfactual actions on shared market observations. August's only settled basket lost $22.25 after costs when the simulated SOL price gapped through the stop. All 691 October proposals failed planning. Four later baskets settled for two wins and a $1.46 net loss; an unresolved exit then suspended that test account. Across seven rounds, 19 distinct candidate rules or policies have been tested, with zero verified profitable strategies. [Chronological results and probability scores](crypto-trader-skills/research/new-strategies/round7-report.md)

The training payoff was sensitive to five extreme positive outcomes. A post-test diagnostic capped only those gains at 200 basis points and changed the all-long stressed mean from +54.51 to −5.81 basis points. The frozen model and every original outcome are retained. New account-P&L reporting reads the private order, fill, fee and wallet journals and leaves net P&L blank for unfilled orders. [Study registration](crypto-trader-skills/research/new-strategies/execution-study.md)

#### Executable prices and sensitivity to rare deadline prints

A separate read-only audit matched entry and ten-minute exit using observed Delta bids and asks with displayed depth, both exchange and receipt clocks at most three seconds old, and funding and model margin limits. The five-minute decision grid provided one complete basket pair, at 19:35–19:45 UTC on December 2. Even the best hindsight combination of four directions lost $0.523 after crossing the spread and paying taker fees. The one-second grid provided 328 overlapping comparisons, of which 25 allowed a positive hindsight direction. They span at most three non-overlapping ten-minute intervals. These are executable-quote estimates without order acknowledgments. [All 16 directions and their quotes](crypto-trader-skills/research/new-strategies/executable_ceiling.json)

For round 7 we also repriced only favorable deadline prints beyond the profit target at the registered target. The original training fit was reproduced first. Twelve modeled legs changed across the four counterfactual actions, and in ten cases the concurrent mark open had not reached the target. This alternative represents uncertainty about exit ordering and accessible liquidity. It does not establish that the bracket actually filled. The all-long training win probability stayed at 33.83%, while its day-weighted stressed mean dropped from +54.51 to −7.77 basis points. On that alternative the fitted policy stays flat in all eight states. The original five settled held-out baskets retained their P&L under the same repricing. No on-account performance was generated. [Target-pricing sensitivity](crypto-trader-skills/research/new-strategies/deadline-bracket-audit.json)

#### Same-clock alternatives and release-driven trading

On the 64 previously settled round 5–7 basket observations, all four direction assignments could be repriced at the same clocks and original capital. Each experiment group still lost after costs when every side was reversed. For the 35 round-6 baskets, the registered signals lost $16.58, reversing them lost $29.98, always long lost $27.64 and always short lost $18.92. These are matched counterfactuals on selected settled entries, including overlapping experiments. [Matched direction audit](crypto-trader-skills/research/new-strategies/paired-direction-audit.json)

Round 9 reviewed 22 actual US CPI and jobs releases from the publisher's archives. The first five-minute market move exceeded its prior-week control on 12 of 16 observable paired dates. Trading the subsequent continuation produced four settled modeled baskets and a $4.55 net loss. One exit was unresolved. [Event-study coverage and controls](crypto-trader-skills/research/new-strategies/round9-report.md)

The exchange distinguishes the publication timestamp of a best quote from its last book-change timestamp and documents republication of unchanged L1 quotes. A sensitivity analysis admitted unchanged prices and sizes only after two fresh, matching publications on a continuous stream, with the last book update at most 15 seconds old. This expanded the five-minute-grid sample from one complete ten-minute interval to four. All 16 directions still lost in every interval. This check keeps the original rule and private order permissions intact. [Quote clock sensitivity](crypto-trader-skills/research/new-strategies/executable_heartbeat.md) · [Delta public-feed documentation](https://docs.delta.exchange/#ob_l1)

#### Prospective studies after round 7

Round 8 registered a two-sided passive basket with a passive profit exit and a mandatory ten-minute taker fallback. Historical November records had no individual trade prints to verify passive execution. The first eligible December forward clock recorded fresh message receipts but insufficiently recent BTC and ETH book changes under the original rule. Zero baskets entered at that boundary. [Dual-passive forward report](crypto-trader-skills/research/new-strategies/round8-readout.md)

The external positioning observer began 18 scheduled live decision checks at 20:30 UTC through 21:55 UTC, with public source receipts stored separately. All 16 external input responses were obtained before the first decision. XRP's preceding Delta candle had zero volume and three decision books exceeded the freshness allowance. No signal or order resulted. The proposed first on-account test of large-trader divergence is separate from the passive study. It requires independently verified signal directions, a price-capped immediate-or-cancel entry, attached mark brackets and a shared account lock. [Live source verification](crypto-trader-skills/research/new-strategies/round6_live-report.md) · [Account study registration](crypto-trader-skills/research/new-strategies/round6-execution-study.md)

The first 12 passive decision slots have finished. Seven subsequent operational placements checked after the original adapter was ready had no four-symbol peer-dip batch. In the first sealed archive 39 proposed individual orders had complete public print windows. One accumulated at least three visible trade-through contracts; none represented a private order. Neither new account study had an admitted cohort at the checkpoint. [First-window receipts](crypto-trader-skills/research/new-strategies/first-forward-window.json)

At the second R8 forward clock, all four quotes passed the initial budget and the first ETH book gap appeared after two seconds. Strict fill evidence was zero up to that gap. The remaining exposure path is unknown. The original capture ended before its possible ten-minute deadline. The workbook records one unresolved observation and leaves its net P&L blank.

The R6 account study can now evaluate the previously approved 1×, 2× and 5× leverage levels on a margin-only rejection at a registered decision. A preview only reads the account. An explicitly armed test can request the smallest qualifying change while the account is flat. It journals the exact product, verifies the setting with a second account read, and requires a new four-coin plan before the first order. A partial or uncertain change ends the attempt. The initial checks, including simulated lost acknowledgments, use a fixture venue. As of the 20:40 UTC decision, no R6 cohort had enrolled and no account P&L was available.

The first six live positioning checks through 20:55 UTC all met the divergence direction conditions. Their trailing activity ranged from 5.27 to 11.69 basis points, below the frozen 26.7 bp entry threshold. Two separate authenticated read-only measurements took 1.94 and 1.83 seconds. They observed fresh order books on one and zero of the four symbols, respectively. Neither measurement enrolled an account trial. [Live conditions by decision](crypto-trader-skills/research/new-strategies/round6-gate-diagnostic.json) · [Other strategies’ opportunity counts](crypto-trader-skills/research/new-strategies/forward-funnel.md)

The first fortnight of each of January, February and March 2026 provided 45 additional calendar days for the unchanged divergence rule. January and February had no usable Delta tape. March had 453 evaluable decisions and 15 signals. Fourteen failed initial planning. The remaining signal required $110.28 at the modeled opening against the $109.44 limit. All three periods had zero entries and undefined win rates. [Replication report](crypto-trader-skills/research/new-strategies/round6-early-report.md) · [Updated workbook](crypto-trader-skills/research/new-strategies/strategy-research.xlsx)

How often did prices move far enough in the predicted direction, even before enforcing available margin? Across six historical blocks the positioning rule produced 429 signal times. Four traded coin prices were visible at the opening and ten-minute endpoint on 367 of them. The proposed directions exceeded the modeled round-trip cost allowance on 85 of 367 (23.2%), reversing all four sides did so on 93 (25.3%), and always taking the long side did so on 104 (28.3%). All comparisons use the same endpoints and sizes. The observations overlap, omit intraperiod protection and use candle prices. They measure directional price movement, including on financially ineligible proposals. The 62 missing endpoint observations remain unknown. [Period-level movement comparisons](crypto-trader-skills/research/new-strategies/round6-markouts.json)

A separate four-coin liquidation strategy was tested on Binance data because the historical forced-order archive and Delta demo candles had no verified overlap. Across three fixed 2024 periods it produced 170 signals. All 170 exceeded the portfolio margin allowance. Of the subsequent observed ten-minute price changes, 54 of 170 exceeded estimated costs in the proposed directions versus 59 of 170 for a same-clock all-long comparison. These market-price measurements include 99 overlapping intervals and contribute zero trades to the Delta ledger. The study adds one Binance-only design to the 21 Delta research designs. [Frozen proxy test](crypto-trader-skills/research/new-strategies/round10proxy-report.md) · [Same-clock comparison](crypto-trader-skills/research/new-strategies/round10proxy-markouts.md)

#### Weekly reserve checkpoint, 22:22 UTC on December 2

Weekly usage reached 85% consumed (15% remaining). The five-hour window was unavailable. Research and enrollment stopped at the owner's reserve. The 18-clock positioning study finished with zero enrollments, zero fills, no open account positions or orders, and no estimable win rate. The prospective liquidation study had 289 enrolled public observations, zero qualifying baskets and zero account orders at its last analyzed seal. The public passive and signed-basket studies had 36 and 33 decision clocks, respectively. One distinct passive decision qualified at both public stages and the signed-basket study had zero four-coin signals. No strategy has verified repeatable positive after-cost performance on this demo account. [Positioning results](crypto-trader-skills/research/new-strategies/round6_live-report.md) · [Event study checkpoint](crypto-trader-skills/research/new-strategies/event_clock-reserve.json) · [Four-coin observations](crypto-trader-skills/research/new-strategies/forward-funnel-reserve.json)

The two public feed recorders already running locally have finite scheduled ends of 22:27:43 and 22:33:19 UTC. They can seal the remaining public data without placing orders or using Codex quota. On owner-requested resume after quota recovery, verify the terminal manifests of the recorded Bybit and Delta runs, evaluate the frozen event-clock rule with those sealed data, and add the verified result to the supplementary workbook. Its current five-sheet SHA-256 is 1ba56fbe066e6ce2e01150997e78a5cf5ae968761141d5311f123ad8e0c5060f. The terminal workbook template and verification files are in the local event-clock-workbook scratch directory. The historical campaign and source workbooks remain evidence for comparison. [Workbook](crypto-trader-skills/research/new-strategies/strategy-research.xlsx) · [Event study protocol](crypto-trader-skills/research/new-strategies/event_clock-protocol.md)

#### Resumed December 3

The owner removed the weekly 15% stop. The sealed liquidation study finished with 290 enrolled items and one timing-valid item. No two-coin signal formed. Its terminal counts appear on the sixth sheet of the [research workbook](crypto-trader-skills/research/new-strategies/strategy-research.xlsx). All five original worksheet parts were verified byte-for-byte. The terminal study produced zero orders or settlements. [Item-level results](crypto-trader-skills/research/new-strategies/event_clock-final.json)

In a retrospective timing comparison, waiting until the next whole second made all 290 items usable and produced 38 coherent decision seconds. The ten-minute cooldown left four distinct entry attempts for public quote evaluation. Three lacked four usable Delta quotes at the decision and the fourth lost usable quotes by the 250 ms entry check. All four were vetoed. There is no estimated win rate. An independent check reconstructed the 38 times and both quote stages directly from the recorded data. [Protocol](crypto-trader-skills/research/new-strategies/liquidation_second_protocol.md) · [All decisions](crypto-trader-skills/research/new-strategies/liquidation_second.json) · [Independent reconciliation](crypto-trader-skills/research/new-strategies/liquidation_second_check.py)

The four-market clock-recurrence diagnostic found 102 signals across 6,480 scheduled times. All 16 fully priced baskets lost, for a combined $22.74 modeled loss after costs. Three additional baskets had unresolved exits, so full P&L is unknown. Always-long positions lost $14.20 on the 16 matched clocks. This version failed all three later chronological blocks. The project has zero strategies with verified repeatable demo profitability. [Candidate and comparison](crypto-trader-skills/research/new-strategies/next_regime_readout.md)

The trade/mark residual candidate produced 140 signals on 14 additional March dates. Its only two fully priced five-minute baskets showed $8.50 net combined on one date. Finer one-minute Delta data changed the first basket to a $0.39 modeled loss under trade triggers and $0.53 under mark triggers. The second basket lacked an active SOL entry minute. The two other original attempts still lacked XRP execution evidence. In the separate comparison of 95 decision-time risk-eligible signals, the candidate cleared costs on 23 mark-price endpoints and always-long on 26, while a hindsight direction choice could clear them on 64. This identifies a direction-selection problem in addition to the execution-data gaps. [Original replay](crypto-trader-skills/research/new-strategies/residual_newdays_readout.md) · [One-minute verification](crypto-trader-skills/research/new-strategies/residual_minute_readout.md) · [Opportunity comparison](crypto-trader-skills/research/new-strategies/residual_ceiling_readout.md)

None of 75 separately registered historical dates returned the required Delta candles. A control request for March 19 returned 288 five-minute BTC bars. A public observer registered 141 fresh decision clocks across December 3 and 4. Its original receipt times and missed clocks are retained for a subsequent review. Public observation results must be reconciled separately from authenticated demo trades. [Historical coverage](crypto-trader-skills/research/new-strategies/residual_replication_readout.md) · [Forward schedule and evidence rules](crypto-trader-skills/research/new-strategies/residual_forward_protocol.md)

Across the two completed passive tapes, 60 individual quote windows could be evaluated. One ETH quote saw sufficient trade-through volume. Neither of the two complete four-coin placements at a shared clock had four trade-through confirmations. A separate DOGE-inclusive liquidity comparison found no eligible four-market combinations across 18 registered market clocks under its 24-active-bar requirement. [Passive fill evidence](crypto-trader-skills/research/new-strategies/passive_terminal_readout.md) · [Five-coin comparison](crypto-trader-skills/research/new-strategies/rotation_five_report.md)

Finer execution checks on the positioning family covered 48 modeled attempts at 41 market times. The eight divergence baskets observable under all three models lost $1.70 under original five-minute assumptions, $1.71 with one-minute trade triggers and $5.09 with one-minute mark triggers. The established public-only window and separate account-eligible window have different registrations. A current signal, account admission and private fill evidence are required for an actual result. [Matched sample](crypto-trader-skills/research/new-strategies/positioning_minute_readout.md) · [Public study](crypto-trader-skills/research/new-strategies/resumed_forward_readout.md) · [Account study](crypto-trader-skills/research/new-strategies/resumed_forward_admission.md)

The seventh workbook sheet, **UTC and residual tests**, contains the six UTC recurrence blocks and the residual strategy's five-minute and one-minute results. The six preceding sheets were preserved and checked. The workbook SHA-256 at this checkpoint is `41fafa0e9e80b5b9b7e2ad29f2148bfbe7fa40bfc722c5f97087d21dfe213225`. As of 01:00 UTC on December 3, no new strategy had established repeatable positive net returns. The registered public collectors were still gathering subsequent market observations. [Workbook](crypto-trader-skills/research/new-strategies/strategy-research.xlsx) · [Quote comparison](crypto-trader-skills/research/new-strategies/book_transport_report.md) · [Two-day observation schedule](crypto-trader-skills/research/new-strategies/residual_forward_protocol.md)

#### December 3, 03:00 UTC checkpoint

Six of the 141 scheduled residual decision times were fully reviewed by 02:58:58 UTC. Five missed the XRP history or activity requirement and the sixth had a 0.531 bp forecast against a 26.7 bp cost hurdle. No basket opened. A separate authenticated preflight at 02:58 UTC found the demo account flat with zero pending orders. The first ten decisions in the second account-eligible positioning window had no divergence signal. [Residual receipts](crypto-trader-skills/research/new-strategies/residual_forward_review_readout.md) · [Positioning receipts through 03:00 UTC](crypto-trader-skills/research/new-strategies/admission_window3_checkpoint.json)

The completed public-only positioning window had one divergence signal in 18 slots, at 01:40 UTC. Neither transport supplied four eligible books then. A retrospective two-second wait with an illustrative 100 ms cross-clock allowance found usable quotes at two other December 3 clocks, both without signals. The single signal still failed at all 21 evaluation times. Both registered depth-rank decisions also failed before entry. None of these public checks produced a verified profitable demo strategy. [Terminal transport comparison](crypto-trader-skills/research/new-strategies/book_transport_report.md) · [Delayed-quote comparison](crypto-trader-skills/research/new-strategies/book_wait_protocol.md) · [Depth-rank result](crypto-trader-skills/research/new-strategies/microrep_readout.md)

The owner reinstated a 15% reserve for this goal. The latest quota check at this policy change showed 98% weekly remaining; the five-hour reading was unavailable. When either reported window reaches 15% remaining, stop goal-owned work, verify collector shutdown, save the checkpoint and pause. The local worker inventory includes the residual, positioning and absorption observers. [Current project rules](AGENTS.md)

#### December 3, 03:12 UTC research checkpoint

The directions learned from the 209 real demo closes produced one qualifying price comparison on 936 subsequent clocks. The modeled net mark movement was +$1.45 versus +$1.71 for always long at the same clock; the next seven days produced no signal. The external aggressive-order absorption rule produced two fully priced baskets, both losing, across two ten-day historical periods. One further exit was unresolved. Neither test established repeatable profitability. [Ledger-derived test](crypto-trader-skills/research/new-strategies/ledger_hypothesis_readout.md) · [External-flow test](crypto-trader-skills/research/new-strategies/crosslead_v2_readout.md)

At the positioning signal with the clock mismatch, raw public messages gave zero simultaneous four-book observations at 2,001 strict evaluation times. A 100 ms sensitivity gave 59 simultaneous observations, with all four ineligible again at the first modeled order activation. A separate, forward-only depth-replenishment study was registered and pushed before the first of its three future predictions. Its continuous public testnet tape has begun recording. [Timing verification](crypto-trader-skills/research/new-strategies/coverage_bottleneck_report.md) · [Three depth decisions](crypto-trader-skills/research/new-strategies/depth_replenishment_protocol.md)

#### December 3, 03:15 UTC decision and workbook

The account-eligible positioning study reached 13 of 18 scheduled decisions. Each of the three rules had no signal at all thirteen. The authenticated 03:11:52 UTC check found the account flat with no outstanding orders. At 03:15 all four markets provided sufficient relative-clock depth evidence for the new replenishment study, but none had the full registered queue pattern. The strict wall-clock sensitivity found zero usable entry books. [Account study receipts](crypto-trader-skills/research/new-strategies/admission_window3_checkpoint.json) · [First depth observation](crypto-trader-skills/research/new-strategies/depth_replenishment_first.json)

The historical nearest-day cost forecast abstained on every October and November decision. Without its cost filter the 1,712 forecasts covered costs less frequently than the matched all-long control. The volatility-band transfer from workbook strategy 3874 produced two fully priced losing baskets on 4,320 historical clocks. One ETH deadline trade open differed materially from its mark, making that simulated exit uncertain. No demo fill or realized P&L is attributable to these studies. The eighth research workbook sheet contains the earlier external-flow, ledger and quote-timing comparisons and the account study through 03:15. [Independent-day results](crypto-trader-skills/research/new-strategies/day_analogue_readout.md) · [Band transfer and ETH outlier](crypto-trader-skills/research/new-strategies/family_transfer_readout.md) · [Updated workbook](crypto-trader-skills/research/new-strategies/strategy-research.xlsx)

At 03:20 UTC neither prospectively registered external strategy signaled. The aggressive-order absorption condition held on zero of four symbols. The workbook band-transfer rule remained inside its bands. The account-eligible R6 cohort also returned no divergence signal at this, its fourteenth decision. Eight residual clocks, 32 phases and zero signals were verified at 03:22 UTC. Five-second candle checks could not confirm the two older March simulated wins. [Absorption prediction](crypto-trader-skills/research/new-strategies/crosslead_v2_first_prediction.json) · [Band decision and receipts](crypto-trader-skills/research/new-strategies/family_transfer_forward_results.json) · [Residual forward results](crypto-trader-skills/research/new-strategies/residual_forward_0320_results.json) · [March five-second audit](crypto-trader-skills/research/new-strategies/residual_5s_readout.md)

The five-second ETH exit audit confirmed the $2,726.30 traded price in the first five-second bucket but only two reported volume units, with 59 at $1,842.30 in the final bucket. The required three-contract purchase and resting ask remain unverified. At all 41 distinct July/August positioning times the BTC and ETH five-second queries succeeded with no candles returned; the same request format returned bars for the November control. Across the 48 registered attempts there is no five-second executable basket result. [Volume and price audit](crypto-trader-skills/research/new-strategies/family_transfer_exit_audit.md) · [Historical coverage](crypto-trader-skills/research/new-strategies/positioning_5s_readout.md)

#### Measured transaction costs and execution sensitivity

The 209 closed demo trades paid $10.90449025 in entry charges and $10.90339431 in exit charges. Account wallet evidence reconciled all 418 fills. If all closing charges were waived while preserving every fill, 68 of 209 trades would be profitable (32.54%) and the net would be −$12.99780387. Gross P&L was already negative. These are measured charges and a separate hypothetical fee scenario; demo enrollment in a promotion was not established. [Verified commission comparison](crypto-trader-skills/research/new-strategies/external_fee_effect_readout.md)

Funding surprises across four Binance perpetuals produced 22 distinct directional signals on 90 predeclared October and November clocks. The Delta demo replay could not afford or observe an eligible entry on any of them. On the matched mark prices the side forecasts paid costs once. The volume-supported entry-price check on a separate historical strategy avoided six losing modeled baskets, but the other 27 fully priced independent proposals still lost $33.42 after costs. A recheck of earlier individual mark-lead winners found one May price responsible for all of the apparent positive mark-trigger total on the common sample. Quantity at that price was unverified. [Funding-payment study](crypto-trader-skills/research/new-strategies/funding_release_readout.md) · [Entry repricing study](crypto-trader-skills/research/new-strategies/account_edge_readout.md) · [Earlier winner audit](crypto-trader-skills/research/new-strategies/marklead_liquidity_readout.md)

Two additional 18-decision positioning windows were frozen before collection. They cover the London and New York opening hours on December 3 and share the existing maximum of one account cohort. A finite observer waits for these public decisions. The execution controller requires valid real-time data and an independently checked private plan before an order. All 38 enrollment, IOC, margin and recovery fixtures passed after adding these schedules. [Times and execution conditions](crypto-trader-skills/research/new-strategies/positioning_session_protocol.md)

At 03:35 UTC the volume-reference rule estimated $0.038 of gross room versus $0.794 required to cover the four-coin round trip. The band-transfer and external absorption rules also declined the second prospective clock. The nine residual decisions through 03:35 produced zero signals, with all 36 phases reconciled by 03:39. The same twenty fully comparable historical baskets had four wins under either original or early profit exits. The delayed early exit worsened combined modeled net P&L by $2.39. The updated research workbook preserves all eight sheets and contains the measured commission split, mark-trigger outlier audit, volume-reference and funding results. [Volume estimate](crypto-trader-skills/research/new-strategies/account_edge_forward_results.json) · [Residual observations](crypto-trader-skills/research/new-strategies/residual_forward_0335_results.json) · [Early exit](crypto-trader-skills/research/new-strategies/basket_lock_readout.md) · [Workbook](crypto-trader-skills/research/new-strategies/strategy-research.xlsx)

The account-eligible window ended at 03:40 UTC with zero signals on all 18 decisions. The authenticated account check at 09:10:23 IST found no open positions or pending orders. In the March transfer test, only one retained and one rejected basket had complete exits after portfolio filters. Both chronological accounts suspended on the same incomplete exit. None of the three desired strategies has qualified on the demo account. [Final window](crypto-trader-skills/research/new-strategies/admission_window3_checkpoint.json) · [March comparison](crypto-trader-skills/research/new-strategies/repricing_transfer_readout.md)

Of 72 Delta book snapshots in that 18-clock window, 43 were already over the three-second age limit when received, three more expired before the joint decision and 26 were fresh. Faster local processing alone could only have rescued the latter three expired books. The forward comparison of the March entry-price filter was frozen before the first of 132 eligible decisions at 04:05 UTC. The first nine earlier residual clocks are excluded. [Public timing evidence](crypto-trader-skills/research/new-strategies/positioning_freshness_results.json) · [Forward registration](crypto-trader-skills/research/new-strategies/repricing_forward_protocol.md)

The public 03:35 entry and 03:45 deadline packets are now final. Each had three usable books. XRP missed the entry check and ETH missed the deadline check. Neither the band nor external absorption rule signaled. The volume-reference rule's $0.03825 forecast remained below its $0.79408 modeled round-trip cost. [Paired book checks](crypto-trader-skills/research/new-strategies/crosslead_v2_forward_final.json) · [Volume and cost](crypto-trader-skills/research/new-strategies/account_edge_forward_results.json)

The catalogue transfer combined the two strategies that had positive after-cost results in both BTC and ETH in both source selection periods. Their combined four-coin vote won two of 25 individually priceable Delta baskets and lost $23.00 after costs. Eighteen other modeled exits were unknown. A separate market-response rule won seven of 101 individually priceable baskets on 20 days, losing $20.17 gross and $104.42 after fees and modeled execution drag. Its 55 additional unpriced exits remain unresolved. Among 98 opportunities with all 16 directions consistently priceable, all 16 fixed choices lost money over each ten-day block. Only 53 opportunities could have been profitable under any direction even with hindsight; that fell to 34 under stressed costs. On seven simultaneous live observation clocks all 28 native quotes showed enough size, but none could rescue a REST leg under the original exchange-clock checks, and the original strategy had zero signals. [Transferred source rules](crypto-trader-skills/research/new-strategies/catalog_blend_readout.md) · [Market-response results](crypto-trader-skills/research/new-strategies/lag_response_readout.md) · [Direction comparison](crypto-trader-skills/research/new-strategies/lag_direction_readout.md) · [Live timing overlap](crypto-trader-skills/research/new-strategies/stream_feasibility.md)

All three registered depth forecasts and ten-minute horizons finished on the finite native tape, with 22,036 records and zero signals. Across 540 observed exit seconds for the two entry clocks where a four-coin position could be priced, every one of 16 possible directions lost after modeled costs. Cost-inclusive best cases were −$0.1873 and −$0.0291. The remaining clock lacked a four-coin entry; strict cross-clock chronology could not confirm an executable basket. Separately, the option-implied-volatility rule produced zero qualifying entries on 480 historical hourly clocks. A fixed ten-month expansion is investigating whether the same rule ever passed its volatility gate in other regimes. The research workbook records the March filter, December quote access and both catalogue and market-response comparisons. [Observed exits](crypto-trader-skills/research/new-strategies/quote_path_readout.md) · [Options study](crypto-trader-skills/research/new-strategies/option_impulse_readout.md) · [Workbook](crypto-trader-skills/research/new-strategies/strategy-research.xlsx)

The fixed volatility and BTC/ETH direction rule was screened at every hour of January–October. Ten of 7,296 decisions signaled, five long and five short across three dates. On those dates the Delta India testnet endpoints returned zero historical one-minute observations in 24 date-by-series queries; 54 narrower or alternate-resolution requests also returned empty. The same endpoint returned all 60 expected bars on a positive control date. No fee-adjusted Delta result can be computed for these ten opportunities. An unconditional paper-research control joins the next 132 residual clocks to measure book availability even when the source abstains, starting December 3 at 04:05 UTC. [All eligible hours](crypto-trader-skills/research/new-strategies/option_census_readout.md) · [Delta history coverage](crypto-trader-skills/research/new-strategies/option_delta_readout.md) · [Prospective book controls](crypto-trader-skills/research/new-strategies/abstention_protocol.md)

##### December 3, 04:24 UTC

The buyer-support filter selected seven of the 65 actual demo baskets. Three won and the combined after-fee loss was $3.1105324. In the subsequent ten-day historical test, the five priceable baskets gained $4.1480, but removing the best produced a $1.1743 loss. Fifty-two clocks passed the signal. The check used only candles closed before the account orders. [Buyer-support test](crypto-trader-skills/research/new-strategies/buyer_support_readout.md) · [Independent verification](crypto-trader-skills/research/new-strategies/buyer_support_checks_readout.md)

On Delta India's public production candles the registered positioning basket lost $18.92 in July and $1.08 in August. The alt basket and the March target-repricing model lost $22.98 and $114.38 on individually priceable baskets. A separately tested peer-dip limit strategy had 79 transferred price penetrations and lost $22.63 in aggregate. Historical modeled fills in the demo chart depended on extreme inferred entry discounts. [Positioning](crypto-trader-skills/research/new-strategies/positioning_public_readout.md) · [Alt basket](crypto-trader-skills/research/new-strategies/alt_public_readout.md) · [March targets](crypto-trader-skills/research/new-strategies/repricing_public_readout.md) · [Limit fills](crypto-trader-skills/research/new-strategies/peer_public_readout.md)

The dual-reference rule had zero eligible four-coin entries in 1,440 clocks. All eight proposals lost on mark endpoints after costs. Three months of funding never covered more than 11.05% of modeled round-trip costs, even using favorable directions in hindsight. Passive quotes could not cover the registered round-trip cost at any observed eligible second. [Cross-venue targets](crypto-trader-skills/research/new-strategies/dual_usd_checks_readout.md) · [Funding](crypto-trader-skills/research/new-strategies/carry_window_readout.md) · [Passive quotes](crypto-trader-skills/research/new-strategies/passive_room_checks_readout.md)

Two of 132 live residual decisions elapsed with zero signals. The abstention collector reported two incomplete entries, one incomplete exit and one exit awaiting its deadline. A publisher chronology correction handles small differences between receipt time and file modification time while retaining both as cutoff requirements. Fourteen regression tests passed. The collectors and the registered prospective positioning windows continue. No new authenticated fills were claimed. [Public decisions](crypto-trader-skills/research/new-strategies/repricing_forward_results.json) · [Coverage](crypto-trader-skills/research/new-strategies/abstention_results.json)

##### December 3, 04:40 UTC

Attribution of all 209 original demo trades showed +$0.51 of spot movement, −$0.12 from change in spot-to-mark basis, −$2.45 in signed fill-to-mark contributions, $21.81 in fees and −$0.03 funding. A recent same-coin cost filter selected 13 baskets with four wins and −$4.30 after costs. Historical 30-minute catalogue comparisons shared the same 42 dates and had zero fully settled repeat winners among 384 rules. [Actual fill comparison](crypto-trader-skills/research/new-strategies/fill_reference_checks_readout.md) · [Catalogue independence](crypto-trader-skills/research/new-strategies/catalogue_uncertainty_readout.md)

The four-coin shock-recovery rule lost $35.86 across 44 measurable production baskets. Opposing large/small BTC taker flows yielded 9 signals from 42.4 million aggregate prints and lost $7.63 across 8 measurable production baskets. The prior-volatility screen identified a higher proportion of large future moves, but past direction lost in both historical periods. Native testnet bid/ask evaluation of that opportunity filter starts on the remaining 129 scheduled clocks at 05:05 UTC. Three of the original 132 decisions have now elapsed without a signal. [Shock](crypto-trader-skills/research/new-strategies/shock_recovery_readout.md) · [BTC flows](crypto-trader-skills/research/new-strategies/btc_print_readout.md) · [Volatility](crypto-trader-skills/research/new-strategies/vol_budget_readout.md) · [Forward protocol](crypto-trader-skills/research/new-strategies/vol_forward_protocol.md)

##### December 3, 04:55 UTC

The original one-day ledger's hindsight ceiling at the same fill prices was 35 winning baskets out of 65 even with independently chosen directions. In the new calendar-premium experiment, the original $136.80 accounts could not finance 298 older production signals. A $1,000 hypothetical balance settled 295 of these standalone cases, with 63 winners and a $505.42 modeled net loss. The contemporary testnet supplied no candles for the two fixed 2025 periods. [Ledger ceiling](crypto-trader-skills/research/new-strategies/payoff_frontier_readout.md) · [Candle availability](crypto-trader-skills/research/new-strategies/holdout_calendar_readout.md) · [Dated futures](crypto-trader-skills/research/new-strategies/calendar_impulse_readout.md) · [Margin sensitivity](crypto-trader-skills/research/new-strategies/calendar_cash_readout.md)

The euro and tokenized-gold consensus produced one strict signal in 135 decisions; it lost $3.08 in the production model and failed the testnet prior-activity check. When the missing identical XRP leg cancels from the shock-recovery control, the modeled candidate had five to six fewer wins across 45 offers, although its relative dollar result was $3.68 better. All 266 previously frozen R6 signals were separately tested with the volatility screen: 262 were retained, with no improvement supporting a change to the account experiment. [Dollar references](crypto-trader-skills/research/new-strategies/dollar_anchor_readout.md) · [Paired controls](crypto-trader-skills/research/new-strategies/offer_comparison_checks_readout.md) · [R6 overlay](crypto-trader-skills/research/new-strategies/positioning_vol_readout.md)

All three elapsed unconditional quote pairs were incomplete or late. A read-only authenticated demo check found zero margined positions and zero pending/open orders. The next volatility comparison starts at 05:05 UTC; the first time-eligible R6 London and New York clocks are 08:05 and 14:25 UTC. Only the private controller can submit an enrolled demo order. The paper account has zero new verified trades for these candidates. [Execution handoff](crypto-trader-skills/research/new-strategies/positioning_session_handoff.md) · [Native forward comparison](crypto-trader-skills/research/new-strategies/vol_forward_readout.md) · [CPI content registration](crypto-trader-skills/research/new-strategies/inflation_execution_protocol.md)

##### December 3, 05:02 UTC

The first-published headline and core CPI changes yielded 11 signals from 22 releases. For the original cash and one-minute delay the 2026 production replay priced three baskets, with zero winners, gross +$0.52140 and net −$1.95179. The corresponding date-matched placebos lost $3.95824. The original cash model priced no testnet basket in either year. The audit reconstructed 704 source responses, 7,598 candles, all 16 period/venue/arm paths and 336 trade legs. No demo order was sent. [Initial data](crypto-trader-skills/research/new-strategies/inflation_vintage.md) · [Payouts and controls](crypto-trader-skills/research/new-strategies/inflation_execution_readout.md)

The follow-up used five-second native Delta candles for the same 11 directed releases. The 44 BTC/ETH event-window responses were empty, SOL/XRP and marks were unsupported, and four BTC/ETH positive-control responses yielded 531 candles. No event was measurable at the three registered delays. [Archived responses, controls and audit](crypto-trader-skills/research/new-strategies/inflation_latency_readout.md)

##### December 3, 05:05 UTC

At the first of 129 forward volatility observations, prior trade volume was insufficient and only XRPUSD supplied an eligible entry quote. This was also the fourth of 132 residual clocks, all without a signal. The ten-minute exit was still ahead, and no account order or P&L arose. The residual, unconditional and volatility snapshots all replayed offline. [Native observation](crypto-trader-skills/research/new-strategies/vol_forward_results.json) · [Quote coverage](crypto-trader-skills/research/new-strategies/abstention_results.json) · [Decisions](crypto-trader-skills/research/new-strategies/repricing_forward_results.json)

##### December 3, 05:16 UTC

Four residual clocks and their exits have now elapsed without a signal or a fully priced basket. Across their eight quote sets even instantaneous delivery of the same snapshots would not yield a common three-second freshness window. An authenticated testnet read returned zero open/pending orders and zero margined positions. [Quote timing](crypto-trader-skills/research/new-strategies/book_clock_room.md) · [Future R6 demo admission](crypto-trader-skills/research/new-strategies/r6_operability_check.md)

The chronological two-interval trend model lost $20.75 in July, and its August $4.29 gain reversed to a $0.34 loss under stress. The three-peer model's later 1,440 clocks supplied a single production settlement, net −$0.83953; the demo entry had zero SOL volume. A prior-only score reconstructed from 55 historical ledger versions found 3/11 selected versus 3/13 other baskets could cover fees under the best common hindsight direction. Goal remains zero of three verified profitable demo strategies. [Trend](crypto-trader-skills/research/new-strategies/trend_room_readout.md) · [Peer contrast](crypto-trader-skills/research/new-strategies/breadth_gap_checks_readout.md) · [Later transfer](crypto-trader-skills/research/new-strategies/breadth_transfer_readout.md) · [Original ledger](crypto-trader-skills/research/new-strategies/frontier_predict_readout.md)

The frozen positioning rule produced signals on 4/14 London dates and 11/14 New York dates. Of 62 standalone historical proposals, only 14 had full modeled settlements, 4 winners and −$12.42 after costs, with 9 other unknown exits. Current admission still requires a timely registered receipt, four executable books and fresh private risk checks. [Daily observations and sources](crypto-trader-skills/research/new-strategies/r6_clock_history_readout.md)

##### December 3, 05:35 UTC

All 62 R6 signals lost $40.88 after modeled production costs, with 21 winners and positive gross of $8.11. Nine native basket exits still lack evidence for 10 of their SOL/XRP legs. A single original cohort would have encountered an unknown first exit. The pullback selection failed across blocks. The historical independent-day rule declined 123 later offers; without it, the 112 priced production baskets lost $90.22. [R6 comparison](crypto-trader-skills/research/new-strategies/r6_session_transport_readout.md) · [Native deadlines](crypto-trader-skills/research/new-strategies/r6_exit_trace_readout.md) · [First opportunities](crypto-trader-skills/research/new-strategies/r6_first_offer_readout.md) · [Pullback](crypto-trader-skills/research/new-strategies/position_pullback_readout.md) · [Separate-day recurrence](crypto-trader-skills/research/new-strategies/renewal_pattern_readout.md)

The research host clock lagged two time providers by about 224 ms. An independent 80-second native capture produced 41 usable four-book clocks out of 70 after contemporaneous offset bounds, versus zero without them. No old study or account admission changed. A single 10-minute paired public executable-price diagnostic was registered before its 05:35 clock; entry 05:35:30 and exit 05:45:30 UTC. The six original elapsed residual clocks generated five abstentions and one unavailable decision. [NTP](crypto-trader-skills/research/new-strategies/observer_clock_readout.md) · [Matched live books](crypto-trader-skills/research/new-strategies/aligned_books_readout.md) · [Prospective pair](crypto-trader-skills/research/new-strategies/aligned_pair_protocol.md)

##### December 3, 05:43 UTC

At fixed prices the R6 production cohort could cover 1.4739 bp per side on average and required below 0.5751 bp for a strict majority of winners. A delayed basket exit changed wins from 21 to 24 on 62 identical entries but increased the loss from $40.88 to $42.11. An independently verified option-premium rule using 10,958 historical prints lost $5.17 on its first five production baskets and gained $1.31 on its single later basket. No account orders. The failed BTC mark request at 05:35 returned the complete history only 209.72 seconds after expiry, giving a below-cost retrospective result. [Cost hurdle](crypto-trader-skills/research/new-strategies/r6_cost_hurdle_readout.md) · [Early exits](crypto-trader-skills/research/new-strategies/r6_exit_lock_readout.md) · [Options](crypto-trader-skills/research/new-strategies/option_flow_readout.md) · [Delayed receipt](crypto-trader-skills/research/new-strategies/residual_gap_readout.md)

##### December 3, 05:46 UTC

The prospective ten-minute test captured 29,107 public records. Three of four symbol books passed at both endpoints. ETH exceeded the three-second freshness limit at entry (4.030264 seconds) and exit (3.898156 seconds). An independent reconstruction confirmed the result across all timing variants. The original signal lacked its BTC mark input. No four-leg entry, exit P&L or private fill was established. Six of 132 original residual decisions have elapsed (five abstentions, one unavailable). The goal stands at **0/3** strategies qualified. [Results](crypto-trader-skills/research/new-strategies/aligned_pair_results.json) · [Independent checks](crypto-trader-skills/research/new-strategies/aligned_pair_checks.py) · [Next eligible session](crypto-trader-skills/research/new-strategies/positioning_session_handoff.md)

##### December 3, 05:57 UTC

A 336-clock spot jump experiment yielded three signals, none affordable or active on all four markets. Reversing the weakest planned leg lost more than actual longs in seven comparable ledger baskets and more in the 52 priced baskets on the next ten market dates. The calibrated public development clock briefly had all four fresh quotes but lost entry eligibility one second later. Two independent-of-design public captures were registered for 06:05 and 06:20 UTC. Read-only testnet account check found zero positions and orders. No new campaign fills. [Jump reversal](crypto-trader-skills/research/new-strategies/jump_recovery_readout.md) · [Ledger polarity](crypto-trader-skills/research/new-strategies/ledger_polarity_readout.md) · [Queued execution](crypto-trader-skills/research/new-strategies/quote_queue_readout.md)

##### December 3, 06:09 UTC

Across 30 held-out seasonal evaluation days, only two of 36 residual ideas survived and neither could enter on testnet. Three ridge signals across 2,160 timestamps duplicated all-long; one testnet basket settled at a loss. The prior-auction demand direction lost at all four priceable production clocks and both priceable demo clocks. In a separate 05:35 development recording two overlapping market paths could cover base expenses for a hindsight short; neither supplied the causal four-coin signal. The unchanged private market reader saw zero complete four-coin freshness passes in three current snapshots. At the new 06:05 clock the public four-coin quote and attempted entry were both eligible, but the prior book needed for direction was incomplete. The prospective exit is pending. [Seasonal](crypto-trader-skills/research/new-strategies/seasonal_room_transfer_readout.md) · [Ridge](crypto-trader-skills/research/new-strategies/ridge_forecast_readout.md) · [Treasury](crypto-trader-skills/research/new-strategies/treasury_demand_readout.md) · [Book analysis](crypto-trader-skills/research/new-strategies/quote_opportunity_readout.md) · [Current market reads](crypto-trader-skills/research/new-strategies/r6_quote_latency_readout.md)

##### December 3, 06:19 UTC

The independently frozen volatility source was all short at 06:05. An after-the-fact combination with the separately frozen quote queue would have returned +$2.12184 base or +$1.74336 stress; all-long at the same executable sides was −$3.97736. There was no original local pre-entry witness for this combination and no order. Three public confirmation slots are registered before their results (06:20, 06:35, 07:05 UTC). Witness the receipt at +12 seconds. Five-product rotation did not rescue later sample results (2/9 on production, zero native settlements), and the balanced read-order comparison yielded no eligible four-coin snapshot under either method. [Discovery and rules](crypto-trader-skills/research/new-strategies/vol_queue_protocol.md) · [Five-product results](crypto-trader-skills/research/new-strategies/jump_roster_readout.md) · [Read scheduling](crypto-trader-skills/research/new-strategies/r6_quote_schedule_readout.md)

</details>

### Findings, implementation and verification

<details>
<summary>Can a volume-supported transaction price improve four-coin execution?</summary>

Original file · [account_edge_readout.md](crypto-trader-skills/research/new-strategies/account_edge_readout.md)

**The entry-price check avoided six modeled losing baskets. The directional strategy still lost before fees and after fees.** Keep the check as a research finding and keep this strategy out of demo trading. The historical dates were used in other project studies. No account orders were placed. [Registered rule](crypto-trader-skills/research/new-strategies/account_edge_protocol.md) · [Historical results](crypto-trader-skills/research/new-strategies/account_edge_history.json)

The workbook's VWAP and volume-weighting strategies 1049, 3000 and 5503 lost after costs on BTC and ETH in both Binance catalogue periods. Their lesson here was to test execution price explicitly. Every 15 minutes within the registered hourly slots, the new rule estimates a coin's recent transaction-price reference using the volume-weighted median of positively traded Delta minute closes. It estimates that half the distance to that level closes within ten minutes, proposes buying below the reference or selling above, then recalculates the signed opportunity using the entry price. If the four-coin basket's remaining expected gain no longer covers 17.8 basis points in round-trip costs, it declines entry. The test fixed the estimator, one-half assumption, timing and costs before calculating strategy outcomes. A minute close with the entire minute's reported volume is an approximation to transaction-level weighting. [Catalogue records](crypto-trader-skills/research/delta-pine-liquid-replay.json) · [Decision rule](crypto-trader-skills/research/new-strategies/account_edge_signal.py)

| Historical four-coin result | November 11–20 UTC | November 22–December 1 UTC |
|---|---:|---:|
| Scheduled clocks | 720 | 720 |
| Signals before repricing | 57 | 34 |
| Standalone baskets rejected by repricing | 5 | 1 |
| Counterfactual net on those rejections | −$11.6713 | −$6.3976 |
| Repriced standalone baskets modeled / net winners | 14 / 5 | 13 / 4 |
| Entered standalone baskets with unknown exit | 9 | 0 |
| Standalone modeled gross | −$4.5153 | −$6.5127 |
| Standalone fees / execution allowance | $8.0146 / $4.0752 | $6.8323 / $3.4740 |
| Standalone modeled net / stressed net | −$16.6052 / −$22.6501 | −$16.8190 / −$21.9722 |
| Standalone always-long net at the same priced clocks | −$0.1334 (14) | −$7.8518 (13) |
| Sequential account known closes / net / stressed net | 3 / −$2.0781 / −$3.5004 | 13 / −$16.8190 / −$21.9722 |
| Sequential account terminal P&L | Unknown | −$16.8190 |

Each standalone basket starts from the same illustrative cash to measure its individual feasibility. Across those 27 fully priced baskets the candidate won 9, gross was −$11.0280 and modeled net was −$33.4242. Adding the six rejected baskets back would give −$51.4931 on 33 known observations; nine unresolved exposures would still have unknown outcomes. All six rejected baskets happened to lose. The small retrospective sample does not establish that the check raises future win probability. Because the accepted trades already lost before trading costs, eliminating fees would not make this sample profitable. [Per-clock decisions and alternatives](crypto-trader-skills/research/new-strategies/account_edge_history.json)

For a sequential $136.80 research account the earlier block suspended after an entered basket lacked a positive-volume SOL deadline minute. Forty-eight later signals therefore remained unentered by that account. The later block completed all modeled exits, had seven active UTC dates, ended at $119.9810 and had a realized peak-to-trough drawdown of $17.7802. Both periods used exactly three contracts per coin, 5× maximum leverage, 80% margin allocation, fee-inclusive $10 leg and $30 IST-day risk gates, one-minute mark-triggered stops/targets and ten-minute deadlines. Historical entry and exit bars had to report at least three contracts; their total volume cannot prove that the entire quantity was available at the candle's opening price. [Account and standalone replay](crypto-trader-skills/research/new-strategies/account_edge_replay.py)

Across all 91 original signals the fee-adjusted mark endpoint was positive 32 times, with −$67.5336 combined. Always-long won 33 times and totaled −$47.3521. The mirror won 24 times and totaled −$83.0812. On four sealed native bid/ask recordings during December 2–3, 12 scheduled clocks were covered. Five had a complete entry book, six a complete deadline book and three had both. Eleven decisions lacked a positive-volume last feature minute across all coins and one failed the projected-cost check. This yields zero native-quote-priced trades. [Native book audit](crypto-trader-skills/research/new-strategies/account_edge_books.json)

An independent verifier recomputes all 1,440 signal or veto results and every matched endpoint from a portable extract of reported prices and volume. It checks repricing, chronology, minimum size, leg fees, execution costs and aggregate outcomes across 616 leg calculations including both controls and repeated account/standalone observations. Run `python -B account_edge_verify.py` beside the historical results and the extract. [Independent verifier](crypto-trader-skills/research/new-strategies/account_edge_verify.py) · [Portable public-market input](crypto-trader-skills/research/new-strategies/account_edge_evidence.json.gz)

At the blind December 3, 03:35 UTC clock, the decision was sealed 38.44 seconds before entry. Across three contracts per coin, the estimated gross move was **$0.03825 against $0.79408 of costs**. BTC, ETH, SOL and XRP respectively had 30, 24, 14 and five active minutes in the reference calculation. The rule declined entry, and the separately recorded entry book also failed the four-coin freshness/depth requirement. This adds one prospective decision and zero trades. [Registration](crypto-trader-skills/research/new-strategies/account_edge_registration.json) · [Forward decision](crypto-trader-skills/research/new-strategies/account_edge_forward_results.json) · [Original public receipts](crypto-trader-skills/research/new-strategies/account_edge_forward_evidence.json.gz)

</details>

<details>
<summary>Current testnet quotes after checking both clocks</summary>

Original file · [aligned_books_readout.md](crypto-trader-skills/research/new-strategies/aligned_books_readout.md)

From 05:27:15 to 05:28:35 on December 3, 2026 (nominal host UTC), one public WebSocket connection recorded 3,178 BTCUSD, ETHUSD, SOLUSD and XRPUSD top-of-book updates. On the 70 prespecified whole-second decisions after warm-up, the unadjusted host clock placed all 280 latest publications after their recorded local receipt. This made **0/70** four-coin books usable.

Two ordinary NTP sources measured the host before and after recording. Taking the hull of the two source intersections and adding a 500-ppm allowance for the entire run plus 1 ms at each side gave a conditional UTC-minus-host range of **+157.07 to +289.74 ms**. Requiring every offset in this range to support the chronology and three-second maximum age gave **41/70** simultaneous four-coin books. XRP passed 70/70, BTC 69/70, SOL 68/70 and ETH 42/70. The remaining 31 individual failures consisted of 30 stale exchange updates and one exchange-chronology violation. No book or account was changed.

The after-run clock samples were available only after the 70 decisions, so this is a retrospective calibration of a prospective recording. Its conclusions assume the stated clock drift, no hidden time step and exchange timestamps on the expected UTC basis. These are displayed top-of-book measurements, neither proof of executions nor a win rate. The portable evidence contains all received book and control rows plus original recorder chunk hashes. [Protocol](crypto-trader-skills/research/new-strategies/aligned_books_protocol.md) · [Replayable evidence](crypto-trader-skills/research/new-strategies/aligned_books_evidence.json.gz) · [Decision results](crypto-trader-skills/research/new-strategies/aligned_books_results.json)

</details>

<details>
<summary>December 3, 2026 quota-handling correction</summary>

Original file · [aligned_pair_operational_note.md](crypto-trader-skills/research/new-strategies/aligned_pair_operational_note.md)

The project's 15% reserve applies during this registered capture. If an applicable reported quota reaches the threshold while the capture is running, verify the live collector and recorder identities against their checkpoint, source, run directory and invocation. Stop those goal-owned processes promptly and checkpoint the verified prefix, most recent original decision if available, incomplete phase(s), source hashes and remaining steps. Publish missing windows as missing. A normal or early stop does not authorize a replacement clock, rerun or extra order. This supersedes the operational sentence about waiting for automatic recorder termination in the frozen protocol. The clock, market data choices, thresholds and scoring are unchanged.

The durable local checkpoint is `F:/Trade-research-scratch/aligned-pair-0535/checkpoint.json`. Its wrapper PID and recorder PID identify candidates only; verify that their executable, frozen slot and source script match before stopping. There may also be a Windows virtual-environment launcher parent for the same wrapper. The local Node status contains start, nominal termination time, recorded counts and sealed chunk hashes. The publisher accepts only a complete normal capture; interrupted or unavailable phases must explicitly report incomplete evidence.

</details>

<details>
<summary>Four-coin books at the 05:35 UTC residual decision</summary>

Original file · [aligned_pair_readout.md](crypto-trader-skills/research/new-strategies/aligned_pair_readout.md)

On 3 December 2026, the ETHUSD book exceeded the registered three-second publication age at both fixed measurement times. BTCUSD, SOLUSD and XRPUSD passed at both times using the clock corrections available before each measurement. The four-coin entry and exit therefore have no executable portfolio price under the registered model.

| Public Delta India testnet book | Age at 05:35:30 UTC (ms) | Age at 05:45:30 UTC (ms) |
|---|---:|---:|
| BTCUSD | 420.394 | 1,639.301 |
| ETHUSD | 4,030.264 | 3,898.156 |
| SOLUSD | 486.407 | 2,754.402 |
| XRPUSD | 445.410 | 438.421 |

The original signal receipt independently reported seven of eight inputs and an incomplete response. It supplied no trade direction. Always-long could be evaluated for book availability. It failed on ETH. No P&L can be assigned to the strategy, its reverse, always-long, or any of the 16 four-coin direction combinations. There were zero research orders.

The recorder ran for 680 seconds on one connection and sealed four chunks containing 29,107 records, including 27,122 book updates. At entry the Google and Microsoft timing samples collected in advance supported a host clock adjustment of +195.519 to +256.672 ms under the registered drift allowance. At exit the corresponding interval was +198.043 to +260.201 ms. The test considered every plausible book at each endpoint. The later timing samples agreed with the earlier bounds and produced the same portfolio exclusions. The age calculation assumes the exchange timestamps use UTC and reflect publication in the documented sequence.

The earlier short recording showed that correcting host timing could recover four fresh books at 41 of its 70 measurement times. This ten-minute pair addresses a different question. ETH was already stale on the exchange publication clock at both fixed endpoints. Two observations cannot establish how frequently that happens. [Earlier recording](crypto-trader-skills/research/new-strategies/aligned_books_readout.md)

The publisher and independent verifier both replay the sealed evidence offline. Run `python aligned_pair.py` and `python aligned_pair_checks.py` from this directory. The independent verifier reproduced all six phase and timing-method classifications, the 24 symbol-level selections and the quote extrema. [Frozen protocol](crypto-trader-skills/research/new-strategies/aligned_pair_protocol.md) · [Portable evidence](crypto-trader-skills/research/new-strategies/aligned_pair_evidence.json.gz) · [Numerical results](crypto-trader-skills/research/new-strategies/aligned_pair_results.json) · [Independent checks](crypto-trader-skills/research/new-strategies/aligned_pair_checks.py)

</details>

<details>
<summary>BTC-confirmed four-altcoin test</summary>

Original file · [alt_anchor_readout.md](crypto-trader-skills/research/new-strategies/alt_anchor_readout.md)

Replacing BTC with DOGE increased the number of signals affordable at the reference marks from 46 of 71 to 71 of 71. It did little for access to trading prices. Only one four-coin basket had a measurable entry and exit under the registered rules. The candidate does not qualify for the paper loop.

Each basket held three Delta contracts apiece of ETH, SOL, XRP and DOGE. This represented 0.03 ETH, 3 SOL, 3 XRP and 300 DOGE. BTC supplied a signal from its Binance spot and perpetual markets. Both needed to move in the same direction, and the four alts needed to lag that move by more than the stressed trading cost. The signal used only bars completed five minutes or more before entry. Each block started with $136.80, with 5× maximum leverage, an 80% margin budget, $10 maximum planned risk per coin and a $30 daily loss limit. Funding transfers, historical order queues and synchronized order-book depth were not observed. [Frozen design](crypto-trader-skills/research/new-strategies/alt_anchor_protocol.md) · [Public contract terms](crypto-trader-skills/research/new-strategies/rotation_five_receipts.json)

| Result | March 16–29, 2026 | November 11–24, 2026 |
|---|---:|---:|
| Scheduled decision times | 1,008 | 1,008 |
| BTC spot and perpetual shock confirmed | 191 | 258 |
| Four-alt catch-up condition met | 38 | 33 |
| Alt basket within margin at prior marks | 38/38 | 33/33 |
| BTC/ETH/SOL/XRP within margin on the same signals | 13/38 | 33/33 |
| Median required margin and fee reserve, alt basket | $73.48 | $58.84 |
| Median required margin and fee reserve, BTC basket | $110.30 | $93.74 |
| Missing an active prior trade minute, independent opportunities | 35 | 31 |
| Fewer than three contracts at one or more entries after planning | 2 | 1 |
| Passed entry checks but exit unmeasurable | 1 | 0 |
| Complete independent four-coin baskets | 0 | 1 |
| Sequential modeled account net after fees and execution cost | Unknown | +$1.03717 |
| Sequential drawdown on completed basket closes | Unknown | $0.00 across one close |

On March 19 at 16:05 UTC, a long basket passed the entry checks. At exit the SOL minute had fewer than three reported contracts and DOGE lacked an active trade at the ten-minute deadline. The sequential account consequently suspended before the next 23 signals. Terminal P&L and drawdown are unknown. The independent opportunity count above continued examining every scheduled signal with a fresh starting balance.

On November 14 at 15:20 UTC, one short basket met the conditions. Gross price P&L was +$1.57050, estimated fees were $0.35355 and modeled execution cost was $0.17977. Net was +$1.03717, or +$0.77051 at 1.5× the combined costs. SOL contributed +$0.91034 to base net. Both the always-long and reversed control were long on this occasion and returned −$2.10383 each on the same trade candles. One modeled winner cannot establish the next trade's win probability. No exchange orders were submitted. [Per-leg observations and control results](crypto-trader-skills/research/new-strategies/alt_anchor_results.json)

The directional evidence across all signal times was weaker. Charging the identical base costs against the ten-minute change in Delta marks gave the following cumulative hypothetical results. These measurements use price references, ignore intrawindow protective exits and do not demonstrate tradability.

| Ten-minute costed mark comparison | March (38 signals) | November (33 signals) |
|---|---:|---:|
| Candidate net; positive signals | −$29.34 (9/38) | −$9.65 (8/33) |
| Always-long net; positive signals | −$39.84 (7/38) | −$9.00 (7/33) |
| Reversed net; positive signals | −$20.17 (12/38) | −$25.46 (5/33) |

DOGE most often lacked an active planning minute, at 29 of the 35 affected March signals and 28 of 31 in November. For XRP these counts were 24 and 13, for SOL 11 and 16, and for ETH 2 and 6. Multiple coins can be inactive at the same time. The isolated November winner and improved budget fit do not outweigh the sparse four-leg price evidence and negative reference-price result in both periods.

The two blocks do not overlap. Other studies had already examined these dates before this candidate was registered. The input capsule retains the selected market observations and source receipts from 252 Delta candle requests across the two blocks. Official Binance spot and futures archives were checksum-verified. November spot used official daily archives, including the warm-up date, because the monthly checksum was unavailable at collection. The independent checker reconstructs 2,016 decisions, 449 confirmations, 71 signals and 36 candidate/control leg outcomes including incomplete exits. [Observation capsule](crypto-trader-skills/research/new-strategies/alt_anchor_inputs.json.gz) · [Independent checker](crypto-trader-skills/research/new-strategies/alt_anchor_verify.py) · [Official Binance archive documentation](https://github.com/binance/binance-public-data) · [Delta candle documentation](https://docs.delta.exchange/#get-historical-ohlc-candles)

</details>

<details>
<summary>Repricing the 71 frozen altcoin signals on Delta India production</summary>

Original file · [alt_public_readout.md](crypto-trader-skills/research/new-strategies/alt_public_readout.md)

On the same 71 signals, the public production market provided enough trade data to price 42 complete four-coin baskets. Ten of the 42 earned money after costs (23.8%). The combined modeled result was **+$1.56 gross, −$22.98 after costs and −$35.26 at stressed costs**. Both periods lost money after costs. The demo strategy stays unqualified. These are conditional historical simulations of formerly observed signals. No account placed orders. [Original demo evidence](crypto-trader-skills/research/new-strategies/alt_anchor_readout.md) · [Frozen transfer design](crypto-trader-skills/research/new-strategies/alt_public_protocol.md)

| Independent opportunity with $136.80 starting cash | March 16–29, 2026 | November 11–24, 2026 |
|---|---:|---:|
| Frozen signals | 38 | 33 |
| Inactive prior trade minute on one or more coins | 7 | 3 |
| Less than three reported contracts at one or more entry minutes | 8 | 4 |
| Accepted entry with an unknown four-coin exit | 3 | 4 |
| Complete production baskets | 20 | 22 |
| Positive after costs | 3/20 (15.0%) | 7/22 (31.8%) |
| Gross | −$5.14980 | +$6.70980 |
| Fees and additional execution allowance | $8.60018 and $4.37297 | $7.67089 and $3.90045 |
| Base net | **−$18.12296** | **−$4.86154** |
| Net with 1.5× costs | −$24.60953 | −$10.64720 |
| Complete demo baskets on the same signals | 0 | 1 |

Some comparison-direction exits also lacked sufficient trade volume. Among the 19 jointly priced March observations the candidate returned −$14.57, always-long −$13.69 and reversed −$10.77. Across 21 comparable November observations these were −$7.58, −$5.47 and −$15.17, respectively. The same candidate time and admissions are used for both controls. Across all signals, the production ten-minute mark comparison yielded −$30.74 in March (6/38 positive) and −$9.77 in November (11/33); the original same-clock demo marks yielded −$29.34 and −$9.65. The one common fully priced trade-candle basket was the November 14 15:20 UTC short, +$1.03717 demo and +$0.35896 production. [Individual clocks, legs and controls](crypto-trader-skills/research/new-strategies/alt_public_results.json)

In the chronological account replay, March had seven complete closes before suspension (3 wins, +$0.51660 total, $3.17358 observed close-to-close drawdown). November had one close before suspension (a $0.34027 loss and $0.34027 observed drawdown). The first unresolved entries were March 19 at 16:05 UTC and November 11 at 23:35 UTC. On both dates DOGE lacked an active deadline trade. The remaining 23 and 29 signal times were therefore suspended. Both accounts have unknown terminal P&L and drawdown. The independent opportunity table resets capital per signal to measure data availability and directional economics across all dates.

**What was priced.** The public India production API confirmed vanilla USD-quoted and USD-settled perpetuals. Contract multipliers and tick sizes matched the demo metadata for ETH (0.01 and 0.05), SOL (1 and 0.0001), XRP (1 and 0.0001), and DOGE (100 and 0.000001). Three contracts represented 0.03 ETH, 3 SOL, 3 XRP and 300 DOGE. Four contemporaneous product-definition responses at collection and 184 unauthenticated historical candle responses identify the inputs. All four products launched in 2024. The exchange's current definitions cannot independently establish that terms and fees were identical on every historical date. Candle volume is a whole-minute check: it does not show the depth available at the exact opening price. No hourly funding boundary occurred during a study holding interval. [Public market data and product receipts](crypto-trader-skills/research/new-strategies/alt_public_inputs.json.gz) · [Delta historical candles](https://docs.delta.exchange/#get-historical-ohlc-candles)

An independent implementation reproduced the clock, direction, mark movement, admissible leverage and protected prices using the source receipts. It checked 708 candidate/control leg decisions across both accounting views, including missing exits, and reconciled fees, stressed results and drawdown. The 708 decisions repeat shared market paths; the largest independently priced candidate sample is 42 baskets. [Verification](crypto-trader-skills/research/new-strategies/alt_public_verify.py)

</details>

<details>
<summary>Does taking a basket profit early improve net returns?</summary>

Original file · [basket_lock_readout.md](crypto-trader-skills/research/new-strategies/basket_lock_readout.md)

**The early exit produced four winning baskets on 20 opportunities observable under both exit methods. The original exit also produced four.** Across those 20, the earlier exit lost $37.10 after costs versus $34.71 for the original. The first ten-day block accounted for the $2.39 deterioration. In the second block the eight paired outcomes were identical. These are historical minute-price simulations. [Frozen amendment](crypto-trader-skills/research/new-strategies/basket_lock_protocol.md) · [Per-opportunity outcomes](crypto-trader-skills/research/new-strategies/basket_lock_results.json)

Across 36 fixed-entry proposals the amended method priced three early exits. Twelve potential early exits lacked an adequately active traded minute on one or more legs. In the first sequential simulated account an unknown exit suspended both policies before they could differ. In the second the early-exit account had one $0.0354 modeled winner before an unknown exit suspended it. Its sole priced basket lost $0.3579 under stressed costs. The original account priced 13 baskets in that period. Comparing a single early result to all thirteen would overstate the benefit. [Underlying fixed-entry study](crypto-trader-skills/research/new-strategies/account_edge_readout.md)

| UTC period | Fixed-entry proposals evaluable for the exit rule | Known amended outcomes | Known amended wins | Amended net, known only | Unresolved amended outcomes | Same clocks priced under both |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| November 11–20 | 23 | 13 | 4 | −$18.94 | 10 | 12 |
| November 22–December 1 | 13 | 8 | 1 | −$17.77 | 5 | 8 |

The strictly delayed exit avoids using the profit-triggering minute's close as a fill. An independent calculation recovered each eligible trigger from completed mark candles, checked all 12 missing exit windows, and recomputed the three priced early exits from the subsequent public trade opens. An active candle with three units of volume does not establish the quantity available at its first price. This test provides no evidence to change the demo account's exit policy. [Scorer](crypto-trader-skills/research/new-strategies/basket_lock.py) · [Independent check](crypto-trader-skills/research/new-strategies/basket_lock_checks.py)

</details>

<details>
<summary>Round 4 book audit · time alignment, coverage and costs</summary>

Original file · [book-audit.md](crypto-trader-skills/research/new-strategies/book-audit.md)

The historical score reproduced exactly from all 23 sealed public input chunks, including the file hashes, decision counts and zero simulated fills. **Only 31 of 504 eligible symbol decisions had the complete one-minute history.** Every one of those 31 had enough current displayed contracts on both sides and a sufficiently narrow spread. The remaining exclusions came from missing signal conditions and insufficient projected movement after buying the ask or selling the bid. [Historical score](crypto-trader-skills/research/new-strategies/book-historical.json) · [Frozen rules](crypto-trader-skills/research/new-strategies/executable_book_rules.py)

#### Date and evidence scope

The historical files are labeled 19 November by archive directory. Their actual received range was **19 November 2026 18:30:01 UTC to 20 November 08:34:59 UTC**, or **20 November 00:00:01–14:04:59 IST**. The 209-trade workbook day was **19 November IST**, and the earlier registered four-READY prospective period begins **20 November IST**. These book records are a historical feasibility sample overlapping the calendar of the earlier prospective study. The identities and interval recorded in the file manifest establish the input independently of the directory label. [Prior calendar and ledger](crypto-trader-skills/research/workbook-analysis-2026-12-03.md)

The two finalized December chunks available for this audit spanned 2 December 19:28:14–19:34:59 UTC. The first is the original snapshot's public input with an identical SHA-256. The two-chunk aggregate digest is `914dbdf1c8311c9986463a9940f243ae78903f59b9b85b422aef2ef4249ae7f2`, defined as SHA-256 of the concatenated sorted individual lowercase hexadecimal hashes. The same digest for the 23 historical chunks is `7d25f3fe23a5d6afc2d9deb65593db02fbbc7d8efbcfa797f46ac9419e4c2994`. No open chunk or private account event entered either score. Subsequent forward files may expand the observation count. [Original forward snapshot](crypto-trader-skills/research/new-strategies/book-forward-snapshot.json)

#### Clock and connection verification

For each candidate decision I independently reconstructed the last received book and mark at each sampled second using the raw event arrays. Each selected event's receipt was at or before the sample time. Both receipt age and exchange-event age were between zero and three seconds. Every returned merged price matched the selected raw fields and both inputs had the same connection identifier. Historical best bid was the first bid level and best ask was the stored ask record. The indexed book exchange clock uses the archived book-update timestamp. Separate metadata records the server publication time.

A controlled sequence separately exercised a future receipt, a future exchange timestamp on a received message, a receipt exactly at the sampling instant, a stale observation and an unequal book/mark stream. Each unavailable case was rejected. The as-of selector uses the latest retained received event, which can conservatively suppress a sample when its exchange clock is ahead. A same-stream requirement also spans all 61 sampled seconds and the execution path. A one-second sample can carry the same valid mark from a previous second. In the 31 complete historical windows the 61 rows represented 30–31 distinct mark updates and 60–61 distinct book updates. They are 61 time samples, not 61 independent price innovations. [Input adapter](crypto-trader-skills/research/new-strategies/book_inputs.py) · [Replay engine](crypto-trader-skills/research/new-strategies/book_replay.py)

#### Signal attrition

| Stage | Historical sample | First two finalized December chunks |
| --- | ---: | ---: |
| Fifth-minute portfolio decisions | 168 | 1 |
| Funding-boundary decisions excluded | 42 | 0 |
| Eligible symbol decisions | 504 | 4 |
| Complete same-stream 61-second inputs | 31 | 1 |
| Passed current depth and spread veto | 31 | 1 |
| Mark-led direction before projected cost gate | 17 | 1 |
| Mark-led direction after projected cost gate | 0 | 0 |
| Two quote-refill cycles before testing costs | 0 | 0 |
| Depth breakout with imbalance and mark confirmation before testing costs | 1 | 0 |
| Depth breakout after projected cost gate | 0 | 0 |

The historical complete-window counts were BTC 14, ETH 0, SOL 5 and XRP 12. Historical ETH had 5,408 of its 13,228 input book updates rejected at receipt by the clock filter; that count does not alone explain all its missing windows. The sole complete December window was XRP. Historical current spreads ranged from 0.079 to 5.193 bp, median 2.413 bp. That December XRP spread was 5.315 bp. Both were inside the 8.9 bp cap.

For each mark-led trigger, compare its projected exit on the executable side of the mark to the actual entry side for each of the three required seconds. Take the weakest of those gross projected gains per trigger. Across the 17 historical candidate directions its median was **−3.386 bp** and its best was **+0.036 bp**. The single depth breakout projected **+6.608 bp** before the two-leg cost hurdle of approximately 17.8 bp. The one December mark-led trigger's weakest projection was **−4.431 bp**. Relaxing only the spread cap would leave these sampled decisions flat. Four simultaneous eligible signals, whole-basket performance and a live win rate are unmeasured in these samples.

</details>

<details>
<summary>Can a faster collector recover these same four books?</summary>

Original file · [book_clock_room.md](crypto-trader-skills/research/new-strategies/book_clock_room.md)

The original native observer takes one snapshot per coin at a fixed entry and exit. Its funding, three-second recency, displayed size and simultaneous-four-coin rules remain authoritative. This diagnostic explains missing outcomes. The first seven recorded snapshot sets have already been inspected. Apply this same calculation to future sets without altering entry/exit times or the running collector. [Original control and tests](crypto-trader-skills/research/new-strategies/abstention_protocol.md)

At the recorded decision time replicate the original four-book eligibility exactly. Compare it with two diagnostics using the identical four returned snapshots. (1) The earliest time all actual responses had arrived is the latest local receipt. Removing subsequent local processing delay can only help after that instant. (2) Imagine instantaneous delivery and processing. The earliest that the last exchange update could be known is the greater of the scheduled time and the latest of the four exchange timestamps. The last possible eligible time is the smaller of the scheduled deadline and the oldest exchange timestamp plus three seconds. A window exists if the earliest time is at or before the last eligible time. All four prices and displayed sizes must be usable; each response must be consistent with its own observed clock. All arithmetic assumes the exchange timestamps and observer clock are comparable. Unavailable bodies do not establish an upper bound.

When an exchange update is already too old at the scheduled time, or the underlying four update times span more than three seconds, changing only local processing speed cannot make these same packets simultaneously fresh. Classifying a particular set as recoverable by ideal delivery does not establish that a faster connection, retries, public streaming or any four orders would succeed. New snapshots could carry different timestamps, prices or size. The result measures quote coverage only. Preserve elapsed and future counts, outstanding exit windows, phase-level eligibility, and test timestamp equality, post-deadline arrivals and exchange update dispersion. No orders are submitted.

#### First four decision clocks, through the 05:15:30 UTC exit

All eight entry/exit snapshots returned all four coins, with usable prices and displayed size. **None of the eight sets had a common three-second window, even under instantaneous delivery.** In seven an exchange timestamp was already stale at the scheduled time; in seven the four exchange timestamps were spread by more than three seconds. Six sets exhibited both problems. No set's newest update was after the scheduled deadline. These are eight phases on four nearby clocks. Changing only processing delay would recover zero baskets in this sample. A future test of continuous quotes would have to show that different exchange updates overlap in time. The last exit had a 4.586-second spread between exchange updates. [Reproducible timing detail](crypto-trader-skills/research/new-strategies/book_clock_room_results.json) · [Verifier](crypto-trader-skills/research/new-strategies/book_clock_room.py) · [Six boundary tests](crypto-trader-skills/research/new-strategies/book_clock_room_checks.py)

</details>

<details>
<summary>Matched REST and WebSocket quote observations</summary>

Original file · [book_transport_report.md](crypto-trader-skills/research/new-strategies/book_transport_report.md)

**The December 3 replication finished with all 18 decision times matched.** Neither transport supplied an eligible four-book set at any clock. The first two matched times preceded registration of the transport comparison. The 16 prospective times also had zero complete sets. The native tape supplied all 72 per-symbol observations, and every publication timestamp fell after its local receipt timestamp by 40.769–88.697 ms (median 60.699 ms). These crossed clocks fail the registered chronology check; the difference cannot establish actual network latency. The one divergence signal at 01:40 UTC therefore had no usable four-book set from either transport under the registered checks. [All matched receipts](crypto-trader-skills/research/new-strategies/book_transport_results.json) · [Public signal result](crypto-trader-skills/research/new-strategies/resumed_forward_readout.md)

| Eligible symbol quotes, December 3 | BTC | ETH | SOL | XRP | Complete four-coin sets |
|---|---:|---:|---:|---:|---:|
| REST, all 18 clocks | 5 | 5 | 8 | 7 | 0 |
| Native WebSocket, all 18 clocks | 0 | 0 | 0 | 0 | 0 |

Both native recorders reached their time limits. An independent raw pass verified the original capture's 125,658 records in 11 chunks and the extension's 103,383 in nine chunks. It reproduced every selected native publication-minus-receipt difference and matched each REST snapshot against its scheduled receipt. Zero comparable complete sets in this replication leaves the P&L effect of switching transports unknown. [Independent reconciliation](crypto-trader-skills/research/new-strategies/public_window2_verify.py)

At 17 of the first 18 scheduled decisions, both public quote sources could be compared at exactly the saved REST observer decision time. The REST route had zero four-book sets passing the three-second age, strict spread and two-sided three-contract depth checks. The native Delta WebSocket had two, at 20:55 and 21:10 UTC on December 2. The divergence rule returned no signal at either time. The remaining clock, 21:20 UTC, contained native receipts inside the same local millisecond as the decision, so ordering was unknown. All 18 scheduled clocks remain in the [evidence](crypto-trader-skills/research/new-strategies/book_transport_results.json).

| Paired eligible books, original 17 clocks | BTC | ETH | SOL | XRP | All four |
| --- | ---: | ---: | ---: | ---: | ---: |
| REST | 3 | 0 | 6 | 12 | 0 |
| Native WebSocket | 8 | 4 | 9 | 8 | 2 |

A clock mismatch limits this comparison. At 32 symbol observations, the native publication timestamp was 1.643–13.669 milliseconds later than the local receipt timestamp (median 9.191 milliseconds). Those observations failed the strict chronology check. Differences in timestamp precision and clock synchronization can contribute; these values do not identify network latency. Exchange-update age medians in the JSON are conditional on valid chronology and include their sample counts. Differences at 17 nearby clocks describe this session only.

On December 3 the 00:45 UTC slot offered one sealed, matched observation before diagnostic registration, with zero complete four-book sets for both sources. At the initial readout the 00:50 receipt was present but its native tape segment was still open. There were 16 future REST clocks. The protocol registers 00:55–02:10 UTC prospectively. The running native feed covers the first portion and a separately registered native collector starts at 01:31 UTC for the last eight clocks. Final outcomes require both finite streams to seal. [Registered comparison](crypto-trader-skills/research/new-strategies/book_transport_protocol.md) · [Collector timing](crypto-trader-skills/research/new-strategies/book_transport_extension.py)

Run `python -B book_transport_checks.py` for boundary, coverage, local ordering and depth tests. Run `python -B book_transport_audit.py` with the registered local source directories to rebuild the evidence after more segments are sealed. The audit verifies observer receipt hashes and native compressed/uncompressed hashes and sequences. Fresh public books provide no private fill or net P&L.

At the 01:00 UTC checkpoint the 00:45, 00:50 and 00:55 decisions had comparable records. Neither transport produced four eligible books at any of the three, and the frozen rule had zero signals. The 01:00 REST decision was present while native evidence for that clock was incomplete. Fourteen scheduled REST clocks remained. Of the three matched clocks only 00:55 followed the new transport registration.

</details>

<details>
<summary>Independent check of the four-coin disagreement rule</summary>

Original file · [breadth_gap_checks_readout.md](crypto-trader-skills/research/new-strategies/breadth_gap_checks_readout.md)

**No account trade was feasible.** Exact fraction arithmetic on original production closing prices reproduced all 2,160 decisions. July had zero signals in 1,080 clocks; August had seven in 1,080. On all seven, SOL was the largest dollar leg at the agreed three-contract sizes and moved against BTC, ETH and XRP before entry. Three signals predicted a common upward move and four predicted a downward move.

| August fixed ten-minute endpoint diagnostic | Complete / signals | Net winners | SOL moved as predicted | Gross USD | Fees USD | Drag USD | Net USD | Stressed net USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Production | 7 / 7 | 0 | 1 / 7 | −9.7902 | 5.0400 | 2.5627 | −17.3929 | −21.1943 |
| Testnet | 5 / 7 | 1 | 1 / 5, plus one flat | −6.2355 | 3.9635 | 2.0153 | −12.2143 | −15.2037 |

Endpoint estimates require volume of at least three contracts in **each entire five-minute trade candle** at entry and at the ten-minute deadline. They use the two opening prices and assume the original sign. The candles cannot confirm displayed depth or three contracts fillable at their opens. Testnet SOL reported zero volume at both endpoints on August 21 at 22:35 UTC and at entry on August 25 at 02:05 UTC. Neither incomplete basket contributed P&L.

**Why the planner declined.** Each venue had $109.44 available under the 80% margin rule. On production, all seven baskets exceeded that budget even with every leg at 5× leverage. The planner’s minimum combined margin including fee reserves ranged from $116.02 to $130.39. On testnet, five baskets likewise required $119.70–$130.02 combined. On August 23 at 03:05 UTC, SOL alone failed the maximum-5× check. On August 25 at 02:05 UTC the prior SOL candle existed but had zero volume, so the model lacked an active planning price. Across candidate, reverse and buy-only variants all chronological and standalone portfolios had zero settlements.

The [independent verifier](crypto-trader-skills/research/new-strategies/breadth_gap_checks.py) reads the [archived production replies](crypto-trader-skills/research/new-strategies/positioning_public_evidence.json.gz) and [native testnet candles](crypto-trader-skills/research/new-strategies/round6-delta.json.gz), recomputes signs and costs, and captures the existing planner’s reason for each rejection without changing its decisions. Run `python -B breadth_gap_checks.py` for the per-clock evidence. The [verified result](crypto-trader-skills/research/new-strategies/breadth_gap_results.json.gz) has SHA-256 `49341e350f092ca88c80d34f315702ce799b5ca8f6c7321ad131c847d34104bf`.

</details>

<details>
<summary>November transfer of the three-versus-one rule</summary>

Original file · [breadth_transfer_readout.md](crypto-trader-skills/research/new-strategies/breadth_transfer_readout.md)

Across **1,440** scheduled decisions, one passed. The sole signal was short on November 14, 2026 at 22:20 UTC. SOLUSD was the largest three-contract leg by dollar notional. The lagged projected SOL catch-up was $0.99289 against a forecast four-leg round-trip cost of $0.81233. At the ten-minute endpoint SOL had moved down as predicted. The four-coin production basket still lost $0.02760 gross and **$0.83953 net** after $0.53824 in modeled fees and $0.27368 in execution drag. Increasing both costs by 50% gave −$1.24549. The reverse and always-long controls coincided and lost $0.78433 each. The sequential modeled portfolio had one loss and $0.83953 maximum drawdown.

| Decisions | Nov 11–20, 2026 | Nov 22–Dec 1, 2026 |
|---|---:|---:|
| Scheduled clocks | 720 | 720 |
| Three peers and largest leg failed the disagreement rule | 689 | 681 |
| Disagreement found, projected catch-up did not exceed costs | 30 | 34 |
| Insufficient feature-bar volume | 0 | 5 |
| Signals | 1 | 0 |
| Modeled production wins / completed baskets | 0 / 1 | 0 / 0 |
| Completed demo baskets | 0 | 0 |

The demo SOLUSD entry candle recorded zero contracts. The three-contract entry failed, so the demo has no executed trade, P&L or win rate. Its independent mark-to-mark reference moved by −$0.97185 after modeled costs. On production the four-leg mark reference was −$0.93688; the volume-supported traded-open endpoint was −$0.83953. Both are public historical models. The entry-minute aggregate volume used to support a modeled open was observable only after that minute. The period with zero offers has no sample win rate.

The transfer does not support promoting this rule. The single opportunity cannot estimate future win probability; the November windows had also been used for other research. The rule, timing and cost threshold were held fixed. No orders were submitted.

An independent exact-ratio implementation checked all 1,440 classification decisions. It matched 17,280 feature candles to 88 original five-minute production responses, checked eight original production minute responses and validated the imported rows against the 22 archived demo inputs. An independent bracket and risk simulation matched each venue's candidate, both controls, chronological outcomes, drawdown and ten-minute traded endpoints. Portable replay uses `python -B breadth_transfer.py` and `python -B breadth_transfer_checks.py --portable`; omit `--portable` to validate the original local response caches and archived demo sources. [Registered transfer](crypto-trader-skills/research/new-strategies/breadth_transfer_protocol.md) · [Compressed results](crypto-trader-skills/research/new-strategies/breadth_transfer_results.json.gz)

</details>

<details>
<summary>Did larger BTC taker prints predict the next ten-minute move?</summary>

Original file · [btc_print_readout.md](crypto-trader-skills/research/new-strategies/btc_print_readout.md)

In 20 historical days, the two groups of BTC prints repeatedly disagreed in the same direction and the price confirmed the larger group at only **9 of 1,440** scheduled decision times. Following the larger prints produced one profitable basket among eight priceable four-coin baskets on Delta India production candles, with combined modeled net **−$7.62589**. One further production basket had an unknown exit. Only one testnet basket could be priced. It gained $0.11734 at base costs and lost $0.29649 at stressed costs. This is insufficient to place a demo order for this rule. [Frozen design](crypto-trader-skills/research/new-strategies/btc_print_protocol.md) · [Results and decisions](crypto-trader-skills/research/new-strategies/btc_print_results.json.gz)

| Historical block | Signals, long / short | Demo model | Production model | Production net at 1.5× costs |
|---|---:|---|---|---:|
| November 11–20 | 4 / 1 | 1/1 profitable, +$0.11734; three insufficient entries and one inactive prior minute | 0/5 profitable, −$6.17967 | −$8.39951 |
| November 22–December 1 | 2 / 2 | Four inactive prior minutes, zero entries | 1/3 profitable, −$1.44622 on the settled subset; fourth exit unknown | −$2.64887 on the three |

The complete first production account lost $6.17967. Its matched all-long and reversed alternatives lost $7.00527 and $2.69967. On the three priced second-period clocks, all-long earned $0.11738 and reverse lost $3.36442. Combining the eight priced baskets does not recover the censored terminal account result. All nine four-coin mark-price endpoints were available on both venues. The candidate generated two positive testnet reference outcomes and one positive production reference outcome. Their combined modeled costs and returns are distinct from actual account P&L. [Portable price evidence](crypto-trader-skills/research/new-strategies/btc_print_markets.json.gz)

The signal used Binance USD-M BTCUSDT aggregate trade price, quantity and buyer-maker flag. It compared aggressive dollar turnover in records of at least one BTC versus smaller records in two consecutive two-minute intervals. At least one full minute separated the final features from the proposed Delta entry. An independent program read **42,425,710** aggregate records from 20 checksum-verified ZIPs, reproduced all **28,800** UTC minute summaries and nine side assignments, and checked outcome arithmetic and missing-data handling. [Original archive conventions](https://github.com/binance/binance-public-data#usd-m-futures) · [Portable minute summaries](crypto-trader-skills/research/new-strategies/btc_print_flow.json.gz) · [Independent replay](crypto-trader-skills/research/new-strategies/btc_print_checks_results.json)

</details>

<details>
<summary>Independent buyer-support audit</summary>

Original file · [buyer_support_checks_readout.md](crypto-trader-skills/research/new-strategies/buyer_support_checks_readout.md)

The frozen buyer filter retained seven of 65 historical demo baskets, comprising 19 of 209 legs. Three retained baskets and six retained legs made money; total was −$3.11053 after fees and funding. The first four retained baskets totaled +$0.25938, the final three −$3.36991. The full day’s net was −$23.90120. The smaller total loss on a fraction of the exposure does not establish superior entry selection. [Saved audit](crypto-trader-skills/research/new-strategies/buyer_support_checks_results.json) · [Historical ledger comparison](crypto-trader-skills/research/new-strategies/buyer_support_results.json)

| Same-day exposure comparison | All actual baskets | Retained baskets | Retained net |
|---|---:|---:|---:|
| Any four distinct coins | 34 (136 legs) | 3 (12 legs) | −$2.41146 |
| Exactly BTC, ETH, SOL and XRP | 31 (124 legs) | 3 (12 legs) | −$2.41146 |

Three declined baskets held DOGE instead of SOL. Their combined net was −$0.78597. An additional descriptive check matched each accepted basket to the average of all declined baskets with exactly the same coin composition and three-contract size. Six accepted baskets had a comparator; their summed net was −$3.11345 versus −$2.11479 for the composition-weighted declined averages. The one unmatched basket earned $0.00291. These overlapping same-day comparisons do not control the price path, time, or subsequent account state.

The Binance classification used ten completed one-minute candles. The helper independently recreated the vote from the two five-minute quote-turnover ratios and median four-coin price move. Across 65 baskets, the final candle ended 60.781–114.636 seconds before the batch timestamp. All 209 batch timestamps preceded the first fill. They also preceded the exchange’s recorded order creation by 0.877–8.569 seconds. The final feature candle ended 62.854–122.077 seconds before exchange creation. The verified private order journal supplied only those aggregate bounds. Historical candle timestamps show when the bar completed, not when an individual trader actually received the feed. [Verification code](crypto-trader-skills/research/new-strategies/buyer_support_checks.py)

In the later ten days, 52 of 720 clocks qualified, 592 failed breadth and 76 failed the cost hurdle. The five opportunities with complete standalone trade-candle paths had **three wins**, +$4.14804 after modeled costs. On those same five clocks even the simpler ten-minute Delta mark endpoint returned +$4.50279. The other 47 accepted clocks returned −$51.83550 on the same mark comparison. Across all 52, only seven mark outcomes were positive. Thirty of the 47 had inactive prior trade bars, 13 insufficient opening volume and four unresolved exits. The non-random set with observable trade outcomes had substantially better subsequent price moves. This observation does not establish the missing trade outcomes.

The largest of the five priced baskets earned +$5.32235, which exceeded their combined gain. Dropping that observation as a sensitivity check leaves the other four at **−$1.17431**. The chronological simulation had one priced win, followed later by an unresolved exit; terminal P&L is unknown. The verification rebuilt 108 candidate/control leg decisions across nine eligible basket entries, including unknown exits, plus all 720 market-reference classifications and the two venues’ endpoint summaries. No exchange orders. [All-clock comparison](crypto-trader-skills/research/new-strategies/buyer_support_coverage_results.json)

</details>

<details>
<summary>Did buying pressure improve the original demo basket selection?</summary>

Original file · [buyer_support_readout.md](crypto-trader-skills/research/new-strategies/buyer_support_readout.md)

Seven of 65 recorded demo baskets passed the frozen rule. Three of the seven won, versus 14 of 65 in the full ledger. Their 19 legs earned **−$1.27050 gross** and **−$3.11053 after observed fees and funding**. The other 58 baskets lost $20.79067. Keeping fewer baskets reduced exposure; net loss per selected basket was still larger than the full-day average. Of three accepted baskets containing exactly BTC, ETH, SOL and XRP, one won and the group lost $2.41146. Every decision used a completed Binance window before the exchange order was created. [Registered idea](crypto-trader-skills/research/new-strategies/buyer_support_protocol.md) · [Source workbook and selection results](crypto-trader-skills/research/new-strategies/buyer_support_results.json) · [Independent matched-exposure check](crypto-trader-skills/research/new-strategies/buyer_support_checks_readout.md)

On 720 subsequent decision clocks, 52 signaled. Five standalone Delta testnet baskets had a complete modeled candle-price outcome, including three wins, +$8.17350 gross and **+$4.14804 net** (+$2.13530 at stressed costs). Four further entries had an unknown exit. The sequential account had one closed result of +$0.85276 before suspending on an unknown basket. The complete account result is unknown. Removing the single largest modeled winner from the five leaves a net loss. In the real ledger, chronological accepted results also reversed from +$0.25938 on four baskets to −$3.36991 on three. [Actual and modeled cohorts](crypto-trader-skills/research/new-strategies/buyer_support_results.json)

A reference-price check covered all 720 later decisions. The 52 selected testnet-mark baskets won 7/52 and lost $0.9102 per clock after modeled costs. The 668 declined clocks won 90/668 and lost $0.8542 per clock. Using Binance traded endpoints, the matched means were −$0.9074 vs −$0.8582 per clock. All 720 ten-minute endpoints in each source were available. These reference calculations omit stops, tradeable depth and account fills. The incomplete five-basket subgroup offers insufficient evidence to activate this rule. [Coverage comparison](crypto-trader-skills/research/new-strategies/buyer_support_coverage_results.json)

</details>

<details>
<summary>Did insufficient margin hide a profitable quarterly-premium signal?</summary>

Original file · [calendar_cash_readout.md](crypto-trader-skills/research/new-strategies/calendar_cash_readout.md)

Increasing hypothetical starting cash from $136.80 to $1,000 made **295 previously vetoed historical production baskets priceable** across the two 2025 periods. Sixty-three were profitable after costs. Across those individually funded baskets the strategy earned **$18.0138 gross** and lost **$505.4206 after modeled fees and execution drag**. More margin admitted both winners and losers. It did not rescue this rule on the studied production prices. [Fixed sensitivity](crypto-trader-skills/research/new-strategies/calendar_cash_protocol.md) · [Reproducible results](crypto-trader-skills/research/new-strategies/calendar_cash_results.json)

| Production period | Proposals | Original priceable at $136.80 | Priceable at $1,000 | Wins at $1,000 | Gross USD | Net USD | Stressed net USD |
|---|---:|---:|---:|---:|---:|---:|---:|
| Sep 1–15, 2025 | 126 | 0 | 124 | 18 | −10.10 | −258.55 | −382.78 |
| Nov 1–15, 2025 | 172 | 0 | 171 | 45 | +28.11 | −246.87 | −384.36 |
| Nov 11–20, 2026 | 121 | 116 | 116 | 26 | −17.75 | −116.33 | −165.62 |
| Nov 22–Dec 1, 2026 | 102 | 88 | 88 | 12 | −23.36 | −93.33 | −128.32 |

The experiment changed cash alone. Four coins, three contracts each, 80% available margin, 5× leverage ceiling, $10 per leg and $30 daily risk limits remained part of the model. Each row above resets account state at each signal. When the $1,000 account actually had to carry losses and respect the daily cap, September 2025 settled 92 baskets before the end of the block and lost $194.96, with a $196.49 peak-to-trough drawdown. November 2025 suspended after 68 settlements and one unknown exit, so its terminal P&L is unknown. No testnet candles were available in either 2025 block at either cash setting. In the two 2026 testnet blocks the same 24 and four standalone baskets were priceable with either balance. No demo deposit, margin-setting update or order was involved. [Original calendar study](crypto-trader-skills/research/new-strategies/calendar_impulse_readout.md) · [Independent coverage check](crypto-trader-skills/research/new-strategies/holdout_calendar_readout.md)

</details>

<details>
<summary>Does a move in the quarterly futures premium predict the next ten minutes?</summary>

Original file · [calendar_impulse_readout.md](crypto-trader-skills/research/new-strategies/calendar_impulse_readout.md)

**Decision: reject this candidate for the four-coin demo strategy.** The registered BTC and ETH quarterly-minus-perpetual rule signalled at 521 of 3,600 opportunities. On 2026 production data, only 38 of 204 independently priced standalone baskets finished ahead after costs (18.6%). They lost $41.10 before costs and $209.66 after costs. Both reversing the signal and buying all four coins did better on matched clocks in each 2026 block. These modeled baskets do not add any account fills to the trading ledger.

#### Standalone basket results

Each signal puts three contracts on each of BTCUSD, ETHUSD, SOLUSD and XRPUSD in one common direction. The planner starts each standalone observation at $136.80. Net deducts 5.9 basis points of fees and 3 basis points of modeled execution drag per side. Stress multiplies both costs by 1.5. Controls pass their own reserve checks. All displayed sums use the unrounded event values.

| Venue and inclusive UTC block | Signals / clocks | Positive / settled | Gross USD | Fees USD | Drag USD | Net USD | Stress net USD | Reverse net USD | Buy-only net USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Production, Sep 1–15 2025 | 126 / 1,080 | 0 settled | — | — | — | — | — | — | — |
| Production, Nov 1–15 2025 | 172 / 1,080 | 0 settled | — | — | — | — | — | — | — |
| Production, Nov 11–20 2026 | 121 / 720 | 26 / 116 | −17.75 | 65.35 | 33.23 | −116.33 | −165.62 | −81.85 | −90.22 |
| Production, Nov 22–Dec 1 2026 | 102 / 720 | 12 / 88 | −23.36 | 46.39 | 23.59 | −93.33 | −128.32 | −47.30 | −71.03 |
| Testnet, Sep 1–15 and Nov 1–15 2025 | 298 / 2,160 | 0 settled | — | — | — | — | — | — | — |
| Testnet, Nov 11–20 2026 | 121 / 720 | 9 / 24 | −0.33 | 13.41 | 6.82 | −20.55 | −30.66 | −20.11 | −19.30 |
| Testnet, Nov 22–Dec 1 2026 | 102 / 720 | 0 / 4 | −9.50 | 2.11 | 1.07 | −12.68 | −14.27 | +5.13 | −1.16 |

Both venues use identical signals. The 2025 testnet archives returned no relevant minute bars. In production, all 298 signals exceeded the 80% budget even with every leg at 5× leverage before reserve fees. On the 2025 production mark-price diagnostic, separate from admission, the candidate won 20/126 and 48/172 and scored −$261.68 and −$260.63 after modeled costs. November's matched reverse and buy-only mark diagnostics were −$292.46 and −$315.36, so the candidate did relatively better in that block while having negative net movement after costs.

#### Running account and missing outcomes

The chronological account updates cash, drawdown and realized leg losses per India day. An admitted entry whose exit cannot be priced suspends that venue/block. The candles supply aggregate traded volume. They leave the timing of individual prints, intrabar trigger sequence, bid/ask spread, queue priority, funding payments and actual fills unknown. The fill model requires at least three reported contracts in each entry/exit minute, treats a mark stop or target as known on minute close, and uses the traded opening price of the immediately following minute. A missing required minute remains unresolved. Current published contract parameters were used historically; historic fee and risk parameter schedules were not established for each date.

| 2026 block | Production chronological result | Testnet chronological result |
| --- | --- | --- |
| Nov 11–20 | 2 wins in 22 priced baskets. Terminal modeled net −$29.37 and closed-equity maximum drawdown $29.37. | No priced basket before the first unknown exit. Terminal P&L undefined. |
| Nov 22–Dec 1 | 0 wins in 8 priced baskets before an unknown exit. Known net −$8.23, terminal P&L undefined. | 0 wins in 1 priced basket before an unknown exit. Known net −$0.00787, terminal P&L undefined. |

On 2026 testnet, 14 admitted standalone candidate exits in the first block and one in the second could not be resolved. On production there were two unresolved standalone candidate exits in the second block. The conditional win rates omit these unknowns. The 2025 historical transfer and prior-use 2026 markets provide no prospective live qualification.

#### Reproduction

The [registration](crypto-trader-skills/research/new-strategies/calendar_impulse_protocol.md) fixes the 15-minute innovation, twelve disjoint comparison intervals, five-minute embargo, same-sign requirement, volume test for all four signal streams, full calendar and controls. The [public source capture](crypto-trader-skills/research/new-strategies/calendar_impulse_capture.py) records 216 daily Binance ZIPs verified against the publisher’s SHA-256 checksums covering BTC and ETH perpetual and dated futures, including warm-up days, plus hashed public Delta source responses or existing testnet archive manifest entries. The [portable inputs](crypto-trader-skills/research/new-strategies/calendar_impulse_inputs.json.gz) include only the needed instrument observations and archive references. Their SHA-256 is `f5f1024fb32d261a4fb770d32ab806b25062496286fd5ea9d20888fd82c28b93`.

Run `python -B calendar_impulse.py` to replay all blocks against the [published per-clock results](crypto-trader-skills/research/new-strategies/calendar_impulse_results.json.gz), SHA-256 `19e0800a654aba84fbe40f853c4d521d510973469091898580dc53918180e4eb`. Run `python -B calendar_impulse_verify.py` for the independent audit. It reconstructed all 3,600 clocks using changes in the quarterly/perpetual price ratio, all 521 signals, all 298 2025 margin lower bounds and 3,124 leg checks across standalone controls and chronological records, including unknown leg outcomes. It independently checked marks, modeled net, stressed net, reserves on admitted baskets, matched controls and terminal drawdown. With `--check-cache`, all 216 original local ZIPs matched their archive hashes.

</details>

<details>
<summary>Could a ten-minute four-coin position pay for itself from funding?</summary>

Original file · [carry_window_readout.md](crypto-trader-skills/research/new-strategies/carry_window_readout.md)

**No observed funding window came close to covering trading costs.** February, July and October 2026 provided 2,160 hourly boundaries with complete funding, USD index and traded-price histories for BTCUSD, ETHUSD, SOLUSD and XRPUSD. Even assuming the correct receiving direction on every leg, the most generous basket funding estimate covered **11.05% of the modeled round-trip cost at best**. The strategy had zero economic admissions; a win rate or realized trading P&L cannot be measured. [Hourly results](crypto-trader-skills/research/new-strategies/carry_window_results.json)

| UTC period | Complete hourly checks | Documented BTC schedule subset | Maximum funding bound, bp | Maximum funding / cost floor | Highest funding-dollar bound at any hour |
|---|---:|---:|---:|---:|---:|
| February | 672 | 84 | 1.9672 | 11.05% | $0.10446 |
| July | 744 | 93 | 1.0148 | 5.70% | $0.04966 |
| October | 744 | 93 | 1.0687 | 6.00% | $0.07236 |

At the best funding-to-cost ratio in February, the four-coin basket could receive at most **$0.10199**, against at least **$0.92287** in modeled trading costs. Each leg has three contracts; dollar notionals differ across assets. The base case costs 5.9 bp in fees plus 3 bp of additional execution cost per side (17.8 bp round trip); the stressed case costs 26.7 bp. Even removing the drag leaves an 11.8 bp round-trip fee hurdle. The largest synchronous basket chart readings were 1.8789, 1.0000 and 1.0572 bp in the three periods. [Per-clock bounds](crypto-trader-skills/research/new-strategies/carry_window_results.json)

**Rate units and schedule.** Delta's official BTC ticker example reports a native funding rate of 0.01. Its funding documentation gives the standard 8-hour interest example as 0.01%, or one basis point. Funding dollars use underlying index value multiplied by the rate in decimal. Thus a displayed 0.01 corresponds to 0.0001 of notional. The public product receipts give 28,800 seconds for all four current settlement intervals. Delta describes a matching-engine position snapshot and the BTC schedule of 00:00, 08:00 and 16:00 UTC. All 519 observed hourly rate changes within the study landed on that eight-hour grid. Equal readings alone cannot verify whether an individual historical settlement happened. [Exchange API example](https://www.delta.exchange/blog/guide-to-api-trading-with-delta-india) · [Funding calculation](https://www.delta.exchange/support/solutions?articleId=80001199725) · [Snapshot schedule](https://www.delta.exchange/support/solutions?articleId=80001183756)

**The final rate was not a verified pre-entry signal.** At the first 00:00 UTC boundary of each period, the archive supplied all 12 symbol/period pre-entry readings. Eight of the 12 rates differed at the boundary. February ETH and SOL even switched signs from +0.01% to −0.00322249% and −0.00659516%, respectively. Historical chart timestamps provide no contemporaneous local receipt or guaranteed pre-entry announcement of the final settlement rate. The chart snapshots cannot establish account eligibility or funding credits. [Minute evidence](crypto-trader-skills/research/new-strategies/carry_window_minutes.json.gz)

**How the bound works.** For each hour the model gives each coin its most favorable absolute reported rate and highest index value from both adjacent hourly candles, even allowing a favorable payment at hours off the documented BTC grid. Each leg's cost uses the lowest traded price of the same hours for both sides. This can overstate funding and understate trading costs. Three initial funding-history gaps were recovered by extending the source query across the preceding payment cycle and verifying repeated observations. The accounting bound applies to the reported rates and documented mechanism. Profit from directional price changes would need separate evidence. There were no test or production orders, funding bookings, or changes to account risk settings. [Frozen protocol](crypto-trader-skills/research/new-strategies/carry_window_protocol.md) · [Market evidence](crypto-trader-skills/research/new-strategies/carry_window_evidence.json.gz) · [Warm-up receipts](crypto-trader-skills/research/new-strategies/carry_window_warmup.json.gz)

Run `python -B carry_window.py` and `python -B carry_window_verify.py` here to reproduce the public results offline. The second calculation reconciles every absolute funding-dollar bound and conservative cost floor, checks all observed rate-change times against product intervals, and compares minute rates before and at each sample payment boundary.

</details>

<details>
<summary>Can two profitable catalogue signals choose a four-coin basket?</summary>

Original file · [catalog_blend_readout.md](crypto-trader-skills/research/new-strategies/catalog_blend_readout.md)

**On 25 fully priced standalone baskets, the combination won twice and lost $23.0032 after costs.** Another 18 admitted baskets had unknown exits. A fixed short-BTC/ETH, long-SOL/XRP basket lost $20.3302 across the same 25 priced clocks and beat the ensemble in each period. Both sequential accounts eventually suspended at unknown exits, so full account P&L and account win rates are unknown. The results do not support demo trading. [Protocol](crypto-trader-skills/research/new-strategies/catalog_blend_protocol.md) · [All decisions, costs and controls](crypto-trader-skills/research/new-strategies/catalog_blend_results.json.gz)

##### Selection and source behavior

The existing workbook audit identified two comparable Binance 30-minute studies. Applying one rule to every strategy produced one repeat winner from each universe: each selected strategy had net-positive results in both periods separately on both BTC and ETH. The 46-candidate companion screen selected Bear Power (#3506), and the 338-candidate main screen selected Multi-Layer Volatility Band (#3874). In the later BTC window these had only four and seven closes, respectively. All eight selected source-market-window observations had an unsettled position. Both windows contributed to selection. Neither candidate had an established four-market Delta account edge. [Workbook audit](crypto-trader-skills/research/workbook-analysis-2026-12-03.md) · [46-candidate source data](crypto-trader-skills/research/fmz-round3-liquid-30m.json) · [338-candidate source data](crypto-trader-skills/research/delta-pine-liquid-replay.json)

The transfer reconstructs Bear Power's actual OHLC branches, literal price-unit thresholds and persistent direction. It also reconstructs the band strategy's default true-range levels, individual layer triggers and rearming conditions. At each fixed clock those two source states vote separately on every coin. The two highest ranked coins are bought and the other two sold, with distance below the band basis resolving equal votes. The historical demo's 209 trades were all long and lost net on their recorded day; all-long is therefore a relevant comparison. The test also used opposite directions and a fixed split between majors and altcoins. Bear Power's raw levels of 1 and 10 favor different default states on a high-price contract like BTC and a low-price contract like XRP. The fixed split therefore tests whether the ensemble supplies anything beyond that price-unit effect. [Source-state reconstruction](crypto-trader-skills/research/new-strategies/catalog_blend.py)

##### Results on Delta India testnet

| Primary trade-price signals | Nov 11–20 UTC | Nov 22–Dec 1 UTC |
|---|---:|---:|
| Scheduled clocks | 480 | 480 |
| Fully observed four-coin votes | 137 | 108 |
| Votes selecting long SOL/XRP and short BTC/ETH | 83 | 91 |
| Positive-volume planning minute missing | 79 | 88 |
| Entry-minute size below requirement or missing | 22 | 13 |
| Standalone priced / net winners | 20 / 1 | 5 / 1 |
| Standalone admitted with unknown exit | 16 | 2 |
| Gross USD | −2.2956 | +0.2430 |
| Fees / execution allowance USD | 11.2411 / 5.7158 | 2.6475 / 1.3462 |
| Net USD / 1.5× cost stress | −19.2525 / −27.7310 | −3.7506 / −5.7474 |
| Fixed-split net USD, same priced clocks | −18.4665 | −1.8636 |
| All-long net USD, same priced clocks | −23.7732 | +2.1683 |
| Sequential closes before unknown exit | 0 | 5 |

The forecasts matched the fixed split on 174 of 245 signals. Primary mark endpoints at all 245 signal clocks were positive only seven times after costs and totaled −$203.4157. Each dated block used its own $136.80 starting capital. A standalone basket uses the same starting balance solely to evaluate that opportunity. The separate chronological accounts update cash and the IST-day reserve from earlier settlements and stop further entries when an exit is missing. No candle was used to claim an actual account fill.

The preregistered alternative of computing the **source signals from mark bars** produced more complete source states. The first block had 408 signals, 69 priced standalone baskets, 13 net winners and −$54.3884 net. The second had 469 signals, 37 priced standalone baskets, six winners and −$49.8621 net. Another 68 admitted mark-signal baskets lacked complete exits. This makes **19/106 and −$104.2504** among the priced cases. Both variants used actual traded minute opens as execution proxies, requiring at least three contracts reported in the chosen entry and exit minute and never treating a mark as an execution. Actual queues and simultaneous bid/ask at these historical candle clocks remain unknown. [Full primary and reference results](crypto-trader-skills/research/new-strategies/catalog_blend_results.json.gz)

Four sealed December 2–3 native quote recordings covered eight eligible :05/:35 clocks through their deadlines. Four had a fresh, adequately sized four-coin entry book; four had a complete deadline book; two had both. None had a fully initialized direction from both sources on all four coins under either signal-input variant. The bid/ask-priced trade count is zero. [Native quote observations](crypto-trader-skills/research/new-strategies/catalog_blend_books.json)

**Verification.** The offline checker independently reconstructs both source states and their ranking, including data-gap resets, then recalculates controls, chronology, entry/exit sizes and costs. It passed 1,936 input-source/clock classifications (including native-book clocks) and 3,296 priced leg checks across account, standalone and control scenarios. Run `python -B catalog_blend_verify.py` beside the two compressed archives. The portable input archive SHA-256 is `36dea928e2dff382e745cf23ec905604d084af75133e9adaa6a8c0af859d2030`. [Portable public observations](crypto-trader-skills/research/new-strategies/catalog_blend_inputs.json.gz) · [Verifier](crypto-trader-skills/research/new-strategies/catalog_blend_verify.py)

</details>

<details>
<summary>How much evidence do the catalogue winners carry?</summary>

Original file · [catalogue_uncertainty_readout.md](crypto-trader-skills/research/new-strategies/catalogue_uncertainty_readout.md)

**Treat the historical winners as candidate generators. The source evidence does not distinguish their apparent edge from selection on the same market paths.** A narrower comparison contains 384 distinct 30-minute Pine sources, four BTC/ETH market-period rows per source and two pooled rows per source. All 384 saw the same 28-day reference and immediately following 14-day later period. The 768 pooled rows repeat the sums of their components. They contribute zero extra replications. [Source audit and verified dates](crypto-trader-skills/research/new-strategies/catalogue_uncertainty_results.json)

| Evidence from the comparable 30-minute cohort | Count |
|---|---:|
| Distinct sources / direct market-period rows | 384 / 1,536 |
| Sources with at least one close in each of four cells | 379 |
| Sources with at least 30 closes in each cell | 249 |
| Sources with a close in every cell and no unresolved lots | 79 |
| Both markets positive after costs in the reference window | 3 |
| Both markets positive after costs in the later window | 10 |
| Positive in all four cells | 2, IDs 3506 and 3874 |
| Positive in all four cells with no unresolved lots | 0 |

The dates were September 23–October 20 and October 21–November 3, 2026, in India time. BTC and ETH each had 1,344 reference and 672 later half-hour bars. Zero additional elapsed dates are created by testing more strategies or both coins. There are **42 observed calendar days**, not 42 established independent draws. The summary files contain no date-level trade outcomes to identify effective independent sample size, day-block variance, or a position-level significance test.

**What the apparent repeat measures.** Two of three source rules with both markets positive in the reference window also had both positive later. Researchers saw both windows before highlighting those two. Given only the two observed marginal counts (3 and 10 out of 384), their overlap can range from 0 to 3; the observed overlap is 2. Independently shuffling source labels between windows would yield an average overlap of 5/64, but strategies share exposures, data and sizing conventions. That relabeling is not a defensible chance model for profitability. No historical p-value or prospective win probability follows from those counts.

##### What can be recovered for selected sources

| Source | Reference wins / closed, open | Later wins / closed, open | What can change interpretation |
|---|---|---|---|
| 1829 | 132/339, 0 | 76/163, 0 | Pooled gains of 109.41 and 56.66 USDT coexist with BTC losses in both periods. ETH supplied the pooled gain. |
| 3506 | 17/53, 2 | 11/30, 2 | If both outstanding lots each close once, later all-lot hit rate is bounded by **11/32 to 13/32** (34.4%–40.6%). |
| 3874 | 20/32, 2 | 13/14, 2 | The highlighted 92.9% later closed hit rate becomes **13/16 to 15/16** (81.3%–93.8%) when allowing both outstanding outcomes. There were only seven closes per coin in that later period. |
| 4885 | 30/50, 0 | 16/26, 1 | Reference pooled net was only 1.48 USDT; ETH lost in the same reference period. Later all-lot range is 16/27 to 17/27. |

The outstanding-lot intervals are exact conditional arithmetic: each unresolved lot must eventually produce one binary after-cost outcome. They are not confidence intervals and place no monetary bound on the final P&L. Aggregate profit and observed win rate also measure different outcomes. Source-specific sizing prevents comparing raw dollar returns as equal-risk four-coin returns. [Pooled and per-coin counts](crypto-trader-skills/research/new-strategies/catalogue_uncertainty_results.json)

##### How to use the original workbook

Across the broader workbook, **16,002** reference/later configuration pairs were available, **6,399** had at least 30 closes in both, **67** had positive base net in both, **27** also stayed positive with 1.5× costs, and only **2** of those 27 had no unsettled lots. Both survivors, IDs 1482 and 4623, were **pooled BTC+ETH Delta rows**. They belong to a different screen from the Binance 30-minute sources above. The 16,002 include different engines, markets, exit rules and sampling, so they are not 16,002 independent hypotheses. [Original workbook cross-check](crypto-trader-skills/research/new-strategies/catalogue_uncertainty_workbook.json)

For the next decision, count old dates as discovery and **zero future confirmations** for strategies chosen using both old windows. Freeze the proposed rule, controls, sizing, cost model and a complete later date block before exposing its outcomes. Compare all policies on that block at the same timestamps, retain unresolved outcomes, and keep a single combined return per portfolio and date. If many claims will be tested on the same new dates, specify the family and uncertainty method beforehand; counting each coin, pooled row or trade as an independent trial overstates precision. This approach discounts the whole selection process without inventing a numerical haircut on wins or returns.

Run `python -B catalogue_uncertainty.py` for the two exact source-archive checks. Run `python -B catalogue_uncertainty.py --workbook` with openpyxl and the original workbook present to repeat the broader, hash-pinned screen. [Verification code](crypto-trader-skills/research/new-strategies/catalogue_uncertainty.py)

</details>

<details>
<summary>Which coin prevented four-book coverage?</summary>

Original file · [coverage_bottleneck_report.md](crypto-trader-skills/research/new-strategies/coverage_bottleneck_report.md)

At the only R6 divergence signal in the two recorded schedules, **all four coins failed the strict timestamp check**. An exchange time ahead of the host receipt affected every leg. In the separate 100 ms clock-disagreement sensitivity, the timing of the checks also mattered. Sampling more frequently recovered brief periods of four-book coverage, but all four legs failed again at the first modeled activation. These are public observations from the Delta testnet. Order fills and net P&L remain unknown. [Per-clock evidence](crypto-trader-skills/research/new-strategies/coverage_bottleneck_results.json)

#### Individual and simultaneous availability

The comparison uses both complete 18-decision schedules. Within each decision it checks the latest received quote at 21 offsets, from zero through two seconds in 100 ms steps. Individual availability means each coin passed at least once during that interval, possibly at different instants. Shared availability requires all four to pass at the same instant. Each cell counts decisions out of 18. [Original wait protocol](crypto-trader-skills/research/new-strategies/book_wait_protocol.md)

| Session, clock rule | BTC individually | ETH individually | SOL individually | XRP individually | All individually | All simultaneously |
|---|---:|---:|---:|---:|---:|---:|
| December 2, strict | 11 | 9 | 12 | 10 | 9 | 7 |
| December 2, 100 ms sensitivity | 17 | 18 | 17 | 18 | 16 | 13 |
| December 3, strict | 0 | 0 | 0 | 0 | 0 | 0 |
| December 3, 100 ms sensitivity | 6 | 7 | 6 | 7 | 2 | 2 |

On December 2, the strict four-coin wait failed solely because individually eligible times differed at 20:40 and 21:20 UTC. Across the whole December 2 schedule, dropping BTC or ETH separately from the simultaneous check would increase strict three-coin availability to 9/18. Dropping SOL or XRP separately still gives 7/18. On December 3 all 1,512 strict symbol-time checks failed. Of these, 1,506 first failed chronology and six had ambiguous local ordering. Omitting one coin rescues no strict observation in that session. These omission counts are diagnostics for the original four-coin strategy. [Full reproduction](crypto-trader-skills/research/new-strategies/coverage_bottleneck.py)

#### What happened at the signal

On December 3 at 01:40 UTC, each of the 21 sampled instants saw a different latest quote for each symbol. Its publication was still 11.020–24.022 ms ahead of the sampled decision for BTC and SOL, and 39.983–47.972 ms ahead for ETH and XRP. All 84 publications led their own receipts by 65.656–71.739 ms. Even allowing 100 ms for the difference between clocks, the sensitivity still requires publication to have passed by decision time, so no leg passed at these offsets. [Observed timestamps](crypto-trader-skills/research/new-strategies/coverage_bottleneck_results.json)

A retrospective replay of the same two seconds at 1 ms steps found **0 of 2,001** simultaneous instants with strict chronology. Under the 100 ms sensitivity it found **59 of 2,001**, first at +1,244 ms and last at +1,955 ms. Individual eligibility occurred at 637 sampled instants for BTC, 233 for ETH, 635 for SOL and 587 for XRP. At activation 250 ms after the first shared instant, all four failed timestamp ordering. These counts measure sampled times in a single signal and cannot estimate the probability of executing a future trade. An independent check reproduced both results from the raw messages. [Independent verification](crypto-trader-skills/research/new-strategies/coverage_bottleneck_checks.py)

The next measurement should establish a timestamp bound tied to the actual publisher, while recording receipt and decision times on the same host. A future comparison can register an event-driven decision and its 250 ms activation before capture so that sampling phase can be tested without choosing a favorable offset after the fact. The measured offset currently has only a lower bound. The 100 ms sensitivity provides no basis to change the strict admission rule. [Clock calibration](crypto-trader-skills/research/new-strategies/time_calibration_report.md)

To reproduce, run `python -B coverage_bottleneck.py` and `python -B coverage_bottleneck_checks.py` with the original registered sources available. The first command checks the previous schedule and receipt hashes, validates native chunks, matches every prior first-shared wait and compares the full reconstruction with the published JSON. The second independently verifies the 1 ms signal replay on raw public messages.

</details>

<details>
<summary>External aggressive-order absorption on four Delta perpetuals</summary>

Original file · [crosslead_v2_readout.md](crypto-trader-skills/research/new-strategies/crosslead_v2_readout.md)

**The candidate failed its historical profitability screen.** There were 16 signals in 1,448 decision clocks. Only two baskets could be fully priced after the account and active-minute checks. Both lost, with combined after-cost P&L of **−$2.23** and stressed P&L of **−$3.06**. A subsequent XRP exit lacked an active deadline minute, leaving the full strategy result unknown. No private orders or fills were recorded. [Registered rule](crypto-trader-skills/research/new-strategies/crosslead_v2_protocol.md) · [Basket and control results](crypto-trader-skills/research/new-strategies/crosslead_v2_results.json)

The rule looked for unusually heavy aggressive buying without a price advance, or heavy aggressive selling without a price decline, on the external Binance futures venue. At least two coins including BTC or SOL had to show that pattern. Each of the four Delta legs then took the side opposite its own external order imbalance. Seven five-minute blocks used one-minute data ending a full minute before the decision. Binance identifies both total quote-asset volume and taker-buy quote-asset volume in its candle records. The Delta testnet supplies distinct transaction and mark candles. [Binance candle fields](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/market-data/rest-api/Kline-Candlestick-Data) · [Delta candle API](https://docs.delta.exchange/#get-ohlc-candles)

| UTC schedule | Decision clocks | Signals | Missing active prior trade | Missing entry minute | Unknown exit | Fully priced baskets | Gross USD | Fees USD | Execution drag USD | Net USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| November 11–20 | 720 | 8 | 4 | 1 | 1 | 2 | −0.55 | 1.11 | 0.57 | −2.23 |
| November 22–December 1 | 720 | 8 | 8 | 0 | 0 | 0 | — | — | — | — |
| December 3, 00:00–02:45 | 8 | 0 | 0 | 0 | 0 | 0 | — | — | — | — |

Each of the two complete baskets occurred on a different date. Reversing all sides lost $1.13 on the same two attempted clocks; always long lost $2.85. Across all 16 signals the candidate had positive cost-adjusted ten-minute mark movement twice, reversing once and always long three times. Cumulative endpoint estimates were −$9.72 for the candidate, −$16.67 reversed and −$10.68 always long. These equal-clock comparisons omit bracket paths, actual execution and portfolio feasibility. They provide no evidence of a repeatable edge. The primary model separately uses one-minute mark-triggered stops and targets, the immediately following active trade minute, and the exact deadline minute. Active candle prices remain execution proxies. [Detailed outcomes and missing minutes](crypto-trader-skills/research/new-strategies/crosslead_v2_results.json)

The rule and date schedule were recorded before the new retrieval. Some retrospective dates had previously appeared in other project studies. Two future December 3 public predictions at 03:20 and 03:35 UTC were independently scheduled at 03:01:10 UTC, ahead of either clock. At publication of this historical checkpoint both were pending. They use pre-decision external receipts and independent entry/deadline public books. A public markout on a future signal remains conditional; no account P&L is recorded. [Forward registration](crypto-trader-skills/research/new-strategies/crosslead_v2_forward_registration.json) · [Bounded observer](crypto-trader-skills/research/new-strategies/crosslead_v2_forward.py)

The [portable evidence](crypto-trader-skills/research/new-strategies/crosslead_v2_evidence.json.gz) contains seven external open, close and taker-volume aggregates for every symbol and decision, and the Delta trade/mark minutes around all 16 signals. Run `python -B crosslead_v2_verify.py check` from this directory to rebuild the decisions, validate all priced leg amounts and reconcile the counts. The [24-source manifest](crypto-trader-skills/research/new-strategies/crosslead_v2_manifest.json) identifies the original compressed per-period receipts. With those archives in the registered local cache, `python -B crosslead_v2.py` reproduces the complete replay. `python -B crosslead_v2_capture.py` fetches the raw public inputs when absent.

</details>

<details>
<summary>Can an outside price identify a four-coin opportunity?</summary>

Original file · [crossvenue-observations.md](crypto-trader-skills/research/new-strategies/crossvenue-observations.md)

Six clock observations on 2 December 2026, 19:30–19:55 UTC, at five-minute intervals. These historical observations use the existing Delta India testnet tape. The price comparison is exploratory.

| Market | Matched clocks out of six | Best-side gross difference from the external trade, bp | Clocks clearing the allowance |
| --- | ---: | ---: | ---: |
| BTC | 5 | +0.17 to +0.45 | 0 |
| ETH | 4 | −0.06 to +1.07 | 0 |
| SOL | 4 | +116.27 to +119.56, all sell-side | 4 |
| XRP | 4 | −2.12 to 0.00 | 0 |

Only 19:45 UTC had four matched markets. Zero observed clocks had four eligible legs. All 17 matched market observations had at least three displayed contracts on the selected Delta side. The four SOL entries at 19:30, 19:35, 19:40 and 19:45 illustrate the difference between a persistent premium and a realized return. The first three Delta bid-to-ask ten-minute hypothetical shorts returned −8.03, −4.62 and −8.03 bp before costs, or −25.83, −22.42 and −25.83 bp after the 17.8 bp research budget. The fourth exit quote failed the freshness check. These were overlapping observations without submitted orders or verified fills.

#### Reproduction and interpretation

1. Load the archived finalized chunks of public stream `run-1796239693917-5572` through `book_inputs.load_archive` in prospective mode. At each Unix second from 1796239800 through 1796241300 in increments of 300, use `get_book(t)` and require at most three seconds of quote/exchange age under that adapter.
2. Fetch Binance USD-M aggregate trades for each matching USDT perpetual, with `startTime=t*1000-1500`, `endTime=t*1000-1` and `limit=1000`. Discard empty or capped responses. Pick the trade with greatest exchange timestamp then aggregate ID. The matched prices were 12–749 milliseconds old. These are exchange timestamps from a later retrieval. External feed arrival timestamps and simultaneous executable external depth were unavailable. [Binance public market data](https://fapi.binance.com/fapi/v1/aggTrades?symbol=BTCUSDT&startTime=1796239798500&endTime=1796239799999&limit=1000)
3. Use the Coinbase USD spot close for the completed, positive-volume 60-second candle starting at `t-60`. The conservative allowance is 17.8 bp for the modeled Delta round trip (5.9 bp commission and 3 bp execution drag per side), plus a fixed 10 bp buffer and the absolute percentage difference of Coinbase spot from the Binance perpetual, in bp. This difference also absorbs quote-currency and inter-venue effects. Coinbase candle-end timestamps do not identify the last trade's exact age. [Coinbase historical candles](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-product-candles)
4. Gross buy comparison is 10,000 × (reference − ask) / ask. Gross sell comparison is 10,000 × (bid − reference) / bid. Compare the better direction with the allowance and check displayed depth on its required side. For the separate SOL ten-minute diagnostic, cover at Delta's fresh ask exactly 600 seconds later and subtract the 17.8 bp round-trip budget from the observed quote-to-quote return.

The large SOL premium persisted across the observable ten-minute exits. Realizing a cross-venue spread would also require external executable quotes, an available hedge and its costs. The present evidence supports neither a four-leg entry rule nor promotion of a SOL ten-minute trade. The observation period spans 25 minutes on one day.

</details>

<details>
<summary>Can similar historical days identify a winning basket?</summary>

Original file · [day_analogue_readout.md](crypto-trader-skills/research/new-strategies/day_analogue_readout.md)

The cost filter admitted zero simulated baskets in 30 held-out calendar days. Of 1,712 four-coin directional forecasts, the unfiltered directions would have covered estimated fees and execution costs at just 164 ten-minute mark endpoints (9.58%). Always long covered them at 217 of those same 1,712 endpoints (12.68%). These figures measure directional forecasts on mark prices. The policy itself abstained, so it has no observed win rate or trade P&L. [Frozen test design](crypto-trader-skills/research/new-strategies/day_analogue_protocol.md) · [Full results](crypto-trader-skills/research/new-strategies/day_analogue_results.json)

| UTC test block | Scheduled | Incomplete history | Zero direction | Four directions | Wins if all forecasts taken | Always-long wins | Passed both cost checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| October 1–15 | 1,080 | 244 | 46 | 790 | 57 | 74 | 0 |
| November 1–15 | 1,080 | 140 | 18 | 922 | 107 | 143 | 0 |

The training library contained 3,686 historical examples from 76 dates through August. Each prediction used one example per date. Eleven distinct dates determined direction and the next eleven tested whether trading in that direction had covered costs under stress. Only one November forecast had at least six wins among its eleven cost checks, and its mean stressed return was negative or zero. October had no six-win forecast. On the identical eligible clocks, following every predicted direction would have produced summed hypothetical net markouts of −$925.12 in October and −$907.89 in November. These ignore position admission, stops, targets and fill prices. They cannot be booked as a portfolio loss.

A second calculation reconstructed all training dates, ranked individual examples globally, kept only the nearest example per date, repriced the eleven projected round trips and independently verified every test block's vote distribution, admissions, directional wins and candidate markout total. Both blocks failed the historical qualification. The next registered public and account tests operate on their own rules. [Scorer](crypto-trader-skills/research/new-strategies/day_analogue.py) · [Independent check](crypto-trader-skills/research/new-strategies/day_analogue_checks.py)

</details>

<details>
<summary>Depth replenishment at 03:45 UTC on December 3</summary>

Original file · [depth_replenishment_0345.md](crypto-trader-skills/research/new-strategies/depth_replenishment_0345.md)

**Zero of four coins formed the registered queue pattern.** The public tape crossed the entire decision and entry window at 03:45:02.020 UTC. All four coins had three valid relative-clock feature snapshots with increasing book updates and an eligible, size-supported quote within the two-second entry window. The rule required two patterns, including BTC or SOL. It proposed no four-coin basket. The 03:55 endpoint falls outside this checkpoint. No trade, fee or net return is attributed to this observation. [Frozen rule](crypto-trader-skills/research/new-strategies/depth_replenishment_protocol.md) · [Public receipts](crypto-trader-skills/research/new-strategies/depth_replenishment_0345_evidence.json.gz)

| Coin | Smallest displayed top size across both sides of the four selected quotes, contracts | Why the pattern failed |
|---|---:|---|
| BTC | 1,568 | The deeper imbalance had the wrong sign and the midpoint drift exceeded one initial spread. |
| ETH | 1,305 | The near-imbalance shift was below 0.20, both imbalance signs failed and the midpoint drift exceeded one initial spread. |
| SOL | 1,087 | The near-imbalance shift was below 0.20 and nonmonotonic, the final near sign failed, and the midpoint drift exceeded one initial spread. |
| XRP | 79,516 | The deeper imbalance had the wrong sign. |

The strict wall-clock sensitivity admitted zero of four entry books. For all 16 selected receipts the exchange publication timestamp was **112.748–117.678 ms later** than the local receipt clock. Displayed size exceeded the required three contracts on both sides throughout the selected snapshots. An actual order execution would require additional evidence.

The portable extract includes the original capture-start record and all 192 consecutive public tape records numbered 17,032 through 17,223. It spans both edges of the four sampling windows. Its original compressed stream prefix contained 726,426 bytes with SHA-256 `0705b2cc01cc7fe764a58d220a603862429b553a255b9282ea89f79a708c6955`. Running `python -B depth_replenishment_0345_check.py` checks wall and monotonic receipt order, reconstructs the selections, recalculates the features, and verifies strict-clock failure. The independent calculation and the registered scorer agreed on both outcomes. [Independent verifier](crypto-trader-skills/research/new-strategies/depth_replenishment_0345_check.py) · [Registered scorer](crypto-trader-skills/research/new-strategies/depth_replenishment.py)

</details>

<details>
<summary>Dollar reference signal on four crypto contracts</summary>

Original file · [dollar_anchor_readout.md](crypto-trader-skills/research/new-strategies/dollar_anchor_readout.md)

Only one of 135 scheduled decisions passed the fixed 17.8 bp hurdle. At 15:20 UTC on December 1, 2026, USD-denominated EUR fell 22.03 bp and PAXG fell 84.47 bp over the registered interval. The short basket lost $2.2665 gross on production public candles. Estimated fees of $0.5370 and drag of $0.2730 took its modeled net result to **−$3.0765**. At 1.5× execution costs the loss reached $3.4816. Both matched controls went long and gained $1.4565 net. A prior-minute inactivity check blocked the demo entry. Its independently priced ten-minute mark endpoint was −$3.1015. No order was placed. One modeled outcome cannot estimate a future win rate.

| UTC dates in 2026 | Scheduled | Missing source inputs | No common sign | Same sign below hurdle | Primary baskets |
|---|---:|---:|---:|---:|---:|
| Nov 11–20, relevant weekdays | 72 | 0 | 33 | 39 | 0 |
| Nov 22–Dec 1, relevant weekdays | 63 | 0 | 27 | 35 | 1 |

The prespecified secondary comparison included all 75 sign-consensus clocks, including the primary signal. With independent capital per opportunity, the production baskets made **$1.4619 gross and lost $61.1769 after estimated fees and drag**, with 21 profitable baskets. The matching reversed and all-long baskets also lost money across the two blocks. This comparison shares selection dates and observations with the primary test and cannot serve as independent confirmation.

| Block | Venue | Standalone wins / settled / signals | Standalone gross | Net | Stressed net | Sequential settled | Sequential net | Sequential maximum drawdown |
|---|---|---|---:|---:|---:|---:|---:|---:|
| First | Demo | 5 / 14 / 39 | −$4.3728 | −$16.6206 | −$22.7445 | 3 | Unknown | Unknown |
| First | Production | 11 / 39 / 39 | +$2.7084 | −$31.1967 | −$48.1492 | 16 | −$16.1512 | $20.2846 |
| Second | Demo | 4 / 10 / 36 | +$5.4117 | −$2.4724 | −$6.4144 | 0 | Unknown | Unknown |
| Second | Production | 10 / 36 / 36 | −$1.2465 | −$29.9803 | −$44.3471 | 29 | −$26.1175 | $32.7338 |

The sequential production account vetoed 23 and 7 plans respectively, including the effects of evolving capital and risk budgets. Each demo sequential path suspended at its first unknown admitted exit. Candle volume and modeled fill prices cannot establish actual order-book depth. The two historical windows had been used in earlier studies, and EUR/USDT and PAXG/USDT reflect prices on Binance, including trading frictions specific to those markets. This strategy has insufficient evidence for promotion.

The replay used trade-backed Binance quotes and Coinbase USD per USDT, with the last input candle closing five minutes before each decision. Independent verification used exact rational arithmetic for each classification, 30 original checksum-verified Binance archives, 15 Coinbase candle responses and 120 original production Delta candle responses. The verifier reconstructed price paths, individual mark-triggered exits, costs, portfolio gates and drawdowns. Source schema and timestamp conventions are documented by [Binance](https://github.com/binance/binance-public-data#spot) and [Coinbase](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-product-candles).

Run `python dollar_anchor.py` in the research directory for a portable replay using committed snapshots. Run `python dollar_anchor.py --capture` to rebuild source selections with the project research caches. Run `python dollar_anchor_checks.py` for an independent raw-source cross-check with the raw market caches present.

</details>

<details>
<summary>Independent dual-USD audit</summary>

Original file · [dual_usd_checks_readout.md](crypto-trader-skills/research/new-strategies/dual_usd_checks_readout.md)

The independent replay reproduced **1,440 decisions, eight proposals and zero executable admissions**. Coinbase USDT-USD reports dollars per USDT. Multiplying that price by Binance USDT per coin yields dollars per coin. The six calibration ratios use only prior closes. The seventh close forms the target, five minutes before decision time. The audit compared every stored input and every absence at the required timestamps against 110 original Coinbase pages and 22 original Binance/Delta market archives. [Verifier](crypto-trader-skills/research/new-strategies/dual_usd_checks.py)

| First reason reported | Nov 11–20 | Nov 22–Dec 1 |
|---|---:|---:|
| Inactive or absent latest Delta trade candle | 292 | 400 |
| Dollar targets disagree | 279 | 226 |
| Remaining move below basket hurdle | 146 | 89 |
| Proposal | 3 | 5 |

The first-reason convention understates how often a stale or absent trade candle coexisted with another veto. Counting every coin and allowing overlapping reasons gives 433 and 569 clocks with at least one inactive feature trade, respectively. All external references were present. Seven proposals lacked an active prior Delta trade minute at the execution step. On the eighth, the four-leg remaining projected move was **$3.0230** versus a **$1.4249** hurdle, but BTC had already crossed its target. The rule requires positive remaining room on every leg. No other candidate or execution was lost in the data extraction. [Clock and veto audit](crypto-trader-skills/research/new-strategies/dual_usd_checks_results.json)

| Conditional ten-minute mark estimate after modeled costs | Nov 11–20, 3 proposals | Nov 22–Dec 1, 5 proposals | Combined positive outcomes |
|---|---:|---:|---:|
| Original direction | −$3.9332 | −$4.7499 | 0 / 8 |
| Every leg reversed | −$1.8049 | −$3.3404 | 3 / 8 |
| All long | −$3.6474 | −$4.2848 | 2 / 8 |

The comparison uses mark opens at the decision and ten minutes later, with three-contract sizing and 8.9 bp on each side. Reversal and all-long both lost in aggregate in each period. Marks do not establish synchronized fills, stop/target execution or realized account P&L. Zero admitted trades leaves the executable win rate undefined.

Run `python -B dual_usd_checks.py` for the portable replay. Add `--sources` to compare both included and omitted timestamps with the originally downloaded market files in the research cache.

</details>

<details>
<summary>Do two dollar price references agree on a tradable gap?</summary>

Original file · [dual_usd_readout.md](crypto-trader-skills/research/new-strategies/dual_usd_readout.md)

Eight of 1,440 scheduled clocks cleared the external-reference and cost test. Seven proposals had an inactive Delta traded minute immediately before entry. On the eighth, prices had moved enough to erase the projected edge or cross a target. The model admitted no basket. All eight ten-minute reference-mark returns were negative after modeled costs, totaling −$8.68. These were mark-price outcomes. The account P&L attributable to executed trades and its win rate are unmeasured. [Frozen rule](crypto-trader-skills/research/new-strategies/dual_usd_protocol.md) · [Decision results](crypto-trader-skills/research/new-strategies/dual_usd_results.json)

| 2026 UTC period | Scheduled | Inactive feature close | References disagreed | Below cost | Signals | Three-contract baskets admitted | Net on signal mark endpoints |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nov 11–20 |720|292|279|146|3|0|−$3.9332|
| Nov 22–Dec 1 |720|400|226|89|5|0|−$4.7499|

Each block supplied 2,892 five-minute Coinbase candles per pair, including the USDT-USD conversion series. Earlier local mark-to-external ratios adjusted the two reference levels independently. A complete latest feature was embargoed for five minutes before each decision. Both sources had to put the target on the same side of the latest local trade. Such agreement on historical closes did not survive entry availability and costs here. No new demo order was sent. [Coinbase observations](crypto-trader-skills/research/new-strategies/dual_usd_spot.json.gz) · [Delta and Binance observations](crypto-trader-skills/research/new-strategies/dual_usd_inputs.json.gz) · [Coinbase candle fields](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-product-candles)

</details>

<details>
<summary>Cross-coin liquidation exhaustion · first prospective checkpoint</summary>

Original file · [event_clock-readout.md](crypto-trader-skills/research/new-strategies/event_clock-readout.md)

The first sealed window after enrollment contained two long-liquidation updates and **zero qualifying proposals**. Both ETH and SOL carried an exchange event time of 21:19:56.821 UTC. ETH's publication clock matched its local receipt, while SOL's publication clock was two milliseconds ahead of local receipt. Under the registered timing rule, SOL could not supply a second fresh coin. There were zero modeled entries or exits and no realized fills. Win rate and net per basket are undefined. [Timestamped inputs and results](crypto-trader-skills/research/new-strategies/event_clock-first.json)

The protocol was frozen before enrollment at 21:16:00 UTC. The earlier 27 liquidation records motivated the study and have no role in the prospective count. The first checkpoint includes sealed Bybit receipts through 21:19:57.098 and Delta books through 21:19:59.955 UTC. The study's time limit is 22:27:43.592 UTC or earlier Bybit termination. Any modeled exposure that outlasts current sealed books remains pending until the books seal or coverage ends. Public quotes describe displayed liquidity, and the one-second exit grid may miss intervening bracket touches. [Frozen design](crypto-trader-skills/research/new-strategies/event_clock-protocol.md) · [Replay](crypto-trader-skills/research/new-strategies/event_clock.py)

Run `python -B event_clock_checks.py` to check fixtures covering timing, cross-coin agreement, invalid observations, simultaneous events and later control messages, depth, both directions, costs, the ten-minute deadline and incomplete exit coverage. From this directory run `python -B event_clock.py BYBIT_RUN DELTA_RUN OUTPUT.json` for a later sealed checkpoint. Use the registered run paths listed in the [public observer report](crypto-trader-skills/research/new-strategies/liquidation-observer.md).
#### Clock evidence after the first checkpoint

Through the sealed 21:35 UTC window, 78 of 79 prospective items had a feed publication timestamp 1–7 ms ahead of the locally recorded receipt. The event timestamps themselves preceded or equaled receipt in all 79 cases. The frozen rule accepted one item for clustering. These observations measure timestamp differences. [Sealed observations](crypto-trader-skills/research/new-strategies/event_clock-times.json)

Eight consecutive reads of Bybit's public REST clock yielded an intersecting server-minus-local clock interval of +8.36 to +171.79 ms, assuming each reply was generated between the local send and receive times and the offset was stable during the sample. The later REST sample cannot determine the earlier WebSocket publisher's exact clock. Keep the original study as recorded. A future timing study can record both clock bounds before each decision and distinguish exchange publication age from time since local receipt. [Clock samples](crypto-trader-skills/research/new-strategies/event_clock-offset.json) · [Bybit clock documentation](https://bybit-exchange.github.io/docs/v5/market/time)

#### Final prospective result

Both registered recorders reached their time limits on December 2, 2026. The frozen decision window ran from just after 21:16:00.000 through 22:27:43.592 UTC. It contained **290 liquidation items and zero qualifying cross-coin proposals**. BTC contributed 150 items, ETH 67, SOL 41 and XRP 32. One ETH long-liquidation item passed the timing checks. For 287 items the publication clock was ahead of local receipt. Two more had both event and publication clocks ahead of receipt and failed the earlier acknowledged-coverage check. With only one accepted item, no two different coins could meet the rule in a common 60-second interval. The margin and execution checks consequently received zero baskets. Modeled entries, open exposures, closes and submitted orders all totaled zero. Win rate, net per basket and drawdown from trades are unavailable. This recording measures signal availability in one roughly 72-minute window. [Final item-level replay](crypto-trader-skills/research/new-strategies/event_clock-final.json)

An independent pass verified compressed and expanded chunk hashes, row counts and contiguous local sequence numbers over all 19 Bybit chunks (1,018 records) and 25 Delta chunks (301,937 records). All 290 enrolled items matched the normalized raw receipts, and the first 289 were identical to the [saved checkpoint](crypto-trader-skills/research/new-strategies/event_clock-reserve.json). Two Delta receipt-clock reversals of 5 ms each occurred before enrollment. Neither feed had a receipt-clock reversal during the decision window. The terminal records at 22:27:43.773 and 22:33:20.113 UTC identify recorder shutdown. Decision eligibility ends at the registered cutoff. [Frozen rule and window](crypto-trader-skills/research/new-strategies/event_clock-protocol.md)

</details>

<details>
<summary>Does a recently republished top-of-book quote change the result?</summary>

Original file · [executable_heartbeat.md](crypto-trader-skills/research/new-strategies/executable_heartbeat.md)

Four five-minute decision times had a usable four-coin basket at entry and exactly ten minutes later. Even choosing the best of all 16 long/short combinations after seeing the exit, all four lost money after crossing the spread and paying the modeled taker fee. The earlier three-second last-update rule admitted one of these four.

| UTC on 2 December 2026 | Best net USD after fees |
| --- | ---: |
| 19:30 to 19:40 | −0.43544 |
| 19:35 to 19:45 | −0.52255 |
| 19:40 to 19:50 | −0.28420 |
| 19:45 to 19:55 | −0.31276 |

Delta documents a regular L1 publication interval of 100 milliseconds and a maximum of five seconds when data stays unchanged. The test used 99,658 native L1 frames from the same nine sealed chunks as the original audit. Each decision required a message both published and locally received in the preceding three seconds. A book update between three and fifteen seconds old qualified only if two consecutive, distinct, recent publications showed identical prices and quantities on both sides. The test also checked for future or regressing timestamps, subscription interruptions, and depth for three contracts per symbol. [Delta L1 channel](https://docs.delta.exchange/#ob_l1)

| Decision schedule | Funding-clear 10-minute pairs, strict | With confirmed republications | Maximum disjoint periods with confirmations |
| --- | ---: | ---: | ---: |
| Every five minutes | 1 | 4 | 2 |
| Every ten minutes | 0 | 2 | 2 |
| Every second | 328 | 1,295 | 3 |

The added 967 one-second pairs had a slightly more favorable price distribution. The best direction combination was profitable on 109 of them, compared with 25 of the 328 original pairs. The average best-combination net result was −$0.2951 on the added clocks and −$0.3236 on the original clocks. Selling all four assets lost after costs on every clock in either group. The cash and risk model admitted all 1,295 pairs at 5× leverage and $136.80 model capital.

For an always-long basket, the average sum of adverse per-leg midpoint moves from entry to deadline was $0.0453 on the added clocks and $0.0479 on the original ones. This measures endpoint price movement. Determining adverse selection on executed orders would require linked account fills. All observations came from one short session, and nearby start times share most of the same market movement.

The JSON records all 16 patterns, the strict and expanded results on the same native tape, and the eight bid/ask observations for each reported five-minute pair. The assumed taker fee is 0.059% per side. Funding-hour crossings were excluded. The comparison uses displayed size and excludes additional order latency and market impact. [Detailed evidence](crypto-trader-skills/research/new-strategies/executable_heartbeat.json)

</details>

<details>
<summary>Would zero closing fees have made the demo trades profitable?</summary>

Original file · [external_fee_effect_readout.md](crypto-trader-skills/research/new-strategies/external_fee_effect_readout.md)

**No. With the 209 observed trades held fixed, waiving every closing commission including its GST would have reduced the loss from $23.9012 to $12.9978.** Winners would have increased from 49/209 (23.44%) to 68/209 (32.54%). All five coins would still have lost money in aggregate. The ledger recorded −$2.0640 of price P&L and −$0.0293 of funding. Even removing both entry and exit commissions from the same fills leaves −$2.0933. [Grouped results](crypto-trader-skills/research/new-strategies/external_fee_effect_summary.json)

| Contract | Closed trades | Gross price P&L USD | Entry fees USD | Closing fees USD | Actual net USD | Net with zero closing fees USD | Wins, actual → hypothetical |
|---|---:|---:|---:|---:|---:|---:|---:|
| BTCUSD | 47 | +0.4770 | 4.7327 | 4.7330 | −9.0078 | −4.2748 | 10 → 16 |
| ETHUSD | 61 | +0.7545 | 1.7364 | 1.7368 | −2.7295 | −0.9927 | 16 → 25 |
| SOLUSD | 36 | −3.0300 | 4.2947 | 4.2931 | −11.6178 | −7.3247 | 8 → 8 |
| XRPUSD | 60 | −0.0885 | 0.0931 | 0.0931 | −0.2753 | −0.1822 | 15 → 19 |
| DOGEUSD | 5 | −0.1770 | 0.0475 | 0.0474 | −0.2708 | −0.2234 | 0 → 0 |
| **All** | **209** | **−2.0640** | **10.9045** | **10.9034** | **−23.9012** | **−12.9978** | **49 → 68** |

**How the amounts were measured.** The November 18–19, 2026 demo ledger contained 209 verified long trades of three contracts each. Each had one opening and one closing taker fill. All 418 fills matched individual USD commission postings, including the pre-tax charge and GST, and all 209 reconciled to the workbook. The counterfactual adds only the observed qualifying closing charge to each trade's actual net. The total add-back is $10.90339431, including $1.66322962 in closing GST. No fill used credits. The underlying entry, exit, funding and hold duration remain the empirical values. This is a same-fill cost sensitivity and gives no estimate of future win probability. [Checker](crypto-trader-skills/research/new-strategies/external_fee_effect.py)

**Duration and offer terms.** Delta India lists a 30-minute window for BTCUSD and ETHUSD, and 15 minutes for the other futures covered here. Each observed holding time, measured between its actual fills, was between 10 minutes 0.86 seconds and 12 minutes 32.26 seconds. All 209 therefore meet the published time condition. Delta requires prior consent from an eligible KYC-verified user and excludes certain account categories. The available evidence does not establish participation, demo/API applicability or a retroactive credit. [Futures Scalper Offer](https://www.delta.exchange/support/solutions?articleId=80001149608)

**Rates.** Delta's examples quote 0.02% maker and 0.05% taker before GST. The fees page specifies 18% GST on trading fees. In this historical demo sample, the recorded pre-tax charge on every fill instead reconciled to 0.045% of the recorded notional within $0.00000002, plus 18% GST, giving an effective 0.0531%. The calculation uses each recorded charge and makes no assumption about why the historical rate differed. [Delta fees](https://www.delta.exchange/fees) · [Published maker and taker examples](https://www.delta.exchange/support/solutions?articleId=80001149608)

Running `python -B external_fee_effect.py` checks the shared workbook, per-coin aggregates and arithmetic. With the local ledger available, add `--private-ledger PATH` to recheck every fill against its wallet debit and recover the exact fee split. Only grouped results are published.

</details>

<details>
<summary>ETH short-cover price on November 23</summary>

Original file · [family_transfer_exit_audit.md](crypto-trader-skills/research/new-strategies/family_transfer_exit_audit.md)

**Delta India testnet reported $2,726.30 in the first five seconds of the 14:15 UTC exit minute. The available records do not establish that three contracts could have been bought at that price at the deadline.** The strategy modeled a short cover, so the missing historical quote is the sell side of the book, including the quantity offered. The original modeled loss remains in the replay. [Original basket](crypto-trader-skills/research/new-strategies/family_transfer_history.json) · [Public audit evidence](crypto-trader-skills/research/new-strategies/family_transfer_exit_audit.json)

| November 23, 2026 UTC | Five-second trade-price bars | Reported volume |
|---|---|---:|
| 14:14:55–14:14:59 | Open, high, low and close all $1,842.30 | 5 |
| 14:15:00–14:15:04 | Open, high, low and close all $2,726.30 | 2 |
| 14:15:05–14:15:54 | Ten consecutive bars carried $2,726.30 | 0 in every bar |
| 14:15:55–14:15:59 | Open, high, low and close all $1,842.30 | 59 |

The twelve subintervals exactly reproduce the one-minute open, high, low, close and volume of 61. The five-minute trade candle also opened at $2,726.30, while the one-minute mark ranged from $1,814.21026758 to $1,817.89676557. The records come from the same venue's candle service. They narrow the time of reported activity to five seconds without identifying a trade ID, its aggressor, a resting ask, or the precise time within that bin. The subsequent zero-volume bars add no trades. [Delta five-second candles](https://cdn-ind.testnet.deltaex.org/v2/history/candles?symbol=ETHUSD&resolution=5s&start=1795443240&end=1795443359) · [Delta mark candles](https://cdn-ind.testnet.deltaex.org/v2/history/candles?symbol=MARK%3AETHUSD&resolution=1m&start=1795443240&end=1795443359)

**Volume unit.** Delta's REST candle schema supplies a numeric volume field without defining its unit. Its public trade feed labels trade size in contracts. The ETHUSD product specifies 0.01 ETH per contract. On December 3, the same testnet market returned 50 recent prints from 03:02:43 to 03:22:01 UTC. Excluding the first and last five-second bins to avoid partial coverage left 231 bins. In all 32 active bins, the sum of public trade sizes matched candle volume exactly, and the minimum and maximum trade prices matched the candle low and high. The matched size totaled 14,935. If the November candles use this same convention, the extreme-price bin records two contracts of turnover, below the modeled three. Turnover does not measure the available resting quantity. [Delta public trades definition](https://docs.delta.exchange/#trades) · [Delta OHLC schema](https://docs.delta.exchange/#ohlcdata) · [Same-market verification](crypto-trader-skills/research/new-strategies/family_transfer_exit_audit.py)

**Historical tick and quote coverage.** The public recent-trades route returned December 3 prints when queried with the November 23 start and end. The route documents only a symbol filter. The four registered local trade/book archives cover December 2–3 and begin after this November exit. No record inspected identifies a historical ask or an individual print at the exact deadline. The archive therefore supports the reported trade-candle price, while a three-contract fill, exact execution price and realized net P&L remain unknown. Run `python -B family_transfer_exit_audit.py` for the offline reconciliation. [Registered archive coverage](crypto-trader-skills/research/new-strategies/family_transfer_books.json) · [Delta public trades endpoint](https://docs.delta.exchange/#get-public-trades)

</details>

<details>
<summary>Transferring a BTC/ETH volatility-band strategy to four Delta markets</summary>

Original file · [family_transfer_readout.md](crypto-trader-skills/research/new-strategies/family_transfer_readout.md)

**Decision: keep the strategy out of the demo campaign.** It produced 36 historical signals, two baskets with enough active trade candles to model settlement, and two modeled losses. Across the 32 clocks covered by previously recorded native bid/ask tapes, it produced zero signals. Account orders placed by this research: zero.

##### What the catalogue showed

Strategy 3874, Multi-Layer Volatility Band, was positive after modeled costs for BTC and ETH in both Binance 30-minute windows. These were catalogue selection results in USDT. Each market also had one unsettled position per period. The original source uses a 12-bar moving average and true-range bands. Its reported one-unit results depend on market, size, entry rule and holding time. The new Delta rule trades three contracts per coin and looks for four-coin price convergence within ten minutes. [BTC/ETH catalogue replay](crypto-trader-skills/research/delta-pine-liquid-replay.json) · [Pinned original strategy](https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E5%A4%9A%E5%B1%82%E6%B3%A2%E5%8A%A8%E5%B8%A6%E4%BA%A4%E6%98%93%E7%AD%96%E7%95%A5-Multi-Layer-Volatility-Band-Trading-Strategy.md)

| Original catalogue replay | BTC net wins / closed | BTC net USDT | ETH net wins / closed | ETH net USDT |
|---|---:|---:|---:|---:|
| September 23–October 20 IST | 13/17 | +6,337.06 | 7/15 | +46.50 |
| October 21–November 3 IST | 7/7 | +6,183.15 | 6/7 | +224.58 |

The rule buys the two coins furthest below their peers and sells the two furthest above, using deviations from each coin's own 30-minute average measured in units of its recent true range. A sufficiently large difference and a modeled gross move above basket costs are both required. The signal is calculated entirely from closed mark-price minutes with a one-minute embargo. Stops and targets use mark prices, and the settlement model charges 5.9 basis points of fees and 3 basis points of execution allowance on entry and exit. Earlier studies used these Delta dates for other rules, making this historical transfer exploratory. [Frozen specification](crypto-trader-skills/research/new-strategies/family_transfer_protocol.md)

##### What happened on Delta India testnet

| Four-coin basket, USD | November 11–20 UTC | November 22–December 1 UTC |
|---|---:|---:|
| Decision clocks | 2,160 | 2,160 |
| Within band / projected move below costs | 2,127 / 19 | 2,114 / 24 |
| Signals | 14 | 22 |
| Missing active trade in prior minute | 13 | 15 |
| Planner rejected / overlap | 0 / 0 | 5 / 1 |
| Modeled baskets settled / net winners | 1 / 0 | 1 / 0 |
| Gross | +0.4545 | −27.6240 |
| Fees / execution allowance | 0.5634 / 0.2865 | 0.5632 / 0.2864 |
| Net / net with 1.5× costs | −0.3953 / −0.8202 | −28.4736 / −28.8984 |
| Always-long net at same entry | −3.0533 | −1.2656 |
| Reverse-sides net at same entry | −1.3043 | −1.2896 |

Across the two separate simulations, gross was −$27.1695, fees were $1.1266 and the execution allowance was $0.5728, giving **−$28.8689 combined**. Each block had a single realized loss, so its realized peak-to-trough USD drawdown equals its net loss magnitude. Capital resets between blocks. Funding boundaries were excluded. Thin testnet prints, absent historical displayed depth at the two settled clocks and the tiny sample prevent a reliable win-rate estimate. [Full event and control results](crypto-trader-skills/research/new-strategies/family_transfer_history.json)

On November 23 at 14:05 UTC the strategy shorted ETH in the model at an active trade-minute open of $1,819. At the ten-minute deadline, a 61-contract trade candle opened at $2,726.30 and closed at $1,842.30. The mark at that same deadline opened at $1,817.8968. No intervening mark crossed the registered stop or target. The resulting ETH leg loss was $27.3404 after costs against a planned $7.8498 for the whole basket. The candle contains no evidence of an executable three-contract offer at that price. This discrepancy explains most of the modeled loss and shows why a stop-based risk budget cannot guarantee an execution price. The outlying observation remains included. [Portable public price evidence](crypto-trader-skills/research/new-strategies/family_transfer_evidence.json.gz)

Across all 36 signals, gross price direction also failed to generate a profitable mark-to-mark strategy after costs. Candidate mark endpoints won 6/36 and summed to −$21.9589, against 9/36 and −$29.6668 always-long, and 4/36 and −$40.5298 mirrored. These independent per-signal endpoints omit entry admission and protective exits; overlapping endpoints do not form an account equity curve. [Historical endpoint results](crypto-trader-skills/research/new-strategies/family_transfer_history.json)

Four sealed public bid/ask archives from December 2–3 yielded 32 unique clocks with enough recording time until the deadline. Thirteen had a qualifying four-coin entry book, 15 had a qualifying deadline book, and nine had both. All 32 clocks stayed inside the band. Displayed depth had to cover three contracts on both sides of all four markets and pass the original receipt and freshness checks. This yields **zero quote-priced baskets** and no bid/ask win rate. [Native bid/ask audit](crypto-trader-skills/research/new-strategies/family_transfer_books.json)

##### Verification and forward evidence

The portable public extract includes individually time-keyed half-hour high, low and close values, embargoed minute closes, and raw one-minute trade/mark observations around every signal. Independent arithmetic reproduces all 4,320 historical decision classifications, all 36 side assignments and three sets of endpoint calculations. It also checks all eight settled legs against candle admission, the absence of a mark touch, exit chronology and gross, fee, execution allowance, base and stressed P&L. Run `python family_transfer_checks.py` with the extract and historical JSON in the same directory. The public extract SHA-256 is `a11dea3bd1e2cd0b074cb4c6a79cb0becc4a5e8f3b5fb8f2995cea3a83fc2621`. [Verifier](crypto-trader-skills/research/new-strategies/family_transfer_checks.py) · [Supplementary source manifest](crypto-trader-skills/research/new-strategies/family_transfer_sources.json)

Two blind observations were registered before 03:20 and 03:35 UTC on December 3. Each requires a pre-clock public mark decision and reuses the separately registered public quote observer for endpoint receipts. Only signals known before their own clock can count. Keep their outcomes distinct from the historical totals. [Forward registration](crypto-trader-skills/research/new-strategies/family_transfer_forward_registration.json)

At the first clock the band rule declined entry 38.94 seconds before 03:20 UTC. The maximum absolute deviation from the cross-coin median was about 0.763 true ranges, below 2.03904. Projected gross convergence was $0.2980 against the $0.7937 cost threshold. The public four-coin entry book also failed its completeness test. This is a genuine prospective observation with zero eligible trades. [Forward results](crypto-trader-skills/research/new-strategies/family_transfer_forward_results.json) · [Public decision and book receipts](crypto-trader-skills/research/new-strategies/family_transfer_forward_evidence.json.gz)

</details>

<details>
<summary>How much of the demo loss can the fill references explain?</summary>

Original file · [fill_reference_checks_readout.md](crypto-trader-skills/research/new-strategies/fill_reference_checks_readout.md)

The original workbook, 418 taker fills and 632 wallet postings reconcile to **−$23.90119818 across 209 closed long positions**. The 208 nonzero trading cashflows sum to −$2.06400, commission on both sides sums to $21.80788456 and six signed funding postings sum to −$0.02931362. One position had zero trading cashflow. The independent reconstruction matched every published attribution field and the selector results for all 65 baskets, both chronological halves, each coin and the fixed four-coin subset.

##### Genuine pre-submit quoted prices

Order-linked preflight receipts contained a ticker bid and ask on **139/209 entries**. BTC coverage was 32/47, ETH 40/61, SOL 24/36, XRP 38/60 and DOGE 5/5. The other 70 matched order records had no preflight quote. Across the 139 receipts, the local quote check occurred before local submission. The interval from exchange ticker timestamp to exchange fill timestamp ranged from 1.114 to 8.133 seconds with a median of 3.417 seconds. The receipts did not retain quantity at the quoted prices.

| Buy-side benchmark on the same 139 entries | Aggregate USD |
|---|---:|
| Pre-submit ask above pre-submit midpoint, weighted by quantity | +0.81075 |
| Actual fill price above pre-submit ask, weighted by quantity | −0.52500 |
| Actual fill price above pre-submit midpoint, weighted by quantity | +0.28575 |
| Actual fill price above the mark attached to that fill, weighted by quantity | +0.62972269 |

Of 139 fills, 49 bought below the earlier ask, 62 at it, and 28 above it. The $0.28575 is a measured midpoint comparison. Changes in the quote during the intervening seconds and the unobserved quantity at the touch prevent identifying a pure spread or market-impact cost. The per-order closing-attempt records contained no bid/ask. A separate check of captured 15/30-minute shadow books and candidate depth snapshots found zero matches at a three-second or 15-second freshness budget, requiring three displayed contracts on both sides and correct source/receipt chronology. Entry snapshots also had to be available by basket creation. The protective quote tape started after the final campaign close.

##### How far can substitution of the fill mark change the result?

The exchange attached a mark and a spot reference to each fill. The references carry no order-book size, queue or bid/ask. Below, actual sizes, charged commissions, times and funding are held fixed. For each side the calculation replaces only a price worse than its same-fill mark and keeps every more favorable price. This is the most generous improvement available from that specific substitution.

| Price substitution | Maximum gain vs actual | Hypothetical net | Winning positions |
|---|---:|---:|---:|
| None | $0 | −$23.90119818 | 49/209 |
| Only adverse entry differences | $1.33054132 | −$22.57065686 | 53/209 |
| Only adverse exit differences | $1.57874783 | −$22.32245035 | 53/209 |
| Both sides, retaining favorable fills | $2.90928915 | −$20.99190903 | 56/209 |

With every entry and exit marked, including forfeiting favorable deviations, hypothetical net was −$21.44629577. Available records establish no upper limit on what a different executable order, timing or trading strategy might have earned. They support the narrower conclusion that replacing adverse prices by these reference marks would still leave a material loss.

##### Causal selector check

Filtering all prior exits directly by original creation time reproduced 13 accepted baskets, four winners and **−$4.30023278**. The earlier 32 baskets yielded 3/6 accepted winners and −$1.80592511. The later 33 yielded 1/7 and −$2.49430767. The exact BTC/ETH/SOL/XRP subset had 1/5 accepted winners and −$3.47654334. Every exchange commission posting used as prior evidence predates its next evaluated basket. Local receipt time of each reference is unavailable. The original campaign supplied observations even for baskets this simulated filter would have skipped.

Only grouped metrics are exported. On the original host, run `python -B fill_reference_checks.py` to repeat the read-only check using the local ledger, order journal, wallet postings, research captures and original workbook. [Independent aggregate results](crypto-trader-skills/research/new-strategies/fill_reference_checks_results.json) · [Original protocol](crypto-trader-skills/research/new-strategies/fill_reference_protocol.md) · [Original decomposition](crypto-trader-skills/research/new-strategies/fill_reference_results.json)

</details>

<details>
<summary>Where the November demo account lost money</summary>

Original file · [fill_reference_readout.md](crypto-trader-skills/research/new-strategies/fill_reference_readout.md)

The exchange attached a spot and a mark reference to both actual taker fills of each of the 209 three-contract longs. The combined spot movement over their exact holding periods was **+$0.50834**. The change in mark relative to spot was −$0.11744. That left +$0.39090 of mark movement before execution or fees. The entries averaged worse than the mark in dollar-weighted aggregate (−$1.06982) and the exits also contributed a loss (−$1.38508). The resulting −$2.06400 gross, less $21.80788456 of actual commission plus −$0.02931362 of funding, reproduces the **−$23.90119818** net from the Trades sheet. These are signed totals over the recorded day. For example, the sum of absolute spot moves across positions was $28.27999. [Aggregate decomposition and per-coin figures](crypto-trader-skills/research/new-strategies/fill_reference_results.json) · [Workbook and source checks](crypto-trader-skills/research/new-strategies/fill_reference.py)

SOL accounted for −$2.05397 of the −$2.45490 combined entry and exit difference versus marks. BTC's combined difference was less than one cent. Perpetual marks and index references can differ from executable prices. The observed difference includes the effect of when the references and trades were reported. Substituting the same marks for the actual fills would have produced 56 profitable legs instead of 49 and a net loss of $21.44630 after the actual charges. The number of profitable baskets stays at 14 of 65. Substituting spot instead produces 53 profitable legs, 14 profitable baskets and a $21.32885 loss. No executable trade at either reference is assumed.

##### Did the last completed trade help choose the next basket?

On each original decision we compared the last completed spot move for each proposed coin with what its previous real trade had cost. The registered filter only used prior same-coin trades closed less than one hour before batch creation. Every coin in a proposed basket had to have prior evidence. Quantities stayed at three contracts. Accounts that followed the filter alone would not necessarily observe hypothetical skipped fills. [Frozen method](crypto-trader-skills/research/new-strategies/fill_reference_protocol.md)

| Actual historical cohort | Selected | Net-positive baskets | After-fee net |
|---|---:|---:|---:|
| All original basket compositions | 13 | 4 | −$4.30023 |
| First 32 decisions | 6 | 3 | −$1.80593 |
| Last 33 decisions | 7 | 1 | −$2.49431 |
| Exact BTC, ETH, SOL and XRP subset | 5 | 1 | −$3.47654 |

Among the remaining baskets, 49 failed the cost comparison (10 winners, net −$16.27044) and three lacked usable recent history (zero winners, net −$3.33053). The 13 selected averaged a $0.331 loss; the 49 rejected averaged a $0.332 loss. This filter supplied no material improvement in mean net payoff on its source day. It does not qualify for an account order. The dated ledger contains no independent second trading day for this same-fill test.

</details>

<details>
<summary>How often the four-coin studies had a usable opportunity</summary>

Original file · [forward-funnel.md](crypto-trader-skills/research/new-strategies/forward-funnel.md)

From 19:20 through 20:45 UTC on December 2, 2026, the two public Delta demo observers recorded 18 distinct five-minute decision times. Both observers sampled 14 of those times. One time produced a complete four-coin passive proposal. Two rules proposed prices at that same time. The signed basket study produced zero four-coin signals. These are public proposals and observations. The receipts cannot establish executions or a winning percentage.

| Stage | Original observation window | Successor decisions at 20:40 and 20:45 | Combined |
| --- | ---: | ---: | ---: |
| Passive decisions observed | 16 | 2 | 18 |
| Passive decisions within the time window | 15 | 2 | 17 |
| All four passive histories complete and on time | 2 | 0 | 2 |
| Unique times with a four-coin passive candidate at decision and placement | 1 | 0 | 1 |
| Signed basket decisions with all 8 historical series | 12 | 2 | 14 |
| All four coins passed the signed basket’s initial activity and price checks | 5 | 1 | 6 |
| Those clocks also clear of a funding boundary | 4 | 1 | 5 |
| Signed basket clocks with at least one four-coin signal | 0 | 0 | 0 |
| Signed basket clocks with four fresh decision books | 0 | 0 | 0 |

**Passive study.** Only 19:40 and 20:20 had all 24 required bars on every coin within the decision window. Both were clear of the funding boundary. At 19:40, both the peer-dip bid and the volume-node rule generated four prices that passed the decision and placement checks. At 20:20 neither generated four prices. Incomplete two-hour histories affected XRP at 11 times, SOL at 10, and ETH at one; some overlapped. A missing history leaves that rule’s four-coin decision incompletely observed. It cannot show that the underlying market lacked an opportunity. The initial and revised collectors used different quote-freshness checks, which are retained as recorded.

**Signed basket study.** The raw trade and mark histories were present on all 14 clocks. Eight had zero traded volume in the latest five-minute candle on at least one coin. XRP was inactive on seven clocks, SOL on three, and the two coincided on two clocks. The other six clocks had sufficient inputs to evaluate the registered price rules. None met the conditions for a simultaneous four-coin position. No complete executable book was observed under the three-second freshness rule, but an improved quote feed alone would have admitted zero additional signals on these clocks.

The observation window covers one session, and consecutive decisions reuse 23 of 24 historical bars. It supports the observed counts above. Estimating a dependable waiting time or applying an independent-trials confidence interval would overstate the evidence. The [per-clock audit](crypto-trader-skills/research/new-strategies/forward-funnel.json) includes the public source identities, receipt digests, raw rule counts and the 20:46:15 UTC cutoff.

</details>

<details>
<summary>Could past fee coverage identify the next affordable price move?</summary>

Original file · [frontier_predict_readout.md](crypto-trader-skills/research/new-strategies/frontier_predict_readout.md)

**Decision: keep this selector in research.** Of the 24 baskets that could be classified using a workbook already saved before entry, 3 of 11 high-scoring baskets and 3 of 13 low-scoring baskets had enough price movement to pay fees with a perfectly chosen common direction. That is a 4.20 percentage-point difference. Its 95% four-basket block-bootstrap interval stretches from −30.00 to +37.06 points. Ranking by the continuous score gave AUC 0.611. The selected baskets still lost money even when granted the better common direction after the fact.

| Prediction | Room to cover fees | No room to cover fees | Baskets | Observed cover rate |
|---|---:|---:|---:|---:|
| High | 3 | 8 | 11 | 27.27% |
| Low | 3 | 10 | 13 | 23.08% |

The original 209 verified demo legs formed 65 decisions in one Indian accounting day. For a leg to count as past evidence, a strictly earlier committed workbook had to show it verified with its exit, fees and funding. We inspected all 55 workbook versions in the pinned campaign history. Thirty-six decisions preceded the first available workbook checkpoint. Five more lacked four verified prior legs for at least one coin. The first 32 decisions yielded no scorable forecasts. All 24 scored baskets came from the later 33, preventing a comparison across halves. The nearest qualifying checkpoint preceded its scored decision by 146.89 seconds; the nearest included source exit preceded its decision by 643.33 seconds. These timestamps demonstrate earlier local publication in the workbook history, while the strategy's actual use of these numbers at the time is unknown.

For each coin, the score compared the last three verified legs' cost-cover frequency to all its available prior verified legs. Both inputs ignore direction. The basket forecast used their equal-coin mean, and no observed score equaled the zero cutoff. Subsequent labels sum the four or fewer trades before choosing one common direction. A basket can therefore miss even when several coins individually covered fees. The signal assumes the recorded coin composition was knowable before entry. [Frozen protocol](crypto-trader-skills/research/new-strategies/frontier_predict_protocol.md) · [Original after-fee ceiling](crypto-trader-skills/research/new-strategies/payoff_frontier_readout.md)

| Outcome in USD | All 24 scored baskets | 11 selected | Equal-risk baseline | Selection minus matched |
|---|---:|---:|---:|---:|
| Recorded planned risk | 141.37288 | 55.94194 | 55.94194 | 0.00000 |
| Best common direction in hindsight | −1.33254 | −0.47112 | −0.58154 | +0.11042 |
| Actual long P&L after costs | −10.40920 | −2.89377 | −3.46986 | +0.57609 |
| Best separate direction per coin in hindsight | −0.48654 | −0.06012 | −0.29916 | +0.23904 |

The comparator allocates the selected amount of recorded planned risk across all scored opportunities within the same chronological half and coin composition. Only two of six such groups contained both accepted and rejected baskets. It measures a selection difference at equal aggregate risk. The fractional allocation itself is a benchmark. The long result uses actual observed fills. The two hindsight rows assume the same entry/exit prices and opposite short funding. None introduces another order.

The interval resamples contiguous four-basket blocks across the original 65 decision slots and retains missing forecasts in place. Of 4,000 draws, 3,981 contained both forecast classes. Resampling only the later 33 gives −28.48 to +35.35 points. Neither interval tests another day or proves a profitable direction rule. The independent checker used first appearance in historical commits, verified unchanged published source figures, and reproduced all four cells, the selected long result and the tied-rank AUC. [Aggregate results](crypto-trader-skills/research/new-strategies/frontier_predict_results.json) · [Rebuild](crypto-trader-skills/research/new-strategies/frontier_predict.py) · [Independent check](crypto-trader-skills/research/new-strategies/frontier_predict_checks.py)

</details>

<details>
<summary>Does the unwind after an external funding payment pay Delta trading costs?</summary>

Original file · [funding_release_readout.md](crypto-trader-skills/research/new-strategies/funding_release_readout.md)

**The four-coin rule generated 22 signals across 90 scheduled decisions. None could enter the simulated account.** On 16 signals at least one coin had no active preceding trade minute. On the other six the lowest possible initial margin at 5× was at least $131.97, above the $109.44 allocation. The account had no settled orders and its strategy win rate is undefined. [Registered design](crypto-trader-skills/research/new-strategies/funding_release_protocol.md) · [All decisions and accounts](crypto-trader-skills/research/new-strategies/funding_release_results.json)

| UTC 2026 sample | Decision times | Signals | Inactive prior | Margin veto | Ten-minute candidate wins | Candidate net mark movement | All-long net | All-reversed net | Same directions an hour later |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| October 1–15 | 45 | 17 | 11 | 6 | 1 / 17 | −$21.29 | −$16.50 | −$19.85 | −$21.39 |
| November 1–15 | 45 | 5 | 5 | 0 | 0 / 5 | −$7.26 | +$3.59 | −$2.22 | −$4.12 |

The matched marks use the same four symbols, three-contract quantities, ten-minute holding time and costs across the direction controls. Only one of the 22 candidate price movements covered those costs. Its summed markout was worse than all long in each block. Switching direction or delaying by an hour also failed to yield positive combined markouts. The exact exchange funding records fix the historical ordering of the payments. Contemporaneous delivery time, fillable bid and ask, and private fills are unknown for these simulations. [Original public funding and Delta minute responses](crypto-trader-skills/research/new-strategies/funding_release_inputs.json.gz) · [Existing mark-price archive](crypto-trader-skills/research/new-strategies/delta-basket-repeat.json.gz)

The independent check reconstructs the seven normalized observations from each coin's payment intervals, selects the sides using value cutoffs, and prices all 88 matched endpoints in decimal arithmetic. It verifies each inactive preceding minute and calculates the minimum margin before fees for each planning veto. Run `python -B funding_release.py verify` and `python -B funding_release_checks.py`. [Independent check](crypto-trader-skills/research/new-strategies/funding_release_checks.py)

</details>

<details>
<summary>Two fixed 2025 calendars for historical research</summary>

Original file · [holdout_calendar_readout.md](crypto-trader-skills/research/new-strategies/holdout_calendar_readout.md)

**Delta India production has complete one-minute trade and mark candles for all four coins on all 30 dates. Delta India testnet returned zero candles for the same requests.** The two periods were fixed before checking availability or prior use. This work evaluated timestamps, volume and price-field integrity. Price changes, directions, strategy returns and P&L were left unscored.

##### Four-coin coverage

Each 15-day period contains 1,080 clocks at UTC minutes 05, 20 and 35. The endpoint test requires at least three contracts traded in the entry minute and again ten minutes later on BTC, ETH, SOL and XRP. The path test additionally requires an active trade candle and a mark on all 11 minutes and all four coins. The final column also requires 65 consecutive preceding minutes of the same evidence inside the registered period.

| Fixed UTC dates | Venue | Scheduled | Both endpoints | Full 11-minute path | Path plus warm-up |
|---|---|---:|---:|---:|---:|
| Sep 1–15, 2025 | Production | 1,080 | 1,069 | 1,045 | 973 |
| Sep 1–15, 2025 | Testnet | 1,080 | 0 | 0 | 0 |
| Nov 1–15, 2025 | Production | 1,080 | 1,072 | 1,051 | 980 |
| Nov 1–15, 2025 | Testnet | 1,080 | 0 | 0 | 0 |

All 480 day/coin/series calls succeeded. The 240 production replies each contained 1,440 aligned and valid minute bars. The 240 testnet replies each contained an empty result. No duplicate, off-grid or malformed rows were detected. There were zero paired testnet/production clocks in both blocks. Per-day production coverage for the strictest condition ranged from 58–72 of 72 clocks in September and 55–72 in November. The daily table and timestamp masks preserve the individual dates. [Daily counts](crypto-trader-skills/research/new-strategies/holdout_calendar_results.json) · [Timestamp and volume masks, original URLs and raw hashes](crypto-trader-skills/research/new-strategies/holdout_calendar_coverage.json.gz)

| Production minutes with at least three traded contracts | BTC | ETH | SOL | XRP |
|---|---:|---:|---:|---:|
| September, of 21,600 per coin | 21,596 | 21,600 | 21,577 | 21,524 |
| November, of 21,600 per coin | 21,563 | 21,564 | 21,536 | 21,538 |

##### What these dates can establish

The portfolio rules learned from the 2026 ledger were developed **after** both 2025 blocks. A rule fixed before opening these sealed returns can test transport to an older production market. These periods cannot establish chronological out-of-sample performance for that rule, future demo execution, or available liquidity at a candle's opening price. Historical spreads, account admission, order fills and fees remain separate questions. September's data are 444–458 days old and November's 383–397 days old as of December 3, 2026.

The new-strategies inventory recorded **68 pre-existing market packs and registration/manifest files** and checked calendar dates, timestamp-bearing fields/arrays, public request spans and available raw candle times. The earlier residual-replication study had already registered **all 15 November dates** for testnet. Its sealed five-minute November capture was empty, including the separate November 15 endpoint check. The inventory found no matching September date or production candle timestamp from these blocks in the enumerated files. These checks do not certify unseen dates across other repositories, strategy catalogs, charts, user work or historical third-party data. The two frozen periods have been retained regardless of coverage or overlap. [Inventory and source digests](crypto-trader-skills/research/new-strategies/holdout_calendar_inventory.json) · [Earlier registration](crypto-trader-skills/research/new-strategies/residual_replication_enrollment.json)

##### Verification

The original public response bytes are sealed in 480 compressed files on the research drive. The portable evidence contains no price levels. An independent replay regenerated all day/coin masks from the raw replies and recalculated every per-day and portfolio count using explicit sets of minutes. To verify the portable results run `python -B holdout_calendar_check.py`; on the capture host add `--raw` to verify original replies. The two registered blocks and the zero-testnet finding can now be referenced before registering any new price-outcome test. [Frozen protocol](crypto-trader-skills/research/new-strategies/holdout_calendar_protocol.md) · [Independent checker](crypto-trader-skills/research/new-strategies/holdout_calendar_check.py)

</details>

<details>
<summary>Could the direction in the CPI release pay for a four-coin trade?</summary>

Original file · [inflation_execution_readout.md](crypto-trader-skills/research/new-strategies/inflation_execution_readout.md)

Of 22 official releases, 11 supplied a direction from first-published headline and core monthly CPI changes. Six called for buying and five for selling. Nine produced a tie or disagreement and two lacked the adjacent monthly data. We modeled three contracts per coin in BTC, ETH, SOL and XRP with a ten-minute maximum hold. The primary rule entered one minute after the announced embargo. Actual trader receipt times are unknown. [Frozen protocol](crypto-trader-skills/research/new-strategies/inflation_execution_protocol.md) · [Official release dates, initial prints and hashes](crypto-trader-skills/research/new-strategies/inflation_vintage_events.json) · [Extraction checks](crypto-trader-skills/research/new-strategies/inflation_vintage.md)

| Publication period and market | Starting cash | Directional releases | Primary baskets settled | Winners after costs | Gross P&L | Modeled net P&L |
|---|---:|---:|---:|---:|---:|---:|
| 2025 Delta testnet | $136.80 | 7 | 0 | — | — | — |
| 2025 Delta production public candles | $136.80 | 7 | 0 | — | — | — |
| 2026 through Dec 2 Delta testnet | $136.80 | 4 | 0 | — | — | — |
| 2026 through Dec 2 Delta production public candles | $136.80 | 4 | 3 | 0 | +$0.5214 | −$1.9518 |

In 2025, all seven testnet signals lacked prior recorded activity and the production account model vetoed all seven during planning. In 2026, two testnet baskets lacked sufficient entry volume, one lacked prior activity and one failed planning. For production, $1.63953 modeled commission and $0.83366 execution allowance absorbed the gross gain. The 1.5× cost case lost $3.18838. With zero settled demo baskets, the demo win rate is unknown. [Minute candles and venue-specific terms](crypto-trader-skills/research/new-strategies/inflation_execution_market.json.gz) · [Complete paths and controls](crypto-trader-skills/research/new-strategies/inflation_execution_results.json.gz)

At the same local time seven days earlier, the matched production control lost $3.95824 over the same three measurable 2026 release pairs. The real release date did better in all three pairs, yet each release trade still lost after costs. A five-minute entry delay produced one winner in three and a total loss of $0.63045. In a separate $1,000 starting-cash sensitivity, the 2025 production sample had two winners in seven and lost $7.19356. In 2026 it had zero in four and lost $10.19641, while the single settled demo replay lost $8.82930. These are hypothetical balances and candle-based outcomes.

The reproducibility checks independently rebuilt the 22 clocks, 704 Delta responses, 7,598 source candle rows, 16 year/arm/venue combinations and 336 per-leg reconstructions. They compared cached response bytes with their SHA-256 values and checked Eastern daylight-saving transitions. Four separate test cases passed. Reproduce with `python inflation_vintage.py`, `python inflation_execution.py`, `python inflation_execution_checks.py --check-cache` (requires the local raw-response cache), and `python -m unittest inflation_execution_checks`. [Independent verifier](crypto-trader-skills/research/new-strategies/inflation_execution_checks.py)

**Decision.** Keep this rule in research. The verified sample offers no positive after-cost production result for the primary trade and supplies no original-cash demo execution evidence. Studying earlier news execution requires observed prices at the proposed second and a separate measurement of when a trader received the release. [BLS CPI archive](https://www.bls.gov/bls/news-release/cpi.htm)

</details>

<details>
<summary>Would getting the CPI news sooner have helped?</summary>

Original file · [inflation_latency_readout.md](crypto-trader-skills/research/new-strategies/inflation_latency_readout.md)

**The native Delta five-second archive cannot answer this for the 11 signed CPI releases.** We tested entries five, thirty and sixty seconds after the original US CPI embargo, with a separate ten-minute exit for each. No event had a priceable four-coin basket at any delay on either Delta India venue. Net P&L and the difference between delays are unknown. The loss previously measured at one minute used one-minute candles. The five-second archive did not return the observations needed to reproduce even that delay on the same finer basis.

| Venue and BLS dates | Directed releases | Complete baskets at +5s | At +30s | At +60s | Same releases priced at all three |
| --- | ---: | ---: | ---: | ---: | ---: |
| Testnet, 2025 | 7 | 0 | 0 | 0 | 0 |
| Production, 2025 | 7 | 0 | 0 | 0 | 0 |
| Testnet, 2026 through Dec 2 | 4 | 0 | 0 | 0 | 0 |
| Production, 2026 through Dec 2 | 4 | 0 | 0 | 0 | 0 |

**Why coverage was zero.** The BTCUSD and ETHUSD trade queries were accepted. All 44 event-window responses (11 releases × 2 symbols × 2 venues) contained zero candles. Both venues explicitly restricted five-second data to the traded BTCUSD and ETHUSD identifiers. SOLUSD, XRPUSD and all four MARK: identifiers returned HTTP 400. We verified these restrictions at the first signed event of each year and at the prespecified control. The other release dates carry the confirmed restriction as a separate status. None of the symbols supplied a usable entry/exit pair, even considered alone. The source cannot establish feed-to-order speed or fill probability, and the release embargo is not a timestamp for local news receipt.

**Positive control.** From 14:05 through 14:16 UTC on November 23, 2026, the identical native endpoint and request length returned 133 BTC and 132 ETH bars on testnet; 132 and 31 respectively traded at least three contracts per bar. Production returned all 133 five-second bars for each symbol, all with volume of at least three contracts. This verifies endpoint availability for those two products at a recent control window. It does not supply missing event prices or establish a historical retention rule.

The [frozen protocol](crypto-trader-skills/research/new-strategies/inflation_latency_protocol.md) defines source, delays, ten-minute endpoints, whole-basket rules, conditional model costs and matched comparisons. The [84 raw response receipts](crypto-trader-skills/research/new-strategies/inflation_latency_market.json.gz) include public URLs, exact response bodies/HTTP codes and hashes for both venues. The [results](crypto-trader-skills/research/new-strategies/inflation_latency_results.json) preserve direct rejections, carried restrictions, successful empty history and controls per clock. The market pack’s SHA-256 is `6fc34f8c35118b038a0aa0d5297c2317d1f84df643bd950dfebd02d930213488`. Run `python -B inflation_latency.py` to replay it offline and `python -B -m unittest inflation_latency_checks -v` for the independent receipt and denominator audit plus synthetic threshold, delay and cost cases. No orders were sent.

</details>

<details>
<summary>U.S. CPI release-vintage direction study</summary>

Original file · [inflation_vintage.md](crypto-trader-skills/research/new-strategies/inflation_vintage.md)

The rule produced 11 directional observations across the 22 CPI-U releases published from January 1, 2025 through December 2, 2026. November 2024 supplied the prior initial reading for the first comparison. These are announced release times and directions, with no assumption about when a trader received the report or executed a trade.

| Release year | Published releases | All long | All short | Observed abstentions | Unknown |
|---|---:|---:|---:|---:|---:|
| 2025 | 11 | 4 | 3 | 3 | 1 |
| 2026 through Dec 2 | 11 | 2 | 2 | 6 | 1 |

Both monthly seasonally adjusted changes must strictly increase from their respective immediately preceding data month's published initial reading for a short, or both strictly decrease for a long. A tie or mixed direction yields an abstention. The comparator is the previous initial print. Economist consensus, year-over-year rates, later revisions and asset prices play no part in constructing this registry.

#### Publication and timing

Each official archive entry supplies its reference month, exact report date and 8:30 a.m. Eastern embargo. The builder converts that publisher clock to UTC with the America/New_York time zone and checks its weekday and date against the release URL. The sample splits by publication year. The distinction matters because December readings arrive in January. [BLS CPI release archive](https://www.bls.gov/bls/news-release/cpi.htm)

Both values agree between the latest monthly column in Table A and the last seasonally adjusted monthly column of Table 1 for 22 archived releases, including the November 2024 seed. For March 2025, the archived PDF release text and its Table 1 independently give a headline decline of 0.1% and a core increase of 0.1%. These are two extracts within the same contemporary government publication. A hash identifies the normalized captured source cells, and cannot establish exactly when BLS served a particular byte sequence on release day. [March 2025 CPI, PDF pp. 1 and 8](https://www.bls.gov/news.release/archives/cpi_04102025.pdf)

The government funding lapse left October 2025 without a publication. The December 18 release for November 2025 has two missing monthly cells. Its two-month comparisons cannot supply the missing one-month rates. The January 13 release for December 2025 provides valid current changes but lacks the adjacent November comparator. Both actual releases are marked unknown. October 2025 has no synthetic release time. [November 2025 release](https://www.bls.gov/news.release/archives/cpi_12182025.htm) · [December 2025 release](https://www.bls.gov/news.release/archives/cpi_01132026.htm)

#### Reproduction

Run `python inflation_vintage.py` next to the [source records](crypto-trader-skills/research/new-strategies/inflation_vintage_sources.json) and [published event registry](crypto-trader-skills/research/new-strategies/inflation_vintage_events.json). The checker rebuilds the 22 dates, values, adjacent comparisons, directions and normalized individual source-record hashes in memory. Each event links directly to the archived BLS release. A positive side means long and a negative side means short. A numeric zero records a known abstention. A null records unavailable evidence.

There are only 11 directional release events across both years. Four asset observations on the same event share the announcement and cannot be counted as four independent news events.

#### Independent workbook check, December 3, 2026

The source and workbook reviewer independently checked the UTC conversions using Windows Eastern Time and reconstructed all classifiable signs with decimal arithmetic. The execution checker reconciled 22 releases, 704 market source pages, 7,598 candles, 16 timing/venue paths and 336 contract-leg reconstructions. The one-minute 2026 production model priced three of four signals, won zero and netted −$1.95178896. Starting with $1,000 in the separate sensitivity priced all seven 2025 production opportunities, with two wins and −$7.193560503 net. These are historical candle simulations. [Execution assumptions](crypto-trader-skills/research/new-strategies/inflation_execution_protocol.md) · [Execution results](crypto-trader-skills/research/new-strategies/inflation_execution_results.json.gz)

The twelfth tab **CPI news timing** records both publication years, all 22 event decisions, prices and controls expressed as modeled basket outcomes, plus unavailable results. The workbook was reopened in both formula and cached-value modes. All 11 preceding worksheet XML parts matched their originals byte for byte, and the same check preserved all previous worksheet values and styles. The added tab matched 447 source fields in 45 rows, including 239 numeric fields, 56 intentional blanks and 26 verified source hyperlinks. The saved workbook SHA-256 is `291ee346d4f837c556389061ebd37824ef10b8f2224be30064e263208b51cb25`. [Research workbook](crypto-trader-skills/research/new-strategies/strategy-research.xlsx)

</details>

<details>
<summary>What the demo history establishes about attached IOC orders</summary>

Original file · [ioc_pilot_evidence.md](crypto-trader-skills/research/new-strategies/ioc_pilot_evidence.md)

The previous Trade 1 campaign recorded **236 acknowledged IOC limit orders on BTC, ETH, SOL and XRP**, each for three contracts. Every acknowledged order was a buy and echoed the planned stop, target and mark-price trigger. Of these orders, 204 filled completely and 32 canceled without a fill. The archived journal records verified protection for all 204 filled orders, and their average execution prices respected the original buy limit.

| Contract | Acknowledged buys | Fully filled | Partially filled | Canceled unfilled |
| --- | ---: | ---: | ---: | ---: |
| BTCUSD | 70 | 47 | 0 | 23 |
| ETHUSD | 64 | 61 | 0 | 3 |
| SOLUSD | 42 | 36 | 0 | 6 |
| XRPUSD | 60 | 60 | 0 | 0 |

These counts use the local legacy entry journal, filtered by India testnet product, IOC time-in-force and a returned order. They exclude DOGE and staged intents without an exchange order. A legacy fill is execution evidence for its own order. The divergence strategy’s signed basket, partial short protection, and its ten-minute results still need their own prospective account receipts. The public Delta order schema documents IOC, bracket fields and reduce-only orders. [Delta order API](https://docs.delta.exchange/#place-order)

The offline tests used an injected venue to exercise four protected long/short entries, a partial short with rollback, rejection, an accepted order with a lost reply, a changed input digest, a sell fill below the minimum approved price, and an incorrect maker role. Verified synthetic wallet results were −$0.08 for the four complete legs and −$0.04 for the partial basket. The rejected and never-submitted cases have no realized P&L. Actual venue timing, acknowledgement order, and execution fees can differ. [Full-path tests](crypto-trader-skills/research/new-strategies/ioc_live_checks.py) · [Signal, price and private receipt checks](crypto-trader-skills/research/new-strategies/ioc_pilot_checks.py)

</details>

<details>
<summary>Three spot-jump reversals, zero baskets within the trading limits</summary>

Original file · [jump_recovery_readout.md](crypto-trader-skills/research/new-strategies/jump_recovery_readout.md)

**Do not admit this rule to the demo loop.** Across 336 scheduled hourly observations on two historical weeks, spot-market jumps in at least three of the four coins met the size and volume requirements 19 times. Three reversed far enough to signal. The existing account model could enter none of the three on either Delta venue. September's two signals were profitable on reference marks, while October's one signal lost money. Historical marks supply no exchange fill prices.

#### The account decision at every signal

| UTC signal | Direction on all four coins | Delta India testnet | Delta India production |
|---|---|---|---|
| 14 Sep 2026, 14:35 | Short | $126.21 minimum margin at 5× | $125.43 minimum margin at 5× |
| 16 Sep 2026, 18:35 | Long | Inactive prior SOLUSD trade minute | $120.41 minimum margin at 5× |
| 14 Oct 2026, 13:35 | Long | Inactive prior XRPUSD trade minute | $130.26 minimum margin at 5× |

The four-coin margin budget was **$109.44** (80% of $136.80). The risk check used three contracts per coin, the existing leverage and fee reserves, and the existing daily and per-leg loss limits. The candidate, reversed direction and all-long comparator each had **0 closed baskets** in both weeks and on both venues. The simulated accounts consequently had zero realized P&L and drawdown from trading. A settled-basket win rate, fees per fill, and average trade profit are undefined.

#### What ten-minute reference prices showed

For each row, all directions use the same UTC entries and deadlines, three contracts each, and the mark candle's opening price. USD net charges 5.9 bp fee and 3 bp execution allowance on each side. Stress multiplies both by 1.5. These diagnostics ignore the account vetoes. The final column measures fading jumps on **different clocks** where the recovery requirement failed.

| Fixed week and market | Selected mark wins / signals | Candidate net | Candidate stress net | All-long net | Reverse net | Rejected-jump fade wins and net |
|---|---:|---:|---:|---:|---:|---:|
| Sep 14–20, demo | 2/2 | +$1.9549 | +$0.8651 | −$1.0166 | −$6.3143 | 2/9, −$5.0132 |
| Sep 14–20, production | 2/2 | +$2.0846 | +$1.0016 | −$0.8977 | −$6.4167 | 2/9, −$5.5424 |
| Oct 12–18, demo | 0/1 | −$0.9479 | −$1.5305 | −$0.9479 | −$1.3825 | 0/7, −$13.6588 |
| Oct 12–18, production | 0/1 | −$0.2503 | −$0.8243 | −$0.2503 | −$2.0457 | 0/7, −$14.7470 |

The cash limit prevented observation of feasible trades even at the best-looking September opportunities. October also failed the positive-net criterion using the reference prices. Three observations cannot distinguish a stable directional advantage from chance.

#### What was tested and checked

In 64 official, checksummed Binance spot daily archives, the source provided 18,432 five-minute bars including warm-up days. Each coin's jump needed to exceed both its preceding 12-bar absolute-return median and 17.8 bp, with quote volume above its 12-bar median. At least three coins needed to jump together, and at least three of those coins had to give back half of the log-price move. Only then did the strategy fade the initial jump on all four coins. The last permissible spot observation closed five minutes before the decision. The two date ranges were chosen before extracting these features or matching their returns. They are retrospective and cannot be established pristine across the entire strategy catalogue. [Frozen protocol](crypto-trader-skills/research/new-strategies/jump_recovery_protocol.md) · [Binance public archive](https://github.com/binance/binance-public-data)

| Week | Hourly clocks | No qualifying majority | Majority jump, insufficient recovery | Signals | Missing input |
|---|---:|---:|---:|---:|---:|
| Sep 14–20 | 168 | 157 | 9 | 2 | 0 |
| Oct 12–18 | 168 | 160 | 7 | 1 | 0 |

An independent calculation used the geometric midpoint of the jump's opening and closing prices to verify the 50% log-return retracement. It reconstructed all 336 classifications and all three directions, rechecked the original planner and calculated the mark comparisons in decimal arithmetic. The 48 primary and 72 supplementary public Delta responses are identified by URL and SHA-256. All recorded account actions remain zero. [Fixed feature bars and archive hashes](crypto-trader-skills/research/new-strategies/jump_recovery_inputs.json.gz) · [Matched Delta trade and mark paths](crypto-trader-skills/research/new-strategies/jump_recovery_delta.json.gz) · [Original model arms and chronology](crypto-trader-skills/research/new-strategies/jump_recovery_results.json.gz) · [Comparison and veto evidence](crypto-trader-skills/research/new-strategies/jump_recovery_comparison.json.gz) · [Delta market-data documentation](https://docs.delta.exchange/#get-ohlc-candles)

Both `python jump_recovery.py` and `python jump_recovery_checks.py` replay the published evidence offline.

</details>

<details>
<summary>DOGE made two development baskets affordable. Both lost after costs.</summary>

Original file · [jump_roster_readout.md](crypto-trader-skills/research/new-strategies/jump_roster_readout.md)

**Do not advance the roster rule.** Giving the unchanged four-coin spot signal a fifth possible futures contract allowed two additional fully priced production simulations on the already studied September/October opportunities. Both substituted DOGE for SOL and both lost after costs. Across the two later November-based blocks the dynamic production planner selected the same original BTC/ETH/SOL/XRP roster at every signal. Its nine simulations in the original signal directions won twice and lost **$7.29778** in total. No native demo basket reached a verified model exit on any of the twelve signals. [Registered design](crypto-trader-skills/research/new-strategies/jump_roster_protocol.md) · [Per-opportunity decisions and outcomes](crypto-trader-skills/research/new-strategies/jump_roster_results.json.gz)

| UTC period | Original signals / scheduled clocks | Production candidate wins / settled | Gross USD | Fees | Execution allowance | Net | Stress net | Matched always-long net | Matched reverse net | Fixed original four settled |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| September 14–20 development | 2/168 | 0/1 | +0.50850 | 0.38548 | 0.19600 | −0.07298 | −0.36372 | −0.07298 | −2.31027 | 0 |
| October 12–18 development | 1/168 | 0/1 | +0.22230 | 0.41543 | 0.21123 | −0.40436 | −0.71769 | −0.40436 | −0.84896 | 0 |
| November 11–20 evaluation | 5/240 | 1/5 | +0.09000 | 2.87660 | 1.46268 | −4.24928 | −6.41892 | +0.12772 | −4.42928 | 5 |
| November 22–December 1 evaluation | 4/240 | 1/4 | +0.12330 | 2.10265 | 1.06915 | −3.04850 | −4.63440 | −6.42410 | −3.29510 | 4 |

The development production settlements both took BTC, ETH, XRP and DOGE long. The other September opportunity failed the margin budget with the products available at that clock. For the two later production periods the original four, dynamic five, reverse and always-long arms were all scored on their own planned directions and on the same available clocks. The dynamic roster changed none of the nine outcomes versus the original roster. Independent standalone candidate totals and running-account net totals agreed in each period. November production running drawdowns were $4.24928 and $3.57426 respectively. Across the four demo periods there was zero admitted exposure, so those modeled running accounts stayed flat and the standalone demo basket win rate is undefined. All six policy/roster combinations and their paired comparisons are preserved.

##### Why the demo simulation could not settle a basket

Of twelve native demo signals, the pre-entry planner had fewer than four eligible coins ten times. It found a four-coin plan twice. The September 14 plan substituted DOGE for SOL, but the selected XRP opening minute reported zero volume. The November 30 plan took BTC, ETH, SOL and DOGE, but DOGE's opening minute reported zero. No coin was substituted after these vetoes. The following coverage uses all twelve signal clocks per market. A missing published candle is not evidence of zero trading. Missing and incomplete columns can overlap.

| Venue and coin | Eligible before selection / 12 | Incomplete set of 24 preceding five-minute bars | Missing preceding trade minute | Returned preceding minute with zero contracts | Included in selected roster |
|---|---:|---:|---:|---:|---:|
| Demo BTC | 12 | 0 | 0 | 0 | 2 |
| Demo ETH | 10 | 1 | 2 | 0 | 2 |
| Demo SOL | 5 | 1 | 7 | 0 | 1 |
| Demo XRP | 6 | 3 | 5 | 0 | 1 |
| Demo DOGE | 2 | 7 | 10 | 0 | 2 |
| Production BTC | 12 | 0 | 0 | 0 | 11 |
| Production ETH | 12 | 0 | 0 | 0 | 11 |
| Production SOL | 12 | 0 | 0 | 0 | 9 |
| Production XRP | 12 | 0 | 0 | 0 | 11 |
| Production DOGE | 7 | 1 | 4 | 0 | 2 |

Twelve clocks used four spot anchors and five possible execution products. BTC, ETH, SOL, XRP and DOGE represent, respectively, 0.003 BTC, 0.03 ETH, 3 SOL, 3 XRP and 300 DOGE per three contracts. All ten public product snapshots showed live, operational contracts on retrieval. Their historical specifications and listing states on every simulated date are not archived in these snapshots. The modeled planner uses preceding minute closes with a 3 bp half-spread for price planning, selects by trailing two-hour USD turnover, and checks signed risk on the padded price and at entry. Measured OHLCV and next-minute exits cannot verify simultaneous execution or an account fill.

The study has 816 preassigned clocks, 12 unchanged jump-recovery signals, 88 newly checksummed spot archives across the two later periods, and 380 public Delta responses, including ten product snapshots. Every Delta receipt retains the URL, raw response checksum, retrieval time and returned-row coverage. The later blocks had only five and four signal clocks, so neither could satisfy the registered ten-priceable-baskets-per-block requirement even with perfect market coverage. [Source and clock registry](crypto-trader-skills/research/new-strategies/jump_roster_signals.json.gz) · [Public market data and receipts](crypto-trader-skills/research/new-strategies/jump_roster_delta.json.gz) · [Replay](crypto-trader-skills/research/new-strategies/jump_roster.py)

</details>

<details>
<summary>Could better directions have rescued the priced response trades?</summary>

Original file · [lag_direction_readout.md](crypto-trader-skills/research/new-strategies/lag_direction_readout.md)

Of 101 historically priceable standalone lag-response baskets, 98 allowed a complete like-for-like replay of all 16 long/short combinations. On 45 of those 98, every direction lost or broke even after modeled costs. On 53, at least one direction would have won with hindsight. With costs raised by half, the latter count fell to 34. A fixed side combination lost money in both ten-day blocks for every one of the 16 choices. This identifies two distinct problems: a losing direction forecast and entry times when direction alone could not cover costs. [Original study](crypto-trader-skills/research/new-strategies/lag_response_protocol.md) · [Matched direction results](crypto-trader-skills/research/new-strategies/lag_direction_results.json)

| Historical windows (UTC) | Originally priced | All 16 priced | At least one profitable direction | At least one under stressed costs | Win share for a uniform random direction on the common clocks |
|---|---:|---:|---:|---:|---:|
| November 11–20 |64|63|36|21|15.1%|
| November 22–December 1 |37|35|17|13|14.6%|

All legs use three contracts, with the same margin, risk, stop/target and ten-minute rules as the original standalone replay. The baseline considers each direction equally on each of the matched clocks. A winning counterfactual chosen after the exit supplies a sample opportunity ceiling. Neither the ceiling nor the random baseline estimates a tradable probability. Three incompletely matched baskets and the original study's unpriced exits remain outside this comparison. [Reproduce from the original market inputs](crypto-trader-skills/research/new-strategies/lag_direction.py)

</details>

<details>
<summary>Pooled cross-coin lag response</summary>

Original file · [lag_response_readout.md](crypto-trader-skills/research/new-strategies/lag_response_readout.md)

**Keep this rule out of demo trading.** It won **7 of 101** fully priced standalone four-coin baskets (6.93%) over 20 historical sample dates. Its combined gross was **−$20.17** before estimated trading costs and its net was **−$104.42**. The exact four-coin exits of 55 other standalone attempts remain unknown. The two sequential account simulations each suspended on an unresolved exit, so neither has a known final account return. [Frozen rule](crypto-trader-skills/research/new-strategies/lag_response_protocol.md) · [Market outcomes](crypto-trader-skills/research/new-strategies/lag_response_results.json)

Every eligible clock used 60 completed Binance perpetual-market minutes per coin ending one minute before decision. The previous ten cross-coin return transitions estimated whether relative outperformance had recently continued or reversed. The last five-minute block supplied the cross-section and a dispersion check. The rule went long the top two forecasts and short the bottom two, holding three Delta demo contracts in each. It modeled the existing 1% stop, 2% target, ten-minute deadline, account limits and cost assumptions. No trade was submitted. [Implementation](crypto-trader-skills/research/new-strategies/lag_response.py) · [Public input extract](crypto-trader-skills/research/new-strategies/lag_response_inputs.json.gz)

| Standalone four-coin basket, USD | November 11–20 | November 22–December 1 |
|---|---:|---:|
| Scheduled decisions / signals | 720 / 390 | 720 / 386 |
| Inactive prior minute / insufficient entry volume | 208 / 76 | 288 / 46 |
| Planner or entry-reserve veto | 2 | 0 |
| Fully priced / unresolved exits | 64 / 40 | 37 / 15 |
| Net winners / fully priced | 4/64 (6.25%) | 3/37 (8.11%) |
| Gross P&L | −9.6669 | −10.4991 |
| Fees / execution drag | 36.3198 / 18.4677 | 19.5337 / 9.9324 |
| Net P&L / net at 1.5× costs | −64.4544 / −91.8482 | −39.9651 / −54.6981 |
| Sequential account known outcomes | 0/1 wins, −1.3824 | 0 settled |

The 101 priced standalone baskets reached each of the 20 dates. Only one UTC date had positive summed net among its priced baskets (+$0.09). The worst date lost $14.83 among priced baskets. These are reset-cash observations, with $136.80 and zero prior daily losses at each decision. In the sequential version available cash and daily losses carry forward, and one unobservable exit freezes the simulated account. The first account's only known close lost $1.38. [Per-basket records](crypto-trader-skills/research/new-strategies/lag_response_results.json)

| Same clocks priced under both directions | First block | Second block |
|---|---|---|
| Candidate versus always long | 4/63 vs 20/63 wins. −$62.16 vs −$51.34 | 3/37 vs 8/37 wins. −$39.97 vs −$33.86 |
| Candidate versus opposite directions | 4/63 vs 9/63 wins. −$62.16 vs −$48.42 | 2/35 vs 5/35 wins. −$38.42 vs −$48.52 |
| Ten-minute mark endpoints on every signal | 26/390 candidate vs 80/390 always long | 14/386 candidate vs 51/386 always long |

The candidate underperformed always long on after-cost win count and matched traded-price net in both periods. Its loss started before fees in both. Lower fees alone could not turn the known sample profitable. The market dates were used in other campaign studies. Minute-volume filters are retrospective observability checks: aggregate volume cannot prove three contracts were available at the candle open. There is no authenticated account performance estimate here.

The independent verifier reconstructs forecasting from pairwise return differences instead of the original center-and-fit computation. It checks all 1,440 decisions and 776 signals, recomputes the matched mark endpoints, and reconciles 1,723 modeled leg records including controls and repeated account/standalone observations. Run `python -B lag_response_check.py` against the portable extract. The capture builder verifies the original source chunk digests before reducing the data. [Independent verifier](crypto-trader-skills/research/new-strategies/lag_response_check.py) · [Source manifest](crypto-trader-skills/research/new-strategies/crosslead_v2_manifest.json)

</details>

<details>
<summary>Did the demo ledger&#x27;s profitable and losing directions persist?</summary>

Original file · [ledger_hypothesis_readout.md](crypto-trader-skills/research/new-strategies/ledger_hypothesis_readout.md)

**The fixed rule failed its chronological comparison.** The sole qualifying ten-minute window produced a positive net mark-price estimate of $1.45. Always long earned $1.71 on the same prices and cost assumptions. The subsequent seven-day block produced no qualifying window. There were zero orders or fills. A repeatable win rate is unknown. [Frozen protocol](crypto-trader-skills/research/new-strategies/ledger_hypothesis_protocol.md) · [Full results](crypto-trader-skills/research/new-strategies/ledger_hypothesis_results.json)

The test derived directions from 209 verified, three-contract, all-long Delta demo trades. BTC grossed +$0.477, ETH +$0.7545, SOL −$3.03 and XRP −$0.0885 before fees. The rule therefore took BTC/ETH long and SOL/XRP short whenever the basket had exceeded stressed costs in two of its past three ten-minute intervals, including the latest. BTC's training gross switched sign between the first 104 and last 105 closes, from +$0.6195 to −$0.1425. SOL and XRP remained gross-negative in both halves. The ledger's last exit was November 19 at 14:06:22 UTC. All test dates followed that exit. [Workbook aggregates, split and source hashes](crypto-trader-skills/research/new-strategies/ledger_hypothesis_registration.json)

| 2026 test dates, UTC | Scheduled | Four active preceding candles and complete histories | Signals passing standalone risk/margin | Positive net endpoints | Gross USD | Estimated fees USD | Extra execution cost USD | Net USD | Net at 1.5× costs USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| November 20–25 | 432 | 340 | 1 | 1 | 2.2853 | 0.5512 | 0.2803 | 1.4538 | 1.0380 |
| November 26–December 2 | 504 | 392 | 0 | — | — | — | — | — | — |

The signal at November 23 14:20 UTC was the only one among 732 clocks with usable recent history. Over the other 731, the same direction vector cleared costs only 12 times. On the signal clock both this basket and the always-long basket cleared costs. The former earned $0.2612 less. The reverse vector's markout was −$3.1169. With only one contributing date, a date bootstrap cannot establish whether the difference repeats. The $136.80 stand-alone margin check admitted the observed signal. It did not measure live exchange capacity.

The public capture contains five-minute Delta demo mark and trade candles. Four prospective signs are applied only to future mark opens, with three contract units per coin. There is no observed order-book spread, exchange execution, bracket trajectory, funding posting, or account trade in these estimates. A separate verifier enumerated all 936 clocks and independently recovered the one trigger, its necessary completed prices and all three net and stressed comparisons. [Market input](crypto-trader-skills/research/new-strategies/ledger_hypothesis_market.json.gz) · [Independent check](crypto-trader-skills/research/new-strategies/ledger_hypothesis_checks.py)

From this directory run `python -B ledger_hypothesis.py score` and `python -B ledger_hypothesis_checks.py`. The `register` command uses the bundled workbook reader to reconcile the original demo workbook, and `collect` checks the archived public candles against the endpoint.

</details>

<details>
<summary>Reversing the weakest breakout leg reduced returns on the risk-checked baskets</summary>

Original file · [ledger_polarity_readout.md](crypto-trader-skills/research/new-strategies/ledger_polarity_readout.md)

**Keep this rule out of demo trading.** At the seven fully observed four-coin baskets that also met the registered standalone reserves, the weakest-coin inversion produced **0/7 profitable baskets and −$4.35723** using the original fill prices as hypothetical short endpoints. The actual all-long baskets won **2/7 and lost $2.75823**. On two later five-day native demo market blocks the candidate also lost more than the all-long control on the identical 29 and 23 priced opportunities. [Ledger protocol](crypto-trader-skills/research/new-strategies/ledger_polarity_protocol.md) · [Later-market protocol](crypto-trader-skills/research/new-strategies/ledger_polarity_transfer_protocol.md)

##### What was available at the decision

The account staged 372 original three-contract long intents in 93 four-coin rosters before attempting the first order in each basket. The original Trades sheet and 418 fills reconcile to 209 verified long legs. The research ranks all **four planned coins** by their most recent completed five-minute close divided by that coin’s previous 20-bar high. It shorts only the lowest ratio and leaves the other three long. It also evaluates inverting the highest ratio. Names, sizes and ranks come from the original intents. The rank therefore never depends on which coins were later filled. The workbook and local records were read without placing orders. [Audit program](crypto-trader-skills/research/new-strategies/ledger_polarity_checks.py)

Of 93 attempts, 28 filled no legs, five filled one, ten filled two, sixteen filled three, and 34 filled all four. The four ranks were usable at 88 attempts. Three lacked a signal and two had a stale or unclosed signal. Only 33 of the 34 fully filled baskets had four valid ranks. All five standalone side portfolios (long-only plus each possible single-coin inversion) passed the $136.80, 80% margin and original risk model on 19 of the 88 ranked attempts. Only seven of the 19 also had all four actual long fills. Margin alone explained all 69 common-reserve vetoes, including 26 fully priced baskets. The standalone starting balance and empty daily-loss budget are assumptions; the observed historical long portfolio traded with its own actual account state.

##### Original ledger comparison

| Same baskets and fill timestamps | Baskets | Actual all-long wins / net | Short weakest wins / model net | Short strongest wins / model net |
|---|---:|---:|---:|---:|
| All four originally filled, valid ranks | 33 | 8 / −$14.52157 | 5 / −$13.55557 | 6 / −$16.11984 |
| Earlier 46 attempts, priced subset | 13 | 4 / −$5.56170 | 4 / −$6.15570 | 2 / −$5.73270 |
| Later 47 attempts, priced subset | 20 | 4 / −$8.95987 | 1 / −$7.39987 | 4 / −$10.38714 |
| All signed reserves pass, all four filled | 7 | 2 / −$2.75823 | 0 / −$4.35723 | 1 / −$2.51750 |

The seven jointly risk-checked baskets all occurred in the later half. Weakest-coin inversion lost $1.49250 gross, carried $2.86587 of recorded commission and +$0.00114 of modeled signed funding. Its five winning legs out of 28 combined into zero basket wins. It lost $4.42739 when using mirrored mark movement while retaining the original mark-to-fill difference, and $4.81221 after adding 3 bp per side on the switched leg to the original-endpoint model. [Aggregate ledger results](crypto-trader-skills/research/new-strategies/ledger_polarity_results.json)

Across all 33 matched baskets the weakest was BTC seven times, ETH nine, SOL six, and XRP eleven. Reassigning those same inversion counts within each exact roster and chronological half had mean expected net −$15.15449 versus the observed model’s −$13.55557. The difference was +$1.59892, with two-sided within-stratum permutation diagnostic 0.451. In the seven reserve-passing baskets the exposure-matched expectation was −$2.91398. The candidate underperformed it by $1.44325 (permutation diagnostic 0.225). These are exploratory single-day comparisons and rely on within-stratum exchangeability.

All realized fees and times come from original longs. Short-side IOC acceptance, spread at exit, queue, actual margin, funding posting and bracket path were never observed. The first-to-last opening fills were up to 7.16 seconds apart among the 33 complete ranked original baskets. A fully filled original long basket does not establish that a simultaneous differently signed basket could be filled at those prices.

##### Post-ledger historical transfer with signed stops and targets

Both November 2026 blocks followed the final ledger close. This new rule was fixed before replay. Other studies had already used the underlying archives, so neither block is a prospective live trial. There were 720 fixed clocks, 536 signals and 52 baskets with complete protected outcomes for all three policies. Observations use native Delta demo candles, 5.9 bp commission plus 3 bp additional cost per side, a ten-minute deadline and three contracts in each of BTC, ETH, SOL and XRP. [Transfer evidence and outcomes](crypto-trader-skills/research/new-strategies/ledger_polarity_transfer_results.json.gz)

| UTC dates | Signals / clocks | Jointly priced | Weakest wins / net | All-long wins / net | Strongest wins / net | Weakest net at 1.5× costs |
|---|---:|---:|---:|---:|---:|---:|
| Nov 22–26 | 264 / 360 | 29 | 6 / −$51.12265 | 7 / −$25.13508 | 6 / −$23.34475 | −$62.62822 |
| Nov 27–Dec 1 | 272 / 360 | 23 | 2 / −$23.61231 | 4 / −$23.20390 | 2 / −$15.28091 | −$32.81926 |

In block one, 180 candidate signals had inactive preceding minutes, 38 lacked entry volume, and 17 had an unpriceable exit. In block two these were 185, 51 and 12. The candidate individually priced 24 baskets in block two, but the strongest-inversion control priced just 23 of those. For the pooled comparison on identical 52 baskets, the weakest inversion won **8/52 (15.4%), −$74.73496**, versus **11/52 (21.2%), −$48.33898** all long. A complete reference-mark diagnostic also remained negative for the weakest rule on all 264 and 272 directional labels (−$218.33 and −$227.61). Each chronological cash simulation suspended at an unknown exit before its first fully priced close. Both terminal P&Ls are unknown.

A second implementation rebuilt ranks, the original matched workbook outcomes and signed reserve vetoes. The market check enumerated all 720 clocks, independently checked 1,608 directional mark comparisons and reconstructed 984 protective leg paths across overlapping controls. All raw one-minute archive chunk hashes, the original five-minute market hash and the registered product-terms hash passed. [Ledger replay](crypto-trader-skills/research/new-strategies/ledger_polarity.py) · [Market replay](crypto-trader-skills/research/new-strategies/ledger_polarity_transfer.py) · [Market verifier](crypto-trader-skills/research/new-strategies/ledger_polarity_transfer_checks.py)

</details>

<details>
<summary>Bybit public liquidation observations</summary>

Original file · [liquidation-observer.md](crypto-trader-skills/research/new-strategies/liquidation-observer.md)

**The first sealed segment contained two long liquidations.** A SOLUSDT item reported 0.2 at a bankruptcy price of 72.070. At its local receipt, the Delta SOL book showed a bid of 73.267 and an ask of 73.286, with an exchange age of 83.452 ms. The second observed coin, BTCUSDT, reported 0.001 at 59,426.30. Its corresponding Delta book was 3.176 seconds old and failed the three-second match. Neither event had all four fresh Delta books. This partial first segment establishes one same-symbol observation and zero complete four-coin matches. [Sealed comparison evidence](crypto-trader-skills/research/new-strategies/liquidation-first.json)

The bounded observer subscribes to `allLiquidation.BTCUSDT`, `ETHUSDT`, `SOLUSDT` and `XRPUSDT` under the same topic prefix on the public linear mainnet socket. A single acknowledged subscription covers all four. Local capture began December 2, 2026 at 20:57:43.592 UTC, with a 90-minute time limit, 32 MiB uncompressed record limit and at most sixteen connection attempts. The overlapping Delta India **testnet** tape is a separate venue and process. [Bybit public endpoints and heartbeat](https://bybit-exchange.github.io/docs/v5/ws/connect)

Bybit documents batched snapshots pushed at 500 ms intervals. Each item describes a liquidation update. `S=Buy` means a long position was liquidated, and `S=Sell` a short position. `v` is executed size, `p` is the bankruptcy price, `T` is the updated timestamp in milliseconds, and the enclosing `ts` is when Bybit generated the message. Bybit's public instrument records identified the four contracts as USDT-settled linear perpetuals on the named coins. Quantities remain in the publisher's native field. Multiplying size by bankruptcy price cannot establish liquidation execution proceeds or a Delta fill price. [Liquidation specification](https://bybit-exchange.github.io/docs/v5/websocket/public/all-liquidation) · [Instrument definitions](https://bybit-exchange.github.io/docs/v5/market/instrument)

The recorder keeps the original wire text and SHA-256, each original child object, the enclosing frame and item index, local receipt milliseconds and the exchange/publication times in microseconds for compatibility with the Delta microtape. Sequence numbers are local to the run. The documented feed supplies no exchange event ID or gap-detecting sequence. Potentially identical repeated items remain visible with an ambiguity flag. The socket requests an acknowledgment after connecting, sends a 20-second heartbeat, records matching pongs and reconnects on a ten-second heartbeat timeout. A new connection has its own acknowledgment and continuity span. Missing or quiet periods are never imputed as zero liquidations.

Only finalized five-minute gzip chunks enter the offline comparison. It verifies compressed and expanded hashes, row counts, consecutive local sequence and correspondence between each liquidation and its original frame. A Bybit item must be fresh, unambiguous, within an acknowledged connection and accompanied by recent liveness evidence. At its local receipt clock, the comparison takes the most recently received Delta quote for each mapped coin with open bid/ask depth, continuous stream history and receipt, exchange and publication ages within three seconds. A cross-process same-millisecond receipt tie is indeterminate. The result distinguishes same-symbol matches, complete four-coin books and explicit causes of missing matches. It records observations only. [Recorder](crypto-trader-skills/research/new-strategies/liquidation_tape.mjs) · [Public tape comparison](crypto-trader-skills/research/new-strategies/liquidation_joint.py)

Local evidence paths are `F:/Trade-research-scratch/triad-forward/bybit-liquidation/run-1796245063592-11632` and `F:/Trade-research-scratch/triad-forward/microtape/run-1796243599657-3008`. For a new checkpoint, run `python -B liquidation_joint.py BYBIT_RUN DELTA_RUN OUTPUT.json` against those directories. Run `node liquidation_tape_checks.mjs` and `python -B liquidation_joint_checks.py` for offline checks. [Decoder checks](crypto-trader-skills/research/new-strategies/liquidation_tape_checks.mjs) · [Freshness and continuity checks](crypto-trader-skills/research/new-strategies/liquidation_joint_checks.py)

</details>

<details>
<summary>Native four-coin mark and book timing</summary>

Original file · [mark_book_window_readout.md](crypto-trader-skills/research/new-strategies/mark_book_window_readout.md)

#### Checked recordings

For each cell the three counts are usable four-coin books / fresh four-coin mark publications / both simultaneously, out of 16 adjacent decision choices. The last cell requires every stage to pass. Fresh publication measures when Delta published its mark. The age of its underlying index observations is unknown. These counts use one native market feed and cannot establish margin, fill, or profitability. [Exact rules](crypto-trader-skills/research/new-strategies/mark_book_window_protocol.md) · [Implementation](crypto-trader-skills/research/new-strategies/mark_book_window.py)

| Recording | Decision | One-second-delayed attempt | Ten-minute exit | All three stages |
| --- | ---: | ---: | ---: | ---: |
| [05:35 development](crypto-trader-skills/research/new-strategies/mark_book_window_1796276100_results.json) | 5 / 16 / 5 | 6 / 16 / 6 | 10 / 16 / 10 | 2 / 16 / 2 |
| [06:05 forward](crypto-trader-skills/research/new-strategies/mark_book_window_1796277900_results.json) | 4 / 16 / 4 | 5 / 16 / 5 | 9 / 16 / 9 | 2 / 16 / 2 |

</details>

<details>
<summary>Could the Round 2 mark-lead winners support three contracts?</summary>

Original file · [marklead_liquidity_readout.md](crypto-trader-skills/research/new-strategies/marklead_liquidity_readout.md)

**None of the original 16 winners can be verified as a three-contract fill.** Using exact one-minute entry and exit evidence, the trade-trigger simulation retained 11 wins, with five outcomes unknown. The mark-trigger simulation retained seven wins, had three losses and left six unknown. None of the winners under either model had sufficient reported volume at one price in both the entry and exit minutes. Historical bid, ask and available quantity at the required times remain unknown. [All original signals and replays](crypto-trader-skills/research/new-strategies/marklead_liquidity_results.json)

The source rule generates individual BTC, ETH, SOL or XRP signals. The original 67 signals comprise 52 settled five-minute simulations, 13 unobservable entries and two unobservable exits. Both prior unresolved exits also lack an active exact entry minute. All 67 original clocks are retained, including losses and unknowns. The unchanged historical signal and scheduling rules reproduced the earlier decisions and fills before the new data were scored. [Original study](crypto-trader-skills/research/new-strategies/round2-audit.md) · [Reproduction](crypto-trader-skills/research/new-strategies/marklead_liquidity.py)

| Same clocks for both triggers, UTC 2026 | Original signals | Both priceable | Trade-trigger net wins | Trade-trigger net USD | Mark-trigger net wins | Mark-trigger net USD |
|---|---:|---:|---:|---:|---:|---:|
| May 1–15 | 40 | 17 | 9 | +28.0210 | 5 | +130.4113 |
| June 1–15 | 24 | 7 | 2 | −0.5141 | 2 | −0.5201 |
| July 1–15 | 3 | 2 | 0 | −0.9371 | 0 | −0.9371 |
| Total | 67 | 26 | 11 | +26.5698 | 7 | +128.9542 |

The apparent mark-trigger gain depends on one May 8 BTC long. It entered at a trade-minute open of $81,000. Its 05:50 UTC deadline minute opened at $145,000 and ranged from $81,000 to $145,000, on reported volume of 242. The mark in that minute ranged from $80,385.88 to $80,406.86. The model credited $191.3966 net to that trade. Removing it solely as a concentration diagnostic changes the paired mark result to **−$62.4424**. Under the trade trigger the same position touched its $82,620 target in the entry minute and returned +$4.4231. Without finer event times, the eligibility and ordering of individual trades, trigger and execution within an entry minute remain uncertain. [Archived minute candles and empty five-second responses](crypto-trader-skills/research/new-strategies/marklead_liquidity_inputs.json.gz)

**Liquidity evidence.** Of the 32 candidate positions independently priceable by trade trigger, 28 had reported volume of at least three in both relevant minutes. The mark-trigger figures were 21 of 26. This is an optimistic aggregate-volume screen. A multi-price minute gives no quantity breakdown at the modeled price, aggressor direction or executable depth. Two winning exit prices under each model came from a conservative target cap outside the observed exit-minute range. Even a single-price minute with sufficient activity provides no order acknowledgement. The four registered book archives cover December 2–3, outside all 67 signal clocks. All 13 supported BTC/ETH five-second requests returned empty records for their historical windows. [Registered book coverage](crypto-trader-skills/research/new-strategies/family_transfer_books.json) · [Why the candle-volume units are conditional](crypto-trader-skills/research/new-strategies/family_transfer_exit_audit.md)

**Matched directional controls.** Keeping only clocks priced for the candidate, its mirror and an always-long position, the trade-trigger comparison had 31 clocks. Their net USD totals were +23.1879, −78.6030 and −35.3267 respectively. The mark-trigger comparison had 25 clocks and produced +129.0153, −210.6322 and +79.2764. Each comparison uses the same sign-independent three-contract quantities, 5.9 basis points in modeled fees and 3 basis points in execution allowance per side. Different counts across comparisons reflect missing exact-minute evidence. Sums cover observable independent positions and cannot establish a portfolio return.

**Pricing rules.** Both models use the first traded price of the minute starting at the original clock, require positive reported volume, retain the original unrounded 1% stop and 2% target, and impose the ten-minute deadline. The trade model respects the trade bar's opening gap and gives the stop precedence on ambiguous intrabar touches. The mark model waits for the trigger minute to end before pricing exit at the next active trade-minute open, with no skipping over inactive minutes. Favorable target improvement is capped. A missing or inactive deadline produces an unknown outcome. This targeted replay preserves the original clocks and compares each trigger independently. It does not re-run portfolio admission after hypothetical fills.

Run `python -B marklead_liquidity.py` to reconcile the portable inputs and results and `python -B marklead_liquidity_checks.py` for the independent minute-engine comparison. The independent check matched all 402 candidate/control outcomes and all 173 priceable net calculations, including fee, execution allowance, chronological minute and reported-volume classification. [Independent price and quantity checks](crypto-trader-skills/research/new-strategies/marklead_liquidity_checks.py)

</details>

<details>
<summary>Two prospective depth-rank decisions on December 3</summary>

Original file · [microrep_readout.md](crypto-trader-skills/research/new-strategies/microrep_readout.md)

Neither registered decision produced a four-coin direction. The test required three consecutive one-second samples with four eligible books before ranking the coins. At each decision its first sample failed. No basket reached entry, funding, margin or exit evaluation. The probability of a profitable close and after-cost P&L remain unknown. No orders or fills occurred. [Protocol](crypto-trader-skills/research/new-strategies/microrep_protocol.md) · [Terminal evidence](crypto-trader-skills/research/new-strategies/microrep_final.json)

| Decision UTC | First required sample UTC | Observed reason |
|---|---|---|
| 01:01:00 | 01:00:58 | ETH and XRP publications were stamped 6.669 ms after the local decision sample. Both messages had been received 31 ms before the sample. |
| 01:11:01 | 01:10:59 | The BTC book's exchange update was 3,318.360 ms old, beyond the 3,000 ms allowance. The receipt was 77 ms old and the publication was 37.356 ms old. |

The public recorder reached its planned duration and sealed 125,658 rows across 11 chunks. An independent pass verified the compressed and expanded hashes and the full sequence, then recovered the most recent book for each coin at both veto times. Because neither basket had an admissible direction, the two planned ten-minute holding periods supplied zero measurable returns. [Replay](crypto-trader-skills/research/new-strategies/microrep_replay.py) · [Independent reconciliation](crypto-trader-skills/research/new-strategies/public_window2_verify.py)

</details>

<details>
<summary>Delta four-market UTC clock recurrence</summary>

Original file · [next_regime_readout.md](crypto-trader-skills/research/new-strategies/next_regime_readout.md)

**Reject this version for demo enrollment.** The candidate lost on all 16 fully priced baskets. On those same clocks an always-long comparison also lost overall, with a smaller modeled loss. Three further baskets had incomplete exit evidence. The 16 settlements describe a known subset; total strategy P&L across all opened baskets remains unknown. [Fixed protocol](crypto-trader-skills/research/new-strategies/next_regime_protocol.md) · [Results and individual legs](crypto-trader-skills/research/new-strategies/next_regime_results.json)

| 2026 UTC, days 1–15 | Four-market signals | Settled | Wins | Gross USD | Fees USD | Estimated execution cost USD | Net USD | Net at 1.5× costs USD | Settled drawdown USD | Unresolved |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| May | 4 | 0 | — | — | — | — | — | — | — | 0 |
| June | 55 | 4 | 0 | −4.56 | 2.09 | 1.06 | −7.70 | −9.28 | 7.70 | 1 |
| July | 13 | 5 | 0 | −0.30 | 2.83 | 1.44 | −4.57 | −6.71 | 4.57 | 1 |
| September | 18 | 0 | — | — | — | — | — | — | — | 0 |
| October | 0 | 0 | — | — | — | — | — | — | — | 0 |
| November | 12 | 7 | 0 | −4.32 | 4.07 | 2.07 | −10.46 | −13.53 | 10.46 | 1 |

There were 6,480 scheduled clocks. Of 102 signals, 27 failed planning, 16 settled, three encountered unknown exits, and 56 arrived after the simulated account had been suspended. All matched long comparisons settled for a cumulative −$14.20, against −$22.74 for the proposed directions (both across independent block accounts). The later November comparison lost $9.19 long and $10.46 using the proposed directions. Zero of three chronological comparison blocks passed. Zero demo orders were submitted.

**Why the rule failed.** As a separate diagnostic after the replay, all 102 signals had complete same-clock mark endpoints even when the replay could not enter. The ten-minute mark movement in the proposed directions would clear the modeled cost on 15/102 signals, versus 20/102 always long. On the 30 later signals the counts were 4/30 versus 6/30. Limited execution evidence and account constraints reduce opportunity, but relaxing them does not recover a consistent directional advantage here. These mark comparisons use neither fill evidence nor bracket exits. [All-signal endpoint comparison](crypto-trader-skills/research/new-strategies/next_regime_markouts.json)

The audit reconstructed directions using datasets truncated before every accepted decision and recomputed quantities, P&L, fees, drag, and holding and funding boundaries across 64 constituent legs. It reconciled all 16 matched settlements. Gaps, imperfect execution modeling, prior project use of these dates and static historical product specifications limit inference. The sources and file hashes are recorded in the results. [Verification](crypto-trader-skills/research/new-strategies/next_regime_checks.py)

Run these commands from this directory with the project Python environment.

```powershell
python -B next_regime.py
python -B next_regime_checks.py
python -B next_regime_markouts.py
```

</details>

<details>
<summary>The research host&#x27;s clock lagged two independent time services</summary>

Original file · [observer_clock_readout.md](crypto-trader-skills/research/new-strategies/observer_clock_readout.md)

At the December 3 measurement the Google and Microsoft time services both indicated that UTC was ahead of the local host by about **224 milliseconds**. The intersection of their delay- and dispersion-adjusted feasible intervals was **+198.19 to +248.68 ms**. A positive difference makes a freshly published exchange event appear newer than its local receive timestamp. This is large enough to be a plausible explanation for the 41–89 ms discrepancy seen in an earlier recording. The measurement took place hours later and cannot determine the offset in that earlier recording. [Prior native observations](crypto-trader-skills/research/new-strategies/book_transport_report.md) · [Exact packets and timings](crypto-trader-skills/research/new-strategies/observer_clock_results.json)

| Source | Replies | Estimated offsets (ms, server minus local) | Interval common to that source's replies |
|---|---:|---|---|
| Google | 3/3 | +223.88, +224.75, +224.51 | +188.64 to +260.41 ms |
| Microsoft | 3/3 | +225.80, +223.83, +223.44 | +198.19 to +248.68 ms |
| Cloudflare | 0/3 | UDP queries timed out | Unknown |

Windows reported that its time service was stopped when queried. These observations leave the cause of the local offset open. The measurement used ordinary unauthenticated NTP and assumed honest servers with correctly measured timestamps. Different network delays in the two directions widen the interval. We calculated the interval from the actual sends, receives and each server's advertised root delay and dispersion. [NTPv4 clock equations](https://www.rfc-editor.org/rfc/rfc5905#section-8) · [Frozen methodology](crypto-trader-skills/research/new-strategies/observer_clock_protocol.md) · [Independent packet arithmetic](crypto-trader-skills/research/new-strategies/observer_clock_checks.py)

The old study's eligibility decisions and the active account pilot retain their original clock rules. Before drawing new conclusions about the exchange feed, measure host time around the same capture and evaluate local arrival order separately from the exchange timestamps. A difference between clocks cannot repair stale prices or demonstrate filled orders.

</details>

<details>
<summary>Win fractions among admitted four-coin baskets</summary>

Original file · [offer_comparison_checks_readout.md](crypto-trader-skills/research/new-strategies/offer_comparison_checks_readout.md)

The following bounds cover the three rules' original historical signal times across the two November blocks. Every admitted basket contributes one to the denominator, including baskets with missing exits. A strategy's decision to skip or a risk veto contributes zero admissions. Each policy was assessed independently and began each clock with the same $136.80 research balance. In this sample the long-only policy and each candidate happened to admit exactly the same clocks.

| Rule | Venue | All offers | Both admitted | Exit measurable | Candidate positive / admitted | All-long positive / admitted |
|---|---|---:|---:|---:|---:|---:|
| Post-shock recovery | Demo | 45 | 14 | 7 | 0–7/14 (0–50.0%) | 1–8/14 (7.1–57.1%) |
| Post-shock recovery | Production | 45 | 45 | 44 | 3–4/45 (6.7–8.9%) | 9–10/45 (20.0–22.2%) |
| BTC print disagreement | Demo | 9 | 1 | 1 | 1/1 | 1/1 |
| BTC print disagreement | Production | 9 | 9 | 8 | 1–2/9 (11.1–22.2%) | 1–2/9 (11.1–22.2%) |
| EUR and tokenized gold | Demo | 1 | 0 | 0 | Undefined | Undefined |
| EUR and tokenized gold | Production | 1 | 1 | 1 | 0/1 | 1/1 |

These are identification bounds on a set of observed clocks. They carry no sampling confidence level. The BTC print rule's one demo winner equals 100% among admitted baskets and 11.1% across all nine offers. The recovery comparison has 3/44 versus 9/44 on production when restricted to fully measurable exits. Selecting only settled baskets can remove cases whose payoffs differ systematically from the measurable ones.

##### The missing XRP exit

For recovery on production, treating the two policies' unmeasured payoffs separately gives a difference of −7 to −5 wins on 45 offers. On the one missing pair, both policies held the *same long XRPUSD leg*, with the same three contracts, entry clock, market series, taker cost assumption, mark-trigger logic and ten-minute deadline. Neither policy changed any leg after opening. The missing executable exit was at the same deadline. Other legs cannot change this leg's conditional cash flow under this basket model.

The measurable BTC, ETH and SOL legs sum to −$0.03781515 for recovery and −$1.70881515 for all-long on that clock. Whatever dollar payoff is assigned to their shared missing XRP leg, the difference is **+$1.671**. That pair contributes zero or one extra win for recovery. With the 44 complete pairs, the resulting historical win difference is **−6 to −5 wins** (−13.33 to −11.11 percentage points) and the total relative P&L is **+$3.67685073** after modeled costs, or +$3.676876095 under stress. These relative dollars assume identical execution of the shared leg. Absolute returns and realized exchange prices remain unknown.

The same condition applies to three demo recovery observations with a shared unresolved SOL long. The resulting demo win-difference range is −6 to +5 on 45 offers, inside the conservative −8 to +6. Other unresolved demo legs have contrasting sides, so the full relative dollar total remains unknown. This refinement does not tighten the BTC print or EUR/gold comparisons.

**Timing matters.** Signals and prior-minute planning preceded modeled entry. The economic admission audit additionally used the completed entry minute's volume to support a three-contract fill at its open. That volume was unknown at the open. The exit check likewise used realized exit-minute volume. Public candles establish historical plausibility, not a fill or a deployable real-time rule. These matched-time comparisons evaluate direction conditional on the rule's own offer times, and the study windows and coins overlap.

The verifier reconstructed each rule's original signal times from its reduced inputs. It independently risk-checked the candidate and the all-long policy on every offer, replayed leg pricing and brackets, and matched the published status counts, cash differences, all-offer bounds and zero-offer periods at baseline and stressed costs. Run `python -B offer_comparison_checks.py` in the research directory. [Verifiable results](crypto-trader-skills/research/new-strategies/offer_comparison_checks_results.json)

</details>

<details>
<summary>Did choosing a side improve the chance of a gain at the same times?</summary>

Original file · [offer_comparison_readout.md](crypto-trader-skills/research/new-strategies/offer_comparison_readout.md)

Three frozen candidates were compared with an independently risk-checked always-long basket at exactly the same signal times. The **shock-recovery rule had between five and seven fewer winning offers than always-long across 45 production opportunities**, regardless of how the one unmeasurable exit is eventually classified. The other two candidates supplied too few distinct profitable outcomes to support a direction advantage. The comparison measures historical modeled win differences. It cannot estimate the probability of winning the next trade. [Per-period results, source fingerprints and cost stress](crypto-trader-skills/research/new-strategies/offer_comparison_results.json)

| Candidate and venue | Signal offers | Known wins, candidate / long | Unknown outcomes, candidate / long | Possible candidate minus long win rate on these offers |
|---|---:|---:|---:|---:|
| Post-shock recovery, Delta demo candles | 45 | 0 / 1 | 7 / 7 | −17.8 to +13.3 percentage points |
| Post-shock recovery, production candles | 45 | 3 / 9 | 1 / 1 | −15.6 to −11.1 points |
| BTC print disagreement, demo | 9 | 1 / 1 | 0 / 0 | 0 points |
| BTC print disagreement, production | 9 | 1 / 1 | 1 / 1 | −11.1 to +11.1 points |
| EUR and tokenized-gold impulse, demo | 1 | 0 / 0 | 0 / 0 | 0 points |
| EUR and tokenized-gold impulse, production | 1 | 0 / 1 | 0 / 0 | −100 points on one offer |

For the recovery study's 44 observable production pairs, only the candidate won once, only long won seven times, both won twice and neither won 34 times. The candidate still lost approximately $2.01 **less** than long in aggregate on this subset. A higher win count and a smaller dollar loss are different objectives. At 1.5× combined modeled costs, the full production win-difference bounds above are the same for these three cases. Each study has its own signal times. No results are pooled across strategies, venues or alternative sides.

An independent leg-level check sharpened the production recovery comparison. The one unmeasurable pair used the same XRP long, size, entry, bracket and missing deadline price in both policies. Under the shared execution model its unknown dollar value cancels from their difference. The three observable legs in that pair favored recovery by $1.671. Added to $2.00585 on the other 44 pairs, the modeled relative dollar result over all 45 offered clocks was **+$3.67685**, while recovery still had **five to six fewer winning offers** (−13.33 to −11.11 percentage points). The table gives the conservative bounds without assuming shared execution. The absolute returns of the missing pair remain unknown. No future win probability is identified. [Independent matched-leg audit](crypto-trader-skills/research/new-strategies/offer_comparison_checks_readout.md)

**How the denominator works.** Both directions begin each offered clock with the same illustrative capital and their own price-dependent bracket, margin and fee reserve. A model veto has zero gain and zero cost. An accepted but missing exit is unknown. This explains why the BTC print rule can have one winning offer out of nine on demo even though its only priceable entry won. On every missing outcome the program evaluates both possible win signs and retains the range. Identical directions have exactly zero difference even if their common outcome is unknown. Unobserved absolute dollar returns remain unknown. The other control is chosen at the same signal times, so this comparison cannot grade a strategy's ability to choose entry times. Minute volume becomes available after the modeled opening price. The source periods were inspected earlier. [Method](crypto-trader-skills/research/new-strategies/offer_comparison.py) · [Registered paired comparison design](crypto-trader-skills/research/new-strategies/comparison-design.md)

</details>

<details>
<summary>January–October 2026 options-volatility census</summary>

Original file · [option_census_readout.md](crypto-trader-skills/research/new-strategies/option_census_readout.md)

The unchanged four-coin rule produced **10 directed signals in 7,296 scheduled hours (0.137%)**. Nine occurred on February 5–6 and one occurred on March 8. There were five long and five short signals. The study covers 304 consecutive UTC days. The ten signals represent only three market dates.

| Month | All hourly decisions | Both indices rose | Cleared both volatility thresholds | Confirmed four-coin directions |
|---|---:|---:|---:|---:|
| January | 744 | 220 | 0 | 0 |
| February | 672 | 211 | 9 | 9 |
| March | 744 | 237 | 1 | 1 |
| April | 720 | 185 | 0 | 0 |
| May | 744 | 224 | 0 | 0 |
| June | 720 | 228 | 0 | 0 |
| July | 744 | 226 | 0 | 0 |
| August | 744 | 201 | 0 | 0 |
| September | 720 | 209 | 0 | 0 |
| October | 744 | 232 | 0 | 0 |
| **Total** | **7,296** | **2,173** | **10** | **10** |

For all ten clocks, each of the four Binance USD-M perpetuals supplied all 30 prior one-minute candles with the registered one-minute embargo. Every input pair required to evaluate BTC and ETH DVOL was available. The output includes direction, UTC timestamp, the latest external close, first open, return per asset, and both hourly DVOL closes. These are signal-formation prices. Account fills, fees, drawdown and net profit require separate Delta execution evidence. [Directed signals and prices](crypto-trader-skills/research/new-strategies/option_census_signals.json) · [Full hourly decision ledger](crypto-trader-skills/research/new-strategies/option_census_regimes.json)

Each monthly Binance archive was verified against its published SHA-256 before selecting bars. The portable archive stores the selected timestamps, prices, official source URLs and digests. The Deribit archive stores the public hourly replies verbatim with their source URLs and digests. [Binance public-data specification](https://github.com/binance/binance-public-data) · [Deribit endpoint specification](https://docs.deribit.com/api-reference/market-data/public-get_volatility_index_data)

Run `python -B option_census.py` and `python -B option_census_verify.py` in this directory. The second replay uses decimal arithmetic, squared thresholds and an independent return calculation to compare all 7,296 decisions and ten directions against the recorded results. [Protocol](crypto-trader-skills/research/new-strategies/option_census_protocol.md) · [Deribit inputs](crypto-trader-skills/research/new-strategies/option_census_dvol.json.gz) · [Binance inputs](crypto-trader-skills/research/new-strategies/option_census_binance.json.gz)

</details>

<details>
<summary>Delta execution coverage for the ten-month options census</summary>

Original file · [option_delta_readout.md](crypto-trader-skills/research/new-strategies/option_delta_readout.md)

**None of the 10 directional signals could be priced on Delta India testnet.** The external rule selected 10 out of 7,296 scheduled hours from January through October 2026, five long and five short. All signals fell on three dates. Delta's public archive returned empty successful responses for the traded and mark one-minute series of BTCUSD, ETHUSD, SOLUSD and XRPUSD on every one of those dates. The missing prior-minute prices prevented planning, margin checks and admission. No order, realized P&L, measured win rate or drawdown resulted. [External signal register](crypto-trader-skills/research/new-strategies/option_census_signals.json) · [All execution outcomes](crypto-trader-skills/research/new-strategies/option_delta_results.json) · [Official testnet endpoint](https://docs.delta.exchange/#historical-ohlc-candles-sparklines)

| UTC date | Long | Short | Successful daily one-minute requests | Four-coin entry or mark endpoint |
|---|---:|---:|---:|---|
| February 5 | 3 | 2 | 8, all empty | Unobservable |
| February 6 | 2 | 2 | 8, all empty | Unobservable |
| March 8 | 0 | 1 | 8, all empty | Unobservable |

The original active-minute model and separate three-contract volume model tracked candidate, reversed and always-long portfolios independently for every calendar month. All six versions stopped at missing inputs at each signal. The matched controls therefore have no priced comparison. The original 5.9 bp fee and 3 bp execution allowance per side, 1.5× stress and account limits remain part of the frozen test; there was no quoted entry value on which to apply them. The eight months with no signal and the missing Delta prices in February and March have different causes. [Registration](crypto-trader-skills/research/new-strategies/option_delta_protocol.md) · [Offline replay](crypto-trader-skills/research/new-strategies/option_delta_replay.py)

**Coverage cross-check.** Repeating the BTC one-minute requests in ten narrow signal windows also returned zero candles. All 24 five-minute day/series queries and 20 supported BTC/ETH five-second signal queries returned zero candles. The same one-minute endpoint returned 60 consecutive BTC traded candles for the November 18 positive control. This verifies what the historical requests returned. It cannot establish that nobody traded on those dates. [Original Delta response bytes](crypto-trader-skills/research/new-strategies/option_delta_raw.json.gz) · [Request details](crypto-trader-skills/research/new-strategies/option_delta_evidence.json.gz) · [Independent gap responses](crypto-trader-skills/research/new-strategies/option_delta_gap_receipts.json.gz)

Run `python -B option_delta_verify.py` from this folder for the portable verification. It checks the signal-register hash, daily query grid, original public responses, narrow requests and independent accounts. [Verifier](crypto-trader-skills/research/new-strategies/option_delta_verify.py)

</details>

<details>
<summary>Did the ten options signals predict the external market direction?</summary>

Original file · [option_external_readout.md](crypto-trader-skills/research/new-strategies/option_external_readout.md)

**The proposed direction was correct on 15 of 40 individual coin moves and produced a gross gain on 3 of 10 baskets.** Across the ten fixed clocks, the gross change was **−12.3891 USDT**. Only one basket remained positive after costs. Applying the original cost assumptions yielded **−21.3400 USDT net**. The underlying Binance perpetuals provided both endpoint prices. Actual prices and P&L on the Delta demo account remain unknown. [Frozen endpoint comparison](crypto-trader-skills/research/new-strategies/option_external_protocol.md) · [Public archive rows](crypto-trader-skills/research/new-strategies/option_external_evidence.json.gz) · [Delta coverage](crypto-trader-skills/research/new-strategies/option_delta_readout.md)

| Direction on identical clocks | Positive coin moves / 40 | Positive gross baskets / 10 | Gross USDT | Positive net baskets / 10 | Net USDT | Positive stressed baskets / 10 | Stressed net USDT |
|---|---:|---:|---:|---:|---:|---:|---:|
| Registered signal | 15 | 3 | −12.3891 | 1 | −21.3400 | 1 | −25.8155 |
| Reversed signal | 25 | 7 | +12.3891 | 5 | +3.4382 | 3 | −1.0373 |
| Always long | 21 | 6 | −1.8927 | 4 | −10.8436 | 2 | −15.3191 |

There were no unchanged coin endpoints. The registered signal correctly called 4/10 BTC, 4/10 ETH, 2/10 SOL and 5/10 XRP moves. Gross basket returns weight the price changes by the original 0.003 BTC, 0.03 ETH, 3 SOL and 3 XRP exposures. Fees of 5.9338 USDT and execution drag of 3.0172 USDT were identical across directions. They use the assumed 5.9 bp fee and 3 bp drag per side. The stress case increases both by 50%. [All legs and matched controls](crypto-trader-skills/research/new-strategies/option_external_results.json)

| Decision UTC, 2026 | Direction | Correct coins / 4 | Signal gross | Signal net | Reversed net | Long net |
|---|---|---:|---:|---:|---:|---:|
| Feb 5 16:05 | Long | 1 | −1.4604 | −2.3779 | +0.5429 | −2.3779 |
| Feb 5 18:05 | Short | 1 | −1.3104 | −2.2177 | +0.4031 | +0.4031 |
| Feb 5 19:05 | Long | 1 | −0.4053 | −1.3103 | −0.4997 | −1.3103 |
| Feb 5 21:05 | Long | 0 | −7.9308 | −8.8062 | +7.0554 | −8.8062 |
| Feb 5 22:05 | Short | 0 | −0.9228 | −1.7898 | +0.0558 | +0.0558 |
| Feb 6 07:05 | Short | 2 | −0.7347 | −1.6124 | −0.1430 | −0.1430 |
| Feb 6 08:05 | Short | 0 | −2.9946 | −3.8731 | +2.1161 | +2.1161 |
| Feb 6 13:05 | Long | 4 | +2.3379 | +1.4293 | −3.2465 | +1.4293 |
| Feb 6 14:05 | Long | 2 | +0.3177 | −0.5932 | −1.2286 | −0.5932 |
| Mar 8 18:05 | Short | 4 | +0.7143 | −0.1887 | −1.6173 | −1.6173 |

All ten clocks passed the independent, reset-cash affordability proxy under each of the three directional choices. Across the registered directions the modeled margin ranged from 101.12 to 107.37 against a 109.44 cap. Combined planned risk ranged from 8.14 to 8.52. This uses external Binance prices, approximate USD/USDT parity and the campaign's fixed Delta specifications. Actual exchange margin, spread, fill quantity, funding and intraminute stop/target paths are outside this endpoint calculation.

**Decision.** The original directions lost before costs. The reverse control's small base-cost profit disappears under stress, and its best observation (+7.0554 USDT) exceeds its combined net gain. All ten clocks came from just three UTC dates. The data support keeping both directions out of demo promotion.

The offline replay verified prices from eight February and March monthly Binance USD-M archives against their published checksums. An independent calculation checked 120 raw rows, the separation between signal formation and future prices, all 30 matched basket outcomes and all 120 modeled leg-level affordability checks. Run `python -B option_external_verify.py` beside the evidence. [Verification](crypto-trader-skills/research/new-strategies/option_external_verify.py) · [External market archive](https://data.binance.vision/?prefix=data/futures/um/monthly/klines/)

</details>

<details>
<summary>Independent options-flow and execution check</summary>

Original file · [option_flow_checks_readout.md](crypto-trader-skills/research/new-strategies/option_flow_checks_readout.md)

The archived Deribit responses contained 10,958 distinct currency/trade IDs across 80 currency-and-clock queries covering 40 decisions. Splitting at each ten-minute boundary yielded 160 currency intervals. Of the original prints, 2,334 qualified; six decisions had the same signed USD premium direction in all four currency/interval cells. The first period produced 5 signals in 20 decisions and the second produced 1 in 20. Only historical economic fields were used, with the final interval ending five minutes before each decision.

The source audit covered 94 requests including pagination and controls. It verified currency, option kind, explicit historical retrieval, ascending or descending order, inclusive millisecond bounds, original body hashes and the full split tree down to responses with no remaining page. It compared raw rows to the archived portable fields and tested duplicate records. Calls bought and puts sold contribute positive signed premium. Puts bought and calls sold contribute negative signed premium. USD premium is traded amount times inverse option price times the underlying index USD price. Expiry is measured at the exact 08:00 UTC maturity and the print's own time; log-moneyness was independently checked using decimal exponentiated ratio bounds. The control dated Nov 11 retrieved 65 BTC and 41 ETH prints from the archive versus zero on the ordinary host. The Dec 2 control returned 116 BTC and 114 ETH prints on both. Both sort directions agreed on trade identity and economics. [Deribit public trade history](https://docs.deribit.com/api-reference/market-data/public-get_last_trades_by_currency_and_time)

| Block | Venue | Net wins / priced | Other signals | Gross USD | Fees USD | Execution allowance USD | Net USD | Stressed net USD |
|---|---|---:|---|---:|---:|---:|---:|---:|
| Nov 11–20 | Production | 1 / 5 | 0 | −0.8805 | 2.8419 | 1.4450 | −5.1674 | −7.3108 |
| Nov 11–20 | Demo | 1 / 1 | 3 inactive previous minutes, 1 insufficient entry | +1.1340 | 0.5580 | 0.2837 | +0.2923 | −0.1286 |
| Nov 22–Dec 1 | Production | 1 / 1 | 0 | +2.1309 | 0.5445 | 0.2769 | +1.3096 | +0.8989 |
| Nov 22–Dec 1 | Demo | 1 / 1 | 0 | +2.0580 | 0.5470 | 0.2781 | +1.2328 | +0.8203 |

The independently checked first-block production reverse lost $3.5700 against the candidate's $5.1674 loss. The later production candidate beat both controls on one observation. Each venue comparison reset simulated cash to $136.80 per standalone opportunity; the chronological model was also verified. Four account/venue block paths and 128 candidate/control leg outcomes were reconciled to underlying candle prices, fee schedules, reserves, exposure and source replies. The observed results do not meet the registered requirement for positive and superior performance in both blocks. [Protocol](crypto-trader-skills/research/new-strategies/option_flow_protocol.md) · [Historical results](crypto-trader-skills/research/new-strategies/option_flow_results.json.gz) · [Independent checker](crypto-trader-skills/research/new-strategies/option_flow_checks.py)

</details>

<details>
<summary>Signed BTC and ETH option premium failed the first production block</summary>

Original file · [option_flow_readout.md](crypto-trader-skills/research/new-strategies/option_flow_readout.md)

**Decision: keep this rule out of the demo strategy.** Six of 40 fixed clocks produced a signal. Production-market modeling priced all six baskets. Five signals in the first block lost $5.1674 combined after costs, while the one signal in the second block earned $1.3096. Only two baskets could be priced on the testnet and both won. The first testnet gain became a loss under the predeclared higher-cost assumption. These retrospective samples cannot establish an increased win probability.

#### Four-coin basket results

BTCUSD, ETHUSD, SOLUSD and XRPUSD each used three contracts. The running account started each block with $136.80, with the existing leverage, combined margin and loss limits. The table gives USD. Stress charges 1.5 times the base fees and execution allowance. Drawdown is peak to trough at basket settlements. The running and stand-alone candidate had identical settlement counts and totals in these blocks. All values are modeled from historical minute data.

| UTC dates, 2026 | Delta market | Signals | Priced | Wins | Gross | Fees | Execution allowance | Net | Stress net | Maximum drawdown | Matched long net | Matched reverse net |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nov 11–20 | India testnet | 5 | 1 | 1 | 1.1340 | 0.5580 | 0.2837 | +0.2923 | −0.1286 | 0.0000 | +0.2923 | −3.2101 |
| Nov 11–20 | India production | 5 | 5 | 1 | −0.8805 | 2.8419 | 1.4450 | −5.1674 | −7.3108 | 5.1674 | −6.6722 | −3.5700 |
| Nov 22–Dec 1 | India testnet | 1 | 1 | 1 | 2.0580 | 0.5470 | 0.2781 | +1.2328 | +0.8203 | 0.0000 | −2.8832 | −2.8832 |
| Nov 22–Dec 1 | India production | 1 | 1 | 1 | 2.1309 | 0.5445 | 0.2769 | +1.3096 | +0.8989 | 0.0000 | −2.9522 | −2.9522 |

Three first-block testnet baskets had no active prior minute on at least one leg. Another lacked the three-contract minimum at entry. There were no unresolved exits among the admitted baskets. Testnet mark-price-only estimates over **all five** first-block signals also lost $4.8640 after modeled costs. These marks illustrate how the modeled subset differs from the full signal sample. Orders, actual book access at those prices, and fills were not observed.

#### Signal and archive coverage

At each of two fixed daily decision times we examined BTC and ETH options in two separate ten-minute intervals ending five minutes before the decision. We counted signed USD premiums on outright options with strikes within 0.05 absolute log-moneyness and 1–30 days to expiry. Each currency needed at least three eligible trades across two different instruments in each interval. A positive sign combined call buys and put sells. A negative sign combined put buys and call sells. All four signs had to agree. Signed premium expresses the reported trade direction and size. Dealer inventory, hedging and the intent of traders executing across several instruments remain unobserved. [Frozen rule](crypto-trader-skills/research/new-strategies/option_flow_protocol.md) · [Deribit inverse option specifications](https://support.deribit.com/hc/en-us/articles/31424939096093-Inverse-Options)

| Block | Scheduled | Eligible option prints | All four signs agreed | Opposing signs | Below evidence threshold |
|---|---:|---:|---:|---:|---:|
| Nov 11–20 | 20 | 1,313 | 5 | 9 | 6 |
| Nov 22–Dec 1 | 20 | 1,021 | 1 | 8 | 11 |

The six UTC signals were Nov 12 08:20 short, Nov 14 08:20 long, Nov 16 08:20 long, Nov 16 14:35 long, Nov 20 14:35 long, and Nov 27 08:20 short. The study used known historical dates. The five-minute embargo uses exchange trade time and gives no measurement of receipt latency at a historical trading host.

The official historical domain returned **10,958 option prints across 80 complete 20-minute currency samples**. One 1,000-record page had more data and was split into disjoint millisecond ranges. All leaf pages indicated completion. No currency sample was empty. Ascending and descending queries returned identical economic records in the four positive controls. On Nov 11, the 07:55–08:05 UTC control returned 65 BTC and 41 ETH trades from the historical service, while the main host returned zero for both. Dec 2 controls returned 116 BTC and 114 ETH records from each host. Historical availability was verified against the official archive. [Historical archive guide, page 31](https://statics.deribit.com/files/DeribitInstitutionalSetupGuide.pdf#page=32) · [Public trade fields and pagination](https://docs.deribit.com/api-reference/market-data/public-get_last_trades_by_currency_and_time)

The [option records and request hashes](crypto-trader-skills/research/new-strategies/option_flow_inputs.json.gz), [Delta minute paths and source references](crypto-trader-skills/research/new-strategies/option_flow_delta.json.gz), and [per-clock outcomes and controls](crypto-trader-skills/research/new-strategies/option_flow_results.json.gz) are portable. Run `python option_flow.py` to replay from those files without a network request.

Independent verification checked all 94 historical, split-page and control requests, rebuilt 160 currency/interval features, and reproduced 2,334 eligible prints, all six signals, 128 modeled leg calculations across the arms, and four portfolio paths. [Independent check](crypto-trader-skills/research/new-strategies/option_flow_checks.py)

</details>

<details>
<summary>BTC and ETH options volatility as a four-coin entry filter</summary>

Original file · [option_impulse_readout.md](crypto-trader-skills/research/new-strategies/option_impulse_readout.md)

**The frozen strategy produced no entries in 480 hourly decisions.** The highest ten-minute implied move that both assets cleared together was 26.53 basis points. The rule required more than 26.70 bp, equivalent to annualized DVOL above 61.2123 for each asset. Keep this version out of the demo loop. [Every scheduled decision](crypto-trader-skills/research/new-strategies/option_impulse_results.json)

| Historical period, UTC | Decisions | Missing volatility pair | Both indices failed to rise together | Both rising, below required move | Largest shared 10-minute implied move | Entries |
|---|---:|---:|---:|---:|---:|---:|
| Nov 11–20, 2026 | 240 | 2 | 158 | 80 | 23.67 bp | 0 |
| Nov 22–Dec 1, 2026 | 240 | 0 | 168 | 72 | 26.53 bp | 0 |

At five minutes past the hour, both assets had to show rising implied volatility and enough expected movement to clear stressed costs. Only after those conditions passed could momentum select a direction using closed Binance candles. A separate calculation checked each hour against the annualized threshold directly and also found zero qualifying clocks. The scheduled momentum, Delta entry, stop, deadline, margin, and daily loss checks therefore had zero admissions. The same-clock reversed and always-long controls also had zero opportunities. Win rate, drawdown on settled trades, and gross, net and stressed trade P&L are unmeasured. [Frozen protocol](crypto-trader-skills/research/new-strategies/option_impulse_protocol.md)

The first period supplied 240 of the 241 required hourly candles per asset. A second, narrower query confirmed that both series omitted Nov 20 at 20:00 UTC while supplying the two hourly neighbors on either side. This affected the decisions at 21:05 and 22:05 UTC. The second period supplied all 241 candles per asset. Deribit's index represents the options market's annualized 30-day volatility expectation. The ten-minute conversion is a modeling assumption. It does not identify actual dealer hedges or guarantee a directional return. [Independent gap responses](crypto-trader-skills/research/new-strategies/option_impulse_gap_check.json) · [Deribit index methodology](https://insights.deribit.com/exchange-updates/dvol-deribit-implied-volatility-index/)

Run `python -B option_impulse.py` in this directory for an offline replay. The portable archive contains the four raw Deribit responses, the decision windows from the hash-verified Binance minute archive, the source-manifest entries for the Delta and Binance inputs, and the contract specifications. Both research periods had been used for other strategy families; this result is historical. [Portable evidence](crypto-trader-skills/research/new-strategies/option_impulse_evidence.json.gz) · [Replay](crypto-trader-skills/research/new-strategies/option_impulse.py)

</details>

<details>
<summary>Round 3 audit of passive entries and timed exits</summary>

Original file · [passive-audit.md](crypto-trader-skills/research/new-strategies/passive-audit.md)

All 248 settled modeled positions reconciled to the archived one-minute trade candles using independent decimal arithmetic. The archive contained 69 March positions and 179 April positions across the three separate rule accounts. February has no candle coverage. None of the three rules qualified. [Frozen protocol](crypto-trader-skills/research/new-strategies/round3-protocol.md) · [Replay results](crypto-trader-skills/research/new-strategies/round3.json)

#### Source coverage

The saved compressed tape SHA-256 was `d450117d346c1c7945e7620958a59f7bcb00e285610c8cd6b1662f260f86128d`. The capture and frozen rule hashes matched the replay. Every stored bar had a unique minute-grid timestamp, valid OHLC ordering and nonnegative volume. Each period requested 21,600 test minutes per symbol, plus 1,440 preceding warm-up minutes.

| UTC test dates | BTC rows | ETH rows | SOL rows | XRP rows | Interpretation |
| --- | ---: | ---: | ---: | ---: | --- |
| February 1–15 | 0 | 0 | 0 | 0 | All warm-up and test minutes unavailable |
| March 1–15 | 4,028 | 4,028 | 4,024 | 4,020 | At most three partial or full dates, no prior-day warm-up |
| April 1–15 | 21,599 | 21,578 | 21,546 | 21,328 | Gaps plus 428, 2,708, 9,644 and 14,611 zero-volume rows respectively |

Independent public testnet API requests for BTC and SOL returned HTTP 200 and empty results for ten-minute slices starting February 8 and March 12 at 12:00 UTC. In the March 13 04:48–04:57 window the first returned BTC minute was 04:52 and the first SOL minute 04:54, matching the archive. Both returned ten rows for April 10 at 12:00 UTC. These samples verify published coverage at the selected times. They cannot establish why older rows were absent. Treat February as unavailable and March as partial. [Delta candle endpoint](https://docs.delta.exchange/#candlesticks)

#### Matches to the registered execution convention

For every settled row the audit verified the five-minute decision grid, one-minute delay, hour-boundary veto, absence of overlapping same-symbol positions within a rule, strict passive-side opening, one-tick penetration and total minute volume of at least three contracts. It reconstructed the first allowed stop, target or deadline from the raw tape, including adverse gap prices, no improved target price and no favorable entry-minute target. All quantities, entry and exit prices, exit reasons, times, fees, exit-only execution drag and net P&L matched.

For example, the April 1 02:10 UTC BTC wick-offer decision posted a hypothetical sell at 68,019.5. The 02:11 bar opened at 64,972.2, reached 68,100 and recorded 667 contracts. It offers no chronology for its low relative to the assumed sale. The 02:12 bar ranged from 64,972.2 to 69,447, spanning both protective levels. Stop priority selected 68,699.7 and assigned the close of that bar, 02:13. Three contracts lost $2.040600 gross, $0.241993 in modeled fees and $0.061830 in exit drag, for −$2.344423 net. The volume-node rule separately proposed the same trade. Counting both rows would overstate independent evidence.

The first implementation could shift an exact stop or target by one tick during binary floating-point multiplication. The corrected implementation uses decimal arithmetic before rounding. Synthetic checks verified the 2,045.10 target on a 2,005.00 ETH buy with a 0.05 tick and the 1.1110 stop on a 1.1000 XRP short with a 0.0001 tick. Both the independent reconstruction and the regression suite ran on the corrected implementation. [Synthetic checks](crypto-trader-skills/research/new-strategies/passive_checks.py)

| Held-out April | Settled trades | Entry dates | Base net USD | Stressed net USD | Lower day-bootstrap mean USD | Unresolved exits |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Peer dip bid | 47 | 15 | −10.391635 | −15.214403 | −0.412613 | 3 |
| Wick supply offer | 24 | 5 | −17.664124 | −20.459286 | −0.949494 | 4 |
| Volume-node recoil | 108 | 8 | +2.979739 | −5.917592 | −0.205473 | 4 |

The April volume-node result came from ETH (+$11.0963, 71 closes), offset by BTC (−$6.6296, 34 closes) and SOL (−$1.4870, three closes). XRP had zero settled closes. Its stressed loss, negative lower bound, eight active dates and four unresolved exits independently preclude qualification. Under the registered risk policy an unresolved exit blocks its symbol and continues to reserve risk, so measured quote and close counts are censored. Risk reservation and four-symbol quote counts describe the replay's assumptions about capacity. Margin, four-way fills and any liquidations require separate evidence.

#### Time held and requirements for a prospective simulator

The modeled deadline is ten minutes after the start of the fill minute. If a resting order filled at second 59 and the deadline minute's first trade occurred at second zero, elapsed time would be about nine minutes. The reverse timing can produce almost eleven minutes. Neither the exact holding time nor a systematic bias can be inferred from OHLCV. A first trade could be on the wrong side or too small for liquidation. One-tick penetration and total minute volume cannot identify aggressor, quantity at the crossed prices, the live spread or queue position. A favorable or adverse price can also have occurred before the proposed trade. The conservative adverse-first rule resolves ambiguity for scoring.

A prospective paper executor needs a timestamped post-only quote decision, a latency and acceptance model, continuously recorded bid/ask levels with sizes, and same-venue sequenced trades with side, price and size. Preserve expirations, partial fills, gaps and cancellations. Credit any trade-through using only qualifying volume after activation. Measure the deadline from the inferred fill event, with an explicit first-fill versus per-fill policy, then value the close from executable opposite-side depth after the applicable latency. Preserve unrealized exposure if depth runs out. Report these as modeled events. Actual demo verification requires exchange acknowledgments, fills, cancellation/protection records, margin, fees and signed funding. [Passive execution evidence](crypto-trader-skills/research/new-strategies/round2-audit.md)

</details>

<details>
<summary>What happened after the simulated passive fills?</summary>

Original file · [passive-diagnosis.md](crypto-trader-skills/research/new-strategies/passive-diagnosis.md)

Across the three hypothetical accounts, 782 settled trades generated **−$0.13 gross** and **−$180.20 after costs**. Modeled commissions of $143.55 and exit execution drag of $36.52 explain almost the entire pooled loss. Of 361 gross winners, only 173 finished positive. Initial price movement commonly went against the passive order. A sustained directional disadvantage beyond the fill minute did not replicate consistently across periods.

The study uses the previously registered one-minute Delta India testnet public candle windows of April 16–30, May 16–30 and June 16–30, 2026 UTC. It covers modeled penetrations, three contracts per order and the original stops, targets and ten-minute deadline. Multiple rules can participate in the same event. An additional 24 inferred fills had unresolved exits. [Verified extension report](crypto-trader-skills/research/new-strategies/passive_extension.json) · [Public tape and reproduction method](crypto-trader-skills/research/new-strategies/passive_extension.py)

#### Which outcomes explain the loss?

| Cohort | Trades | Gross USD | Commission USD | Exit drag USD | Net USD |
| --- | ---: | ---: | ---: | ---: | ---: |
| Peer dip bid | 119 | +31.82 | 19.46 | 4.95 | +7.41 |
| Wick supply offer | 230 | −82.25 | 43.79 | 11.15 | −137.19 |
| Volume node recoil | 433 | +50.31 | 80.30 | 20.42 | −50.42 |
| BTC | 424 | +9.92 | 109.46 | 27.85 | −127.39 |
| ETH | 310 | −6.05 | 22.13 | 5.63 | −33.80 |
| SOL | 38 | −4.02 | 11.91 | 3.03 | −18.97 |
| XRP | 10 | +0.02 | 0.05 | 0.01 | −0.04 |

Rule and symbol rows are two views of the same fills. BTC alone incurred $137.31 of modeled drag and commissions. The peer dip bid's three-period total hides losses in April and June. The wick offer lost money before costs. The volume-node rule generated positive gross cash P&L, which its turnover consumed.

| Exit | Count | Mean modeled minutes | Gross USD | Net USD |
| --- | ---: | ---: | ---: | ---: |
| Ten-minute deadline | 633 | 10.00 | −6.65 | −145.55 |
| Stop | 102 | 1.89 | −182.06 | −209.08 |
| Gap stop | 1 | 1.00 | −0.77 | −0.86 |
| Target | 22 | 2.73 | +87.17 | +80.67 |
| Gap target | 24 | 1.04 | +102.18 | +94.61 |

The average hold was 8.45 minutes, with a median of ten. Exit times use the fill-minute start and the simulator's minute-boundary convention. The 103 one-minute exits concentrate much of the sequence uncertainty. Deadline exits produced little gross directional value relative to their costs.

#### Last-trade prices around the fill

For a buy use side +1, for a sale −1. Signed change is `10,000 × side × (observed trade close / limit − 1)`. The immediately preceding positive-volume minute's close measures the distance between the last observed trade and the limit. Positive pre-placement values indicate a better hypothetical entry. At subsequent boundaries, a positive value means the traded close moved in the position's favor relative to its limit. At +1 minute the measured close belongs to the modeled fill minute. At +5 and +10 it belongs to the candles starting four and nine minutes later. The actual fill timestamp, queue position, bid, ask and midpoint are unavailable. These are trade-price observations, including after a modeled stop or target. They are separate from realized P&L.

| Observation | Visible / 782 | Median signed bp | Matched 737 median bp | Positive in the matched 737 |
| --- | ---: | ---: | ---: | ---: |
| Last pre-placement close versus limit | 764 | +5.873 | +5.868 | 664 |
| +1 minute close versus limit | 782 | −1.136 | −0.965 | 283 |
| +5 minutes | 765 | −0.294 | −0.294 | 361 |
| +10 minutes | 759 | +0.279 | +0.279 | 376 |

The typical fill gave up the apparent pre-placement advantage in its first minute. A trade is selected precisely because the price traded through the resting quote, which mechanically favors adverse first-minute paths. At ten minutes the median was close to flat, well below the approximate 14.8 bp turnover hurdle when prices are stable. The result does not identify who initiated the market trades or why.

For a separate comparison, measure each event's signed return **from its +1 close to its +10 close**, excluding the penetration minute. Match it to the same instrument, side and UTC clock minute on both adjacent calendar dates within the same study block. Require positive-volume prints for both horizons on all three dates. Compare the event drift to the average of its two neighboring drifts. Among 579 matched strategy observations the median paired difference was +0.537 bp. By April, May and June it was −2.395, +1.189 and +2.321 bp. Collapsing repeated symbol/side/minute events gives 552 matched events with a +0.267 bp median difference and 280 positive differences. Same-clock matching controls for timing and direction while leaving volatility, depth, public information and market regime unmatched. The direction reversal by month and near-zero median do not establish persistent adverse selection or a profitable rebound.

#### Price extremes and missing evidence

Three observed ten-minute markouts exceeded 100% in absolute value. On 24 May at 18:16 UTC the ETHUSD testnet candle opened at $2,098.05 and closed at $1. A modeled $11 peer-dip bid stopped at $10.85. The ten-minute observation closed at $2,090, implying **+1,890,000 bp** relative to the hypothetical limit long after its simulated exit. The all-fills ten-minute arithmetic mean was +2,625.9 bp. The median was +0.279 bp. Preserving the raw archive and reporting both shows how a few testnet prints dominate an average.

All 49 modeled fills whose entry minute's high–low range exceeded 10% of their limit occurred in May. Their combined net was −$11.93. The other 733 still lost $168.27 after costs. For the volume-node rule alone those 15 wide-range fills contributed +$34.98 of its +$29.72 May net. The remaining May observations for that rule netted −$5.26. For peer dip, five wide-range observations supplied +$9.07 of +$23.15. This is a retrospective sensitivity description using the entire fill minute. Its range was unavailable at quote placement.

The 24 unresolved positions had observable positive-volume closes for 24, 18 and 13 events at +1, +5 and +10 minutes respectively. Their median markouts were −4.675, +8.137 and +4.403 bp. These partial paths cannot settle the positions. Full trade paths, queues and fees would be needed to distinguish ordinary price noise from a genuinely exploitable or adverse execution mechanism. No exchange fill or strategy promotion follows from this diagnosis. [Reproducible calculations](crypto-trader-skills/research/new-strategies/passive_diagnosis.py)

</details>

<details>
<summary>Four-coin passive quotes on December 2–3, 2026</summary>

Original file · [passive_room_checks_readout.md](crypto-trader-skills/research/new-strategies/passive_room_checks_readout.md)

The registered four-coin quote produced **zero seconds with positive modeled room after costs**. Removing the 1 bp per-side execution allowance still produced zero positive seconds when both quotes improved by one tick. One December 3 bucket at the unchanged touch became positive under commission alone. This separate sensitivity leaves the decision to withhold a new demo pilot intact.

##### Clock and quote coverage

| Archive and clock rule | Complete books / scheduled seconds | Joint one-tick improvement possible | Positive at improved quotes, registered / fee-only | Positive at unchanged touch, registered / fee-only |
|---|---:|---:|---:|---:|
| Dec 2, strict L1 | 508 / 1,305 | 0 / 508 | No eligible quotes | 0 / 0 of 508 |
| Dec 3, strict L2 | 0 / 1,803 | No eligible books | Unmeasurable | Unmeasurable |
| Dec 3, relative L2 | 811 / 1,803 | 3 / 811 | 0 / 0 of 3 | 0 / 1 of 811 |

Dec 2 uses whole seconds near a BTC receipt within funding-clear, uninterrupted ten-minute subscription intervals. Dec 3 uses three registered windows of 601 one-second buckets. Each bucket selects the first received book for each instrument. The December 3 rows describe the same windows evaluated twice. At least one exchange publication timestamp exceeded its own local receipt in every one of the 811 otherwise usable buckets. The largest such difference within each bucket ranged from 85.969 to 131.819 ms.

ETH constrained the basket. Its original spread was one tick in all 508 usable December 2 seconds. On December 3 it was one tick in 805 of 811 buckets and two ticks in three more. With a one-tick spread, raising the bid and lowering the ask each by one tick moves each leg to the existing opposite touch. The new bid exceeds the new ask. At two ticks both new prices coincide. Only an original spread of at least three ticks leaves a distinct passive bid and offer after the adjustment. BTC also had two one-tick spreads on December 3. SOL and XRP had at least three ticks in every complete bucket.

##### Cost of both sides at the best registered second in each row

USD amounts below are for three contracts in each of BTC, ETH, SOL and XRP together. Commission is a modeled 2.36 bp on each side. The allowance is 1 bp on each side. The original bid and ask have the same combined notional as the symmetrically improved bid and ask.

| Archive and quotes | Gross width | Commission | Room after commission alone | Execution allowance | Registered net room | Net at 1.5× combined costs |
|---|---:|---:|---:|---:|---:|---:|
| Dec 2 strict, unchanged touch | 0.072000 | 0.213766 | −0.141766 | 0.090579 | −0.232344 | −0.384517 |
| Dec 3 relative, both improved | 0.061200 | 0.210615 | −0.149415 | 0.089244 | −0.238659 | −0.388588 |
| Dec 3 relative, unchanged touch | 0.299100 | 0.210743 | +0.088357 | 0.089298 | −0.000941 | −0.150961 |

The one commission-only positive bucket started at 03:47:10 UTC on December 3. SOL contributed $0.2946 of the $0.2991 gross width. ETH had a one-tick spread. First local receipts across the four instruments spanned 111 ms and all four publications failed strict chronology. Break-even total cost for that snapshot was 3.349465 bp per side, just below the registered 3.36 bp. Capturing its width would have required buying and selling the specified quantity on each book at the quoted prices. Displayed resting size and a quote within the same one-second bucket establish neither queue position nor those eight fills. Realized P&L is unknown.

##### Reproduction

Run `python -B passive_room_checks.py` beside the study to rebuild all published counts, fee sensitivities and quote geometry from the portable evidence. Supply `--raw-root F:/Trade-research-scratch` to additionally rebuild the strict L1 quotes from the nine sealed December 2 chunks and the first L2 observations from the December 3 terminal tape. Both paths were checked. The comparison uses exact decimal arithmetic. The original capture SHA-256 is recorded in [the independent results](crypto-trader-skills/research/new-strategies/passive_room_checks_results.json); the decision rules are in [the original protocol](crypto-trader-skills/research/new-strategies/passive_room_protocol.md).

</details>

<details>
<summary>Could a stationary spread pay for two passive fills?</summary>

Original file · [passive_room_readout.md](crypto-trader-skills/research/new-strategies/passive_room_readout.md)

At the unmodified best bid and ask, **none of the 508 eligible seconds on December 2, or 811 eligible seconds under the relative-clock method on December 3**, offered a stationary four-coin spread wide enough to cover the assumed two passive executions. At the best observed second the cost-adjusted width was −$0.23234 and −$0.00094 respectively. The December 3 strict-clock check had zero four-coin books. [Timing definitions](crypto-trader-skills/research/new-strategies/passive_room_protocol.md) · [Results](crypto-trader-skills/research/new-strategies/passive_room_results.json)

Improving each side by one tick left room for a four-coin two-sided quote at zero December 2 seconds and just three December 3 seconds. The best of the three remained −$0.23866 after modeled maker fees and execution allowances. The positive *gross* width reached only $0.0612. Overlapping seconds are repeated views of the same two short recordings. Even a positive width would require fills on both sides at those prices and would leave interim inventory risk. No such fill or new account order was observed here. [Source evidence](crypto-trader-skills/research/new-strategies/passive_room_inputs.json.gz) · [Calculation](crypto-trader-skills/research/new-strategies/passive_room.py)

</details>

<details>
<summary>Did the passive quotes trade through in all four markets?</summary>

Original file · [passive_terminal_readout.md](crypto-trader-skills/research/new-strategies/passive_terminal_readout.md)

**No complete four-coin entry was observable.** Two rules had four eligible quotes at both decision and placement on the same December 2, 2026 clock at 19:40 UTC. For each rule, all four assets stayed below three observed contracts strictly through the limit during the placement window. A four-coin exit, win rate and realized P&L are therefore unavailable. [Verified windows](crypto-trader-skills/research/new-strategies/passive_terminal_results.json)

| Frozen rule | Distinct clocks | Eligible individual windows | Three contracts through | Four-coin placements | Four-coin print confirmations |
|---|---:|---:|---:|---:|---:|
| Peer dip bid | 36 | 16 | 1 | 1 | 0 |
| Wick supply offer | 36 | 14 | 0 | 0 | 0 |
| Volume-node recoil | 36 | 30 | 0 | 1 | 0 |

The v1 observer recorded four clocks and v2 recorded 32, with zero overlapping decision clocks. Only v2 recorded eligible individual placements. The first terminated tape supported 39 rule/leg windows and the second supported 21. All 60 had complete observed trade-subscription coverage; six duplicate quote terms across rules left 54 distinct physical proposals. Across every enrolled placement, the only threshold-crossing observation was an ETH peer-dip buy proposal at 20:05 UTC. Its limit was $1,675.65 and one qualifying opposite-aggressor print accounted for 26 contracts. The conditional ten-minute deadline bid was $1,677.35 with 1,503 displayed contracts. These public values describe one isolated leg. A private order, fill, queue position or closed basket cannot be inferred. The public trades channel has no exchange sequence proving exhaustive market coverage. [Strict public-print rule](crypto-trader-skills/research/new-strategies/passive_print_audit.py)

The audit verified 39 finalized chunks and their decompressed hashes, volume, direction, tick penetration, activation/expiry boundaries and clock identity. An independent raw-event recount reconstructed all 60 complete windows, including the conditional bid. Run `python -B passive_terminal.py --root <capture-directory>` and `python -B passive_terminal_verify.py --root <capture-directory>` against the two original tape directories and R3 observer databases. [Replay](crypto-trader-skills/research/new-strategies/passive_terminal.py) · [Raw-event verification](crypto-trader-skills/research/new-strategies/passive_terminal_verify.py)

</details>

<details>
<summary>How often could changing direction have saved a recorded trade?</summary>

Original file · [payoff_frontier_readout.md](crypto-trader-skills/research/new-strategies/payoff_frontier_readout.md)

All 209 three-contract longs and all 65 original baskets belonged to November 19, 2026 in India. The 418 matched entry and exit fills produced 49 winning legs, 14 winning baskets and a **$23.9012 net loss**. The question is how many of these same opportunities could have finished positive if direction could be chosen after the outcome was known, keeping the original clock, contract, quantity, recorded prices and commissions.

**Even perfect foresight permitted only 32/65 winning baskets (49.23%) if all coins took the same direction.** Letting every coin take its own best direction increased this to 35/65 (53.85%). At least 93/209 individual legs and 30/65 baskets could not cover their costs even under the most favorable permitted direction and short-funding assumption. A direction-only rule forced to take all four standard coins at all 31 exact-four clocks could never exceed 14/31 wins (45.16%) with one common direction. In that subset independent directions raised the maximum to 16/31 (51.61%).

| Same-fill group | Actual winning legs | Maximum winning legs¹ | Actual winning baskets | Best common direction | Best independent directions |
|---|---:|---:|---:|---:|---:|
| All compositions | 49/209 | 116/209 | 14/65 | 32/65 | 35/65 |
| Exact BTC, ETH, SOL, XRP | 29/124 | 64/124 | 7/31 | 14/31 | 16/31 |
| Other original compositions | 20/85 | 52/85 | 7/34 | 18/34 | 19/34 |
| Nov 18 UTC decision date | 13/58 | 36/58 | 6/20 | 14/20 | 14/20 |
| Nov 19 UTC decision date | 36/151 | 80/151 | 8/45 | 18/45 | 21/45 |

¹ This table reverses the sign of the recorded long funding for hypothetical shorts. Six legs had nonzero funding, totaling −$0.02931 signed and $0.03159 in absolute value. A short's funding was never observed. Holding its absolute magnitude fixed and allowing either sign gives a 115–116 range for winning same-fill legs (55.02–55.50%). Carrying the same signed funding onto a short gives 115. The two basket ceilings and the exact-four counts are unchanged across those cases. These conditional bounds rely on unchanged holding times and funding magnitude. The UTC split describes two parts of the same Indian trading day.

##### Net payoff and the cost hurdle

With opposite funding on shorts, foresight raised same-fill net P&L from −$23.9012 to **+$5.1074** for one sign per basket or **+$7.6334** for independent signs. Relative to $21.8079 in total actual commission, this left little room for prediction error. Applying the best hindsight direction for each coin once for the whole day still lost $17.3113. Across the admissible funding signs the pooled common-direction ceiling was +$5.0465 to +$5.1097, and the independent-direction ceiling was +$7.5725 to +$7.6357.

To break even while trading every original clock and paying those fees, a common-direction model needed to predict the sign of **90.51% of the summed absolute pre-fee basket movement**, weighting each call by its dollar movement including signed funding. A model predicting each leg separately needed 87.04% by the corresponding leg-weighted measure. This is not a count of forecasts required to be correct. With symmetric funding, a right call earns the absolute movement and a wrong call loses the same amount, so the break-even share equals one half plus commission divided by twice total absolute movement.

| Price used at the two original fill timestamps | Long-only winning legs / baskets | Hindsight winning legs¹ | Best common-direction baskets¹ | Best independent-direction baskets¹ | Perfect common / independent net¹ |
|---|---|---:|---:|---:|---:|
| Actual executed price | 49 / 14 | 116 | 32 | 35 | +$5.1074 / +$7.6334 |
| Delta mark attached to each fill | 56 / 14 | 116 | 31 | 32 | +$4.9244 / +$7.1916 |
| Delta spot reference attached to each fill | 53 / 14 | 114 | 32 | 33 | +$4.2773 / +$6.5014 |

The denominator is 209 legs or 65 baskets. The same recorded commission is charged for every price substitution. Allowing both signs of short funding shifts mark-leg wins to 115–116; spot-leg wins to 113–114, common spot baskets to 31–32 and independently signed spot baskets to 32–33. Opposite-side fills could differ because bid and ask, price impact and execution times can change. Neither spot nor mark was an executable price commitment.

##### Coin composition

| Coin | Actual positive | Best-direction positive¹ | Actual net | Best-direction net¹ |
|---|---:|---:|---:|---:|
| BTC | 10/47 | 23/47 | −$9.0078 | +$2.0375 |
| ETH | 16/61 | 29/61 | −$2.7295 | +$1.3180 |
| SOL | 8/36 | 23/36 | −$11.6178 | +$4.0182 |
| XRP | 15/60 | 39/60 | −$0.2753 | +$0.1788 |
| DOGE | 0/5 | 2/5 | −$0.2708 | +$0.0809 |

SOL provided the largest gross opportunity to improve the dollar outcome despite its poor realized result. XRP offered more potentially winning positions in count and very little total dollar headroom at three contracts. Market selection matters for both denominators and exposure. One day and five DOGE observations cannot justify ranking coins for future trades.

**Decision.** Test in advance whether an entry can be skipped when the prospective move is too small for its cost, then measure net dollars, participation and win rate together on new dates. Direction learning can help where price movements actually exceed costs. The fixed-clock, mandatory-entry, four-coin common-direction policy restricted its own achievable win fraction on this sample. An earlier filter based on the prior same-coin spot move admitted 13 baskets and lost $4.3002; that filter does not yet supply an effective abstention rule. [Previous chronological filter](crypto-trader-skills/research/new-strategies/fill_reference_readout.md)

##### Reproduction

The full local audit reconciled the shared workbook to 418 fill-side commissions, 208 cashflow postings and six funding postings, then independently enumerated every direction combination in each basket. The public-only check reconstructs the same-fill all-cohort and exact-four conclusions from the shared workbook. Per-coin spot and mark reproductions require the private fill evidence. The published JSON includes only group aggregates and the workbook fingerprint. Run `python -B payoff_frontier.py --check-workbook` for the public check or `python -B payoff_frontier.py` for full reconciliation. [Aggregate evidence](crypto-trader-skills/research/new-strategies/payoff_frontier_results.json)

</details>

<details>
<summary>Did the peer-dip bid capture a repeatable rebound?</summary>

Original file · [peer_public_readout.md](crypto-trader-skills/research/new-strategies/peer_public_readout.md)

The original $7.41 modeled gain depended on the assumed limit-entry prices. Across the 119 closed legs, the favorable difference between the entry-minute opening trade and the hypothetical resting bid contributed **+$255.54 gross**. The price movement from those same opening trades to the original modeled exits contributed **−$223.72 gross**. This reconciles to +$31.82 gross and +$7.41 after modeled fees and exit costs. Repricing the original signals against public Delta India production data produced losses after costs in all three periods. There were zero exchange orders or verified passive fills. [Original calculation and monthly attribution](crypto-trader-skills/research/new-strategies/peer_public_original_attribution.json) · [Frozen transfer design](crypto-trader-skills/research/new-strategies/peer_public_protocol.md)

| Second-half block, 2026 | Original closed legs | Original modeled net | Production activation minutes through transferred bid | Wins among priced production brackets | Production modeled bracket net | Stressed net |
|---|---:|---:|---:|---:|---:|---:|
| April | 26 | −$9.0912 | 17 | 0/17 | −$8.5580 | −$10.9703 |
| May | 51 | +$23.1482 | 28 | 3/28 | −$8.5406 | −$11.8207 |
| June | 42 | −$6.6485 | 34 | 6/34 | −$5.5311 | −$8.3919 |
| Combined | 119 | **+$7.4085** | **79** | **9/79** | **−$22.6297** | **−$31.1829** |

May accounted for $250.83 of the original $255.54 opening-to-limit difference. A May 24 ETH demo minute, for example, opened at $2,098.05 while the assumed bid was $11 and the stop exit was $10.85. That observation contributed $62.61 of favorable opening-to-bid arithmetic and still lost half a cent after costs. Using each original opening price but preserving its original exit yields −$248.28 net across 119 legs. This calculation isolates how much the assumed entry price mattered. A different entry would change stop and target placement, so it cannot be interpreted as the return of a separate executable strategy. [Original demo source](crypto-trader-skills/research/new-strategies/passive_extension.json)

The production check preserved each original bid’s fractional distance below its last closed demo reference, transferred the distance to the production mark available before the decision, and rounded down to the production tick. Eight of 119 original reference minutes recorded zero trade volume; the original aggregated five-minute rule nevertheless used their close. Of 119 production activation minutes, 79 opened above the bid, traded at least three contracts and reached at least one tick below the bid. Of the other 40, 38 missed the one-tick threshold, one opened through the bid, and one lacked three contracts. Aggregate volume during a minute cannot establish contracts traded at a particular price or queue priority. The 112 eligible five-second BTC/ETH queries across the closed and unresolved samples each returned zero archived bars. No claims about tick sequence can be made from those queries. [Production OHLCV and contract terms](crypto-trader-skills/research/new-strategies/peer_public_inputs.json.gz) · [Delta market data documentation](https://docs.delta.exchange/#get-historical-ohlc-candles)

On the 79 qualifying production minutes, the hypothetical price advantage versus the activation-minute open added +$6.56 gross. The subsequent open-to-open ten-minute move lost $11.87 gross. At the assumed bid the combined ten-minute return was −$22.41 after costs, versus −$28.98 at the activation-minute open with the same costs and endpoints. With the original one-percent stop and two-percent target, gross was −$5.52, fees $13.64 and exit allowance $3.47, for the **−$22.63** in the table. Costed production mark returns across *all* 119 original decision legs totaled −$35.81 (9 positive), and the 118 pairs of active trade endpoints totaled −$36.42. These sensitivity results condition on the original demo sample and do not measure the chance of a live order filling.

**Seven originally unresolved legs were analyzed separately.** The frozen rule's isolated replay identified two in April, two in May and three in June. Production minutes penetrated one of two April bids (modeled −$0.4653), zero of two May bids and one of three June bids (−$0.0566). Combined net across the two hypothetical production brackets was −$0.5219; the corresponding original demo exits remain unknown. Across all seven production mark endpoints, one was positive and the aggregate was −$0.3117. [Per-leg and monthly results](crypto-trader-skills/research/new-strategies/peer_public_results.json)

The independent verifier checked all 126 original references and entry clocks, all 79 plus two qualifying production price paths, the original four contract quantities, tick rounding, costs and monthly aggregation. It reproduced all 119 original modeled gross results and decomposed their original entry-price advantage against the original archived trade opens. [Independent verifier](crypto-trader-skills/research/new-strategies/peer_public_verify.py)

</details>

<details>
<summary>A price pullback after the positioning signal did not reliably cover costs</summary>

Original file · [position_pullback_readout.md](crypto-trader-skills/research/new-strategies/position_pullback_readout.md)

The rule accepted 43 of 328 original divergence proposals. Before each entry the signed four-coin portfolio had first risen for twenty minutes, then fallen by more than estimated round-trip costs over ten minutes. The last input candle closed at least five minutes before the decision. Testing kept all four original directions, dates and cost assumptions. The historical unfiltered results were already known. [Frozen rule](crypto-trader-skills/research/new-strategies/position_pullback_protocol.md) · [Lagged feature vectors and sources](crypto-trader-skills/research/new-strategies/position_pullback_features.json.gz)

| Period | Selected / original offers | Production wins / priced | Production net | Production stressed net | Testnet wins / priced | Testnet known net |
|---|---:|---:|---:|---:|---:|---:|
| July | 4/29 | 2/4 | −$0.53605 | −$2.24138 | 0/2 | −$5.20293 |
| August | 33/237 | 1/2 | +$6.53406 | +$5.64519 | 1/2 | +$6.68353 |
| Nov 19–Dec 2 | 6/62 | 2/6 | −$4.25495 | −$6.59647 | 0/1 | −$0.78554 |

Only two of the 33 August selections were affordable on each venue. Always-long on those same two production entries returned +$8.35902. Earlier rows used five-minute bracket simulations; the later row used one-minute traded and mark data. In July testnet also had one unobservable entry and one unobservable exit. In the latest testnet block three selected signals lacked active prior trade and two lacked entry volume. Every selection preceded consideration of these outcomes. No period qualified this modification for an account experiment.

The [results](crypto-trader-skills/research/new-strategies/position_pullback_results.json.gz) include rejected offers, costs, stressed profits, dates, side counts and matched controls. An [independent implementation](crypto-trader-skills/research/new-strategies/position_pullback_checks.py) rebuilt all 328 selections using exact rational arithmetic, checked the original July/August input ZIPs, and reproduced the reference costs and sign distributions. The main [replay](crypto-trader-skills/research/new-strategies/position_pullback.py) runs offline on portable features and the registered market observations. There were no account orders.

</details>

<details>
<summary>July and August positioning replay at five-second resolution</summary>

Original file · [positioning_5s_readout.md](crypto-trader-skills/research/new-strategies/positioning_5s_readout.md)

**Zero of the 48 previously registered basket attempts had enough five-second data to calculate a four-coin P&L.** These were 36 July attempts on 31 distinct clocks and 12 August attempts on 10 distinct clocks. For all 41 clocks the Delta India testnet endpoint accepted both the BTCUSD and ETHUSD traded-candle requests. All **82 successful requests returned zero observations** from the opening five-second interval through the exact ten-minute deadline, inclusive. This establishes the coverage gap at these specific opportunities. [Captured exchange responses](crypto-trader-skills/research/new-strategies/positioning_5s_tape.json.gz) · [Attempt reconciliation](crypto-trader-skills/research/new-strategies/positioning_5s_results.json)

The service explicitly rejected the five-second mark symbol for each of BTC and ETH at one clock in each month. The error identified BTCUSD and ETHUSD as the two supported identifiers. The audit used the advertised traded symbols at all 41 clocks. Without an active trade entry, causal mark path and active exit, a cash P&L or win rate remains unknown. Deduplicating the source clocks preserves multiple strategy attempts on the same market event. [Public Delta testnet candle endpoint](https://cdn-ind.testnet.deltaex.org/v2/history/candles) · [Prior attempts and one-minute models](crypto-trader-skills/research/new-strategies/positioning_minute_results.json)

| Strategy | Registered attempts | One-minute mark-trigger baskets priced | One-minute known net USD | Five-second baskets priced | Matched P&L change |
|---|---:|---:|---:|---:|---|
| Position build | 14 | 8 | −8.09 | 0 | Unknown |
| Large-trader divergence | 28 | 9 | −5.72 | 0 | Unknown |
| Deleveraging reversal | 6 | 3 | −3.02 | 0 | Unknown |

**Positive control.** The same endpoint, interval, duration and symbols returned 121 BTC five-second candles and 120 ETH candles for November 23, 14:05–14:15 UTC. All 121 BTC intervals and 32 ETH intervals had positive volume. At 14:05:00 ETH had no five-second candle. At 14:15:00 ETH recorded $2,726.30 throughout the interval with reported volume of two contracts. This adds evidence about the unusually large modeled loss on that date in the separate volatility-band transfer experiment. The recorded opening five seconds provide no entry print, and the outlier deadline interval traded fewer than the strategy's three contracts in total. Its one-minute simulated net loss remains a conditional price sensitivity. [Original volatility-band analysis](crypto-trader-skills/research/new-strategies/family_transfer_readout.md) · [Control candle records](crypto-trader-skills/research/new-strategies/positioning_5s_results.json)

To reproduce the audit offline, run `python -B positioning_5s.py verify` in this directory. It checks all original market clocks and directions' parent records, both traded-symbol receipts for every clock, the four mark-symbol rejections, the later positive control and the null results per attempt. No strategy threshold or prior ledger changed, and the research submitted zero orders. [Reproduction](crypto-trader-skills/research/new-strategies/positioning_5s.py)

</details>

<details>
<summary>Positioning strategies at one-minute resolution</summary>

Original file · [positioning_minute_readout.md](crypto-trader-skills/research/new-strategies/positioning_minute_readout.md)

The three previously registered positioning rules had 48 attempted historical baskets at 41 different market times. This check requested one-minute public Delta trade and mark candles for every attempted basket, including the original 13 unresolved attempts. It retains the original admission times, directions and three-contract sizes. An entry or deadline with no active trade minute is unknown. No account orders were submitted. [Original outcomes](crypto-trader-skills/research/new-strategies/round6-results.json) · [One-minute market inputs](crypto-trader-skills/research/new-strategies/positioning_minute_tape.json.gz)

| Rule | Attempts | Trade-trigger fully priced | Trade-trigger wins | Known net USD | Mark-trigger fully priced | Mark-trigger wins | Known net USD |
|---|---:|---:|---:|---:|---:|---:|---:|
| Position build | 14 | 8 | 0 | −12.11 | 8 | 0 | −8.09 |
| Large-trader divergence | 28 | 10 | 4 | +5.84 | 9 | 2 | −5.72 |
| Deleveraging reversal | 6 | 3 | 2 | −5.15 | 3 | 2 | −3.02 |

Each total covers the baskets with sufficient data for that model. Comparing identical opportunities changes the interpretation of the divergence result. Eight divergence baskets could be priced under all three assumptions. On those eight, the original five-minute model lost $1.70, the one-minute trade-trigger model lost $1.71 and the mark-trigger model lost $5.09. Trading the full 28 attempts has unknown net P&L. The positive $5.84 on ten trade-trigger baskets cannot establish an executable edge. [Per-leg details and coverage](crypto-trader-skills/research/new-strategies/positioning_minute_results.json)

The trade-trigger variant uses one-minute trade ranges, adverse-first ambiguous touches and opening gap prices at a stop. The other variant tests the mark-price triggers used by the account bracket, values a triggered exit at the next active minute's open only if the immediately following minute is active, and caps favorable improvement on a target. Both use a ten-minute deadline, conservative costs and unchanged signs. Neither observes order queues, exchange acknowledgments or exact fills. These sensitivity calculations do not reopen candidates or change account P&L. Reproduce with `python -B positioning_minute.py score`. [Scoring and capture](crypto-trader-skills/research/new-strategies/positioning_minute.py)

</details>

<details>
<summary>Did the two positive testnet blocks survive production prices?</summary>

Original file · [positioning_public_readout.md](crypto-trader-skills/research/new-strategies/positioning_public_readout.md)

**The full divergence strategy lost money after modeled costs in both periods.** The original rule and signal times were frozen before retrieving production outcomes. July's $0.04 testnet gain became a $18.92 loss on the complete production simulation. August's $5.35 gain became a $1.08 loss. These are historical, conditional four-coin baskets. [Original testnet comparison](crypto-trader-skills/research/new-strategies/round6-report.md) · [Frozen signals](crypto-trader-skills/research/new-strategies/positioning_public_registration.json)

| Metric, USD where applicable | July 16–30 | August 16–30 |
|---|---:|---:|
| Original proposals | 29 | 237 |
| Production baskets settled / entry dates | 23 / 8 | 12 / 3 |
| Winners / win rate | 2 / 8.7% | 4 / 33.3% |
| Gross | +0.6624 | +9.9663 |
| Modeled fees | 12.9834 | 7.3204 |
| Modeled execution drag | 6.6017 | 3.7222 |
| **Net** | **−18.9228** | **−1.0763** |
| Net at 1.5× costs | −28.7154 | −6.5976 |
| Maximum closed-equity drawdown | 18.9228 | 9.3381 |
| Planning vetoes / overlapping positions | 5 / 1 | 220 / 5 |
| Unresolved entries / exits | 0 / 0 | 0 / 0 |

**What changed on the same trades?** For the exact 13 July baskets settled on testnet, production prices returned **−$11.4058** versus **+$0.0410** on testnet. August's original seven returned **+$5.2278** on production versus **+$5.3483** on testnet. The additional five feasible August baskets lost **$6.3040**, changing the sign for the complete production path. Reporting only the seven originally settled baskets would conceal that loss. [All decisions and paired outcomes](crypto-trader-skills/research/new-strategies/positioning_public_results.json)

| Same proposal times, independently funded controls | July net / closes | August net / closes |
|---|---:|---:|
| Reverse each proposed direction | −18.1021 / 22 | −10.6724 / 4 |
| Always long all four assets | −17.5686 / 24 | +1.7582 / 17 |

The controls qualify for different trades as realized cash and subsequent sizing capacity diverge. Among baskets actually settled in both arms, divergence versus always-long was **−$16.9577 versus −$16.8209** over 20 July baskets, and **−$1.0763 versus +$7.0647** over 12 August baskets. The original production candidate failed the pre-existing minimum trade count, minimum dates, base and stressed profitability criteria in both blocks.

**Price and instrument coverage.** All four products supplied 4,344 of 4,344 expected production five-minute candles per period, including the two-hour planning warmup. Their contract multipliers matched the original specifications. BTCUSD's catalogued production tick is $0.50 versus the frozen testnet $0.10. The first run stopped at that check before computing P&L. A separately pinned comparison used current production ticks for rounding; both candidate net results and trade counts were identical. Every observed BTC OHLC value lay on the $0.50 grid. Historical tick rules, contemporaneous quote depth and actual fills were unavailable. [Price-grid note](crypto-trader-skills/research/new-strategies/positioning_public_tick_note.md) · [Production data and product responses](crypto-trader-skills/research/new-strategies/positioning_public_evidence.json.gz) · [Public Delta API](https://docs.delta.exchange/)

**Verification.** Run `python -B positioning_public.py` and `python -B positioning_public_verify.py` from this directory for offline reproduction. The independent check recalculates prices, stops, targets, adverse-first priority, quantities, fees, drag, net, stress and drawdown from the candle archive across 816 modeled leg observations, including the tick sensitivity. Source-signal reconstruction is available with `python -B positioning_public_register.py` when the original Binance archive is present. The candidate was selected because its testnet results were positive in these two periods. This comparison measures venue sensitivity and provides no untouched forward evidence. [Frozen protocol](crypto-trader-skills/research/new-strategies/positioning_public_protocol.md)

</details>

<details>
<summary>BTC price-grid transfer</summary>

Original file · [positioning_public_tick_note.md](crypto-trader-skills/research/new-strategies/positioning_public_tick_note.md)

The first public product-specification check stopped the program before any outcome was scored. All four contract multipliers matched. Contrary to the identical-grid assumption, BTCUSD uses $0.10 in the frozen testnet specification and $0.50 in the current public production catalogue.

Retain the $0.10 BTC tick as the primary, unchanged strategy price-path benchmark. Its protective prices may not lie on the production tick grid. Separately run the same rules with the four publicly observed production ticks for tick rounding only. Report both outcomes; do not choose the better result, change the signals, change the costs or reoptimize anything. Current production metadata is an assumption for the historical tick sensitivity. The downloaded historical candles permit checking the price granularity of observed trade OHLC values but cannot prove all earlier order-entry tick rules.

</details>

<details>
<summary>R6 London and New York demo admission handoff</summary>

Original file · [positioning_session_handoff.md](crypto-trader-skills/research/new-strategies/positioning_session_handoff.md)

**The running public observer cannot place an order.** It writes one immutable market observation per scheduled clock. The existing authenticated controller can enroll at most one cohort across all R6 windows, and only for the original `large_trader_divergence` rule. At the 04:43–04:46 UTC audit on December 3, one observer was running, both schedules and their seven source hashes matched, and neither upcoming session had a receipt. No private IOC controller was observed. The two legacy entry holds were in place, both study-specific holds were absent, and neither study showed a lifecycle or receipt database. The shared mutex file existed; only the controller's operating-system lease can establish exclusivity during an operation. These observations expire as account state changes.

##### When a clock can qualify

| December 3 session | Registered clocks (UTC) | First clock eligible by time | Eligible by time alone | Pinned schedule SHA-256 |
|---|---|---|---:|---|
| London | 07:55–09:20, every 5 min | **08:05 UTC / 13:35 IST**, epoch `1796285100` | 13/18 | `9d07c40152aff8a96b2b6e7d1732fefe1f0f4b40de5cad91a075e6618dffdb04` |
| New York | 14:25–15:50, every 5 min | **14:25 UTC / 19:55 IST**, epoch `1796307900` | 14/18 | `41abaf800216ac8dd547cfd1871d43091fcd82cc0c2f00648dccba15931a47f9` |

At :00, :50 and :55 the clock fails the funding rule. A decision expires at **slot + 60 seconds**, including acquisition of private evidence and submission. Public collection starts its lagged Binance prefetch near slot − 25 seconds and the Delta capture around slot + 2. The rule needs all four signed directions, seven original Binance feature times per coin, 24 closed Delta bars per coin with an active preceding bar, and fresh, correctly ordered books with sufficient displayed size on the selected side.

##### During an already authorized experiment

From the repository's `crypto-trader-skills/research/new-strategies` directory, set `$slot` to the UTC epoch of the **specific current receipt**. The following read-only check verifies that receipt from its registered folder, recomputes the frozen rule and reports the public input digest and file digest.

```powershell
python -B positioning_session_handoff_check.py --slot $slot
```

Only `public_signal_verified` identifies public evidence to take to private admission. Record the reported `market_input_sha256`, receipt SHA, slot and expiry. The market digest is computed over the original features, history, products and books; its value cannot be known before the observation. The private controller reloads it internally and binds it to the verified account, rule, study and slot. There is no digest override on its command line. Rule SHA is `b869ebc48f133c44e87e1d2b88ca8a8ec2d568c669374b02a0b6ad06d4e1bf3d`; account-study SHA is `6d3bb7297d93393f2b4dea30209fe85c35206f98767ada76f6cb87d1ded12e78`.

For a **read-only private preview**, the tested runtime invocation is:

```powershell
uv run --offline --no-project --with delta-exchange-mcp==0.7.2 python -B ioc_live_study.py --preview-slot $slot
```

If the original one-batch experiment is authorized at that still-current clock, the existing operator command is:

```powershell
uv run --offline --no-project --with delta-exchange-mcp==0.7.2 python -B ioc_live_study.py --arm-slot $slot
```

Arming repeats all checks. A prior preview is optional and does not reserve a cohort or extend the clock. Default arming uses current leverage. Neither a public pass nor a successful import establishes account authorization. The controller requires authenticated `india_testnet`, the cross-study mutex, no earlier unresolved or consumed cohort, linked day postings, clear orders/inventory, the original legacy holds and no study hold. It checks four distinct products, fresh private books and mark (maximum three seconds), 3 contracts each, original price caps, combined margin within 80% of available USD, at most 5× leverage, $10 per-leg planned loss and the $30 daily budget. Each subsequent entry requires verified protection of earlier filled legs. Preserve the campaign's applicable quota reserve before dispatch.

##### Missed clock or interruption

If the receipt is pending, recheck only within its original minute. For `missed_prefetch`, expired, absent signed directions, stale or inconsistent records, or private risk veto, record the outcome for that clock. Continue with the next separately registered clock if the original cohort remains unused. Preserve original receipts; a reconstructed historical signal cannot enroll. When ownership or an order acknowledgement is uncertain, reconcile the existing journal before considering any fresh entry. For an already-owned cohort use:

```powershell
uv run --offline --no-project --with delta-exchange-mcp==0.7.2 python -B ioc_live_study.py --recover
```

Recovery has authority only over the existing cohort, including owned reduce-only exits. The ten-minute deadline runs from the first confirmed fill. A lost acknowledgement, partial entry, refused order or unverified settlement must be classified from private evidence; only linked fills and wallet postings establish net P&L. A previously completed cohort consumes the allowance in later windows. A timeout, a lock file on disk or `not_verified` alone does not identify whether an order reached the venue.

**Verification.** The regular project virtual environment lacked the MCP Python client on this host. The offline pinned invocation above successfully imported the client and controller, found the version-matched server and displayed all three command modes. Forty offline fixtures passed, including both session schedules, replacement of a slot or digest, original-minute expiry, a skipped prefetch, signed mixed-direction fills, partial execution, missing acknowledgement, current-margin veto, shared locking and recovery without a duplicate cohort. No authenticated command or trading worker was started for this audit. [Public checker](crypto-trader-skills/research/new-strategies/positioning_session_handoff_check.py) · [New offline fixtures](crypto-trader-skills/research/new-strategies/positioning_session_handoff_fixtures.py) · [Existing controller](crypto-trader-skills/research/new-strategies/ioc_live_study.py) · [Original study terms](crypto-trader-skills/research/new-strategies/round6-execution-study.md)

</details>

<details>
<summary>R6 positioning and the pre-entry volatility filter</summary>

Original file · [positioning_vol_readout.md](crypto-trader-skills/research/new-strategies/positioning_vol_readout.md)

**Keep the existing R6 rule.** The filter accepted 262 of 266 original signals (98.5%). It removed four clocks, changed one production settlement, and left the testnet settlements unchanged. Production lost money in both periods. Neither selected period met the original minimum of 30 closed baskets over 10 trading dates on either venue.

#### Independent running accounts

The filter selected 27 of 29 July signals and 235 of 237 August signals. All 266 had complete qualifying production volume histories for measuring the pre-entry feature. Of those clocks, 181 fell outside the :05, :20 and :35 minute schedule used by the earlier standalone volatility study. Each account below started with $136.80 and three contracts on each of BTC, ETH, SOL and XRP.

| Venue and 2026 UTC dates | Filtered wins / closes | Trading dates | Original net USD | Filtered gross USD | Fees + drag USD | Filtered net USD | Filtered stress net USD | Closed-basket drawdown USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Production, July 16–30 | 2 / 23 | 8 | −18.92 | +0.29 | 12.99 + 6.60 | −19.30 | −29.09 | 19.30 |
| Production, Aug 16–30 | 4 / 12 | 3 | −1.08 | +9.97 | 7.32 + 3.72 | −1.08 | −6.60 | 9.34 |
| Testnet, July 16–30 | 4 / 13 | 6 | +0.04 | +11.20 | 7.40 + 3.76 | +0.04 | −5.54 | 6.86 |
| Testnet, Aug 16–30 | 3 / 7 | 2 | +5.35 | +11.82 | 4.29 + 2.18 | +5.35 | +2.11 | 2.49 |

Both testnet paths suspended at their first unpriceable admitted exit in each period. The testnet dollar figures and drawdowns describe the settled portions only. Terminal net P&L is unknown. In filtered July testnet six other entries were unobservable. On production, the complete filtered July and August terminal P&Ls were −$19.30 and −$1.08. Model prices use the original R6 five-minute traded-candle bracket assumptions and positive volume, which do not establish actual fills or displayed three-lot depth.

#### What the filter changed

On production in July, 22 common settlements earned an identical −$17.93 in both accounts. Removing two signal times changed subsequent availability: an original-only basket lost $1.00 while a filtered-only basket lost $1.37. The filtered account finished $0.38 worse. August production and both testnet blocks had exactly the same settled clocks and results before and after filtering.

On matched July and August production settlements, buying all four coins did better than filtered R6 (July −$13.24 against −$17.33 across 20 clocks, August +$7.06 against −$1.08 across 12). Reversing R6 did better in July (−$17.42 against −$18.29 across 21) and worse in August (−$10.67 against +$7.07 on only four common clocks). The matched samples differ because each control has its own running cash, margin and exposure.

#### Evidence

The [protocol](crypto-trader-skills/research/new-strategies/positioning_vol_protocol.md) was frozen before combining the two published historical studies. Inputs were the [266 original clocks and directions](crypto-trader-skills/research/new-strategies/positioning_public_registration.json), [native testnet candles](crypto-trader-skills/research/new-strategies/round6-delta.json.gz), [public production candles](crypto-trader-skills/research/new-strategies/positioning_public_evidence.json.gz), and the [prior volatility gate](crypto-trader-skills/research/new-strategies/vol_budget_protocol.md). Every feature uses only 13 consecutive fully elapsed production five-minute intervals ending at the decision time. Historical exchange publication latency is unknown. Both venues use the original R6 product and tick convention for comparison with the published baseline, including the separately documented [BTC tick difference](crypto-trader-skills/research/new-strategies/positioning_public_tick_note.md).

The [replay](crypto-trader-skills/research/new-strategies/positioning_vol.py) reproduced the original published production events and testnet settlements and metrics before comparison. The [independent audit](crypto-trader-skills/research/new-strategies/positioning_vol_verify.py) reconstructed all 266 gate decisions, 16 model account paths and 844 leg outcomes or missing outcomes, including cash, fees, stress costs, drawdown, suspension and matched controls. The [compressed results](crypto-trader-skills/research/new-strategies/positioning_vol_results.json.gz) have SHA-256 `24183a1e805420e2f22c43a74926827c881f3096eb2886d555f4b6a0a5c02c34`. Both scripts run offline using the existing published inputs.

</details>

<details>
<summary>Which December 3 results warrant an account comparison?</summary>

Original file · [promotion_review.md](crypto-trader-skills/research/new-strategies/promotion_review.md)

**Zero newly tested strategies warrant a demo comparison.** Large-trader divergence retains the previously authorized single account cohort across its registered windows. Its completed 02:15–03:40 UTC window had 18 decisions, zero divergence signals and zero filled baskets. The additional London and New York observation schedules share that same cohort. The strongest new research lead is to test whether rechecking forecast profit at the observed entry price helps a separate strategy avoid losing trades. [Account checkpoint](crypto-trader-skills/research/new-strategies/admission_window3_checkpoint.json) · [Cohort scope](crypto-trader-skills/research/new-strategies/positioning_session_protocol.md) · [Entry-price transfer](crypto-trader-skills/research/new-strategies/repricing_transfer_results.json)

#### Candidate decisions

Wins below mean outcomes strictly positive after the study's stated costs. A mark endpoint uses the change in the reference price. A priced basket uses the study's recorded public prices and execution model. A receipt, quote, rejected opportunity or signal is never a settled trade. Rows can cover the same date, strategy or position; their counts cannot be added to produce a campaign win rate.

| Family | What won, out of what? | Repeatability and advancement decision |
|---|---|---|
| Large-trader divergence | Minute baskets won 4/10 using trade triggers and 2/9 using mark triggers. Across the eight baskets common to all models, net was negative in all three. | One vetoed signal in the 18-clock public window, then zero signals in the 18-clock account-eligible window. Keep only the inherited single-cohort authorization. [Minute results](crypto-trader-skills/research/new-strategies/positioning_minute_results.json) · [Public window](crypto-trader-skills/research/new-strategies/resumed_forward_final.json) · [Account window](crypto-trader-skills/research/new-strategies/admission_window3_checkpoint.json) |
| Other positioning rules | Position build won 0/8 in both minute models. Deleveraging reversal won 2/3 in each, with negative combined P&L in both. | Both rules had zero signals across the same two forward windows. No expansion to either rule. [Minute results](crypto-trader-skills/research/new-strategies/positioning_minute_results.json) · [Public](crypto-trader-skills/research/new-strategies/resumed_forward_final.json) · [Account](crypto-trader-skills/research/new-strategies/admission_window3_checkpoint.json) |
| Transaction-price recheck and early basket exit | The recheck's underlying strategy won 5/14 and 4/13 independent baskets across two blocks, losing $33.42 in total. An early-exit amendment won 4/20 matched baskets, as did the existing exit. | The entry veto removed six priced losses across both blocks. Early exits worsened matched net from −$34.71 to −$37.10. Carry the entry veto forward as an isolated research comparison. [Entry results](crypto-trader-skills/research/new-strategies/account_edge_history.json) · [Exit results](crypto-trader-skills/research/new-strategies/basket_lock_results.json) |
| Trade/mark residual | Both five-minute wins came on one March day, 2/2 known settled baskets. Rechecking the four original attempts on minute prices found 0/1 fully priced under each trigger. Among 95 risk-eligible signals the direction beat costs on 23 mark endpoints versus 26 always long. | Sparse entries and exits prevent account settlement, and the finer result reverses the only observable win. Keep the original forward observation separate from the entry-veto experiment below. [March results](crypto-trader-skills/research/new-strategies/residual_newdays_results.json) · [Minute checks](crypto-trader-skills/research/new-strategies/residual_minute_results.json) · [Matched directions](crypto-trader-skills/research/new-strategies/residual_ceiling_results.json) |
| Individual mark lead | On the same 26 individual coin signals, trade triggers won 11/26 and mark triggers 7/26. Removing one BTC observation left mark triggers at 6/25 and −$62.44. | The extreme $145,000 BTC deadline print supplied $191.40 modeled net, without verified three-contract depth at that price. Individual signals cannot establish basket returns. [Per-signal results](crypto-trader-skills/research/new-strategies/marklead_liquidity_results.json) |
| External order-flow absorption and volatility-band transfer | Absorption won 0/2 priced baskets in the first block with none priceable in the second. The band transfer won 0/1 in each block. | Both abstained at the 03:20 prospective clock. A thin ETH deadline complicates one transferred basket. Neither earned a demo comparison. [Absorption](crypto-trader-skills/research/new-strategies/crosslead_v2_results.json) · [Forward](crypto-trader-skills/research/new-strategies/crosslead_v2_first_prediction.json) · [Bands](crypto-trader-skills/research/new-strategies/family_transfer_history.json) · [Forward](crypto-trader-skills/research/new-strategies/family_transfer_forward_results.json) · [ETH print](crypto-trader-skills/research/new-strategies/family_transfer_exit_audit.json) |
| Historical-day analogue and UTC recurrence | The day analogue admitted zero baskets. Ignoring its cost test, 164/1,712 mark forecasts won versus 217/1,712 for always long. UTC recurrence won 0/16 priced baskets, with three further unresolved exits. | The analogue underperformed on win count in both blocks. UTC recurrence failed all three later comparison blocks. Keep both out. [Analogue](crypto-trader-skills/research/new-strategies/day_analogue_results.json) · [Recurrence](crypto-trader-skills/research/new-strategies/next_regime_results.json) |
| Directions inferred from demo losses | 1/1 positive subsequent mark endpoints, earning $1.45 versus $1.71 for always long on the same prices. | One signal across 936 scheduled clocks and zero in the second period. The original 209 actual trades won 49/209; even waiving every paid closing charge gives only 68/209 and −$13.00. Neither result qualifies the new directions. [Chronological test](crypto-trader-skills/research/new-strategies/ledger_hypothesis_results.json) · [Actual fee evidence](crypto-trader-skills/research/new-strategies/external_fee_effect_summary.json) |
| Funding reversal | 1/22 positive mark endpoints across two periods, 1/17 then 0/5. Zero entries on 90 scheduled clocks, so basket win rate is undefined. | Six margin vetoes and 16 inactive prior minutes. No admission or directional support for a demo test. [Funding results](crypto-trader-skills/research/new-strategies/funding_release_results.json) |
| Passive quotes, depth ranking and symbol rotation | One of 60 individual quote windows had three contracts trade through the price. Zero of two four-coin placements had four confirmations. The depth-rank rule admitted zero of two decisions and DOGE rotation admitted zero of 18 clocks. | These are liquidity and direction observations. None has a basket win-rate denominator. Subsequent book-replenishment observations are a separate registered study. [Passive](crypto-trader-skills/research/new-strategies/passive_terminal_results.json) · [Depth ranking](crypto-trader-skills/research/new-strategies/microrep_final.json) · [Rotation](crypto-trader-skills/research/new-strategies/rotation_five_results.json) · [Replenishment registration](crypto-trader-skills/research/new-strategies/depth_replenishment_protocol.md) |

#### Why test the entry veto again?

The original transaction-price study flagged six losing counterfactuals and motivated the transfer. The transfer froze a price recheck on 140 previously studied March residual signals. An entry price classified 46 proposals into 24 retained and 22 rejected. The other 94 had no classifiable entry. The following comparison recomputes outcomes from individual event records before portfolio admission. [Frozen comparison](crypto-trader-skills/research/new-strategies/repricing_transfer_protocol.md) · [Event records](crypto-trader-skills/research/new-strategies/repricing_transfer_results.json)

| March USD basket replay | Retained wins / priced | Retained net | Rejected wins / priced | Rejected net |
|---|---:|---:|---:|---:|
| March 16–23 | 3/4 | +$6.31 | 0/5 | −$29.60 |
| March 24–31 | 1/1 | +$4.03 | 0/3 | −$16.64 |
| Combined | 4/5 | +$10.33 | 0/8 | −$46.23 |

Only two UTC dates had a priced outcome on both sides of that comparison. Nineteen retained and fourteen rejected proposals lacked a priced exit. If every unpriced outcome on each side were allowed to be a win or loss, the retained win share across its 24 proposals could span **16.7–95.8%** and the rejected share across its 22 proposals **0–63.6%**. These are mathematical bounds, not estimated probabilities. Comparing 80% against 0% on the priced subset alone would omit this uncertainty. Of the standalone planner-admitted retained proposals, only one settled. It made $4.03 versus $4.30 always long. The two sequential account simulations both suspended on the same unknown exit and settled zero baskets. [Per-proposal data](crypto-trader-skills/research/new-strategies/repricing_transfer_results.json) · [Reproduce the bounds](crypto-trader-skills/research/new-strategies/promotion_review_check.py)

**Research decision.** Preserve the same directions, quantity, clocks, hurdle and costs. On a prospectively frozen, independently collected group of signals, compare accepting all eligible proposals with applying only the price recheck. Record the three-contract executable entry and deadline on both sides, along with every missing receipt and risk veto. The existing source dates informed this comparison; repeating them cannot establish a new profitable strategy. Neither the lead nor the comparison increases account order authorization.

</details>

<details>
<summary>Identifiable after-cost opportunity near the public test clocks</summary>

Original file · [quote_opportunity_readout.md](crypto-trader-skills/research/new-strategies/quote_opportunity_readout.md)

For each recording this study checks 16 adjacent one-second choices with roughly the same ten-minute holding period. Each clock needs all four eligible quotes at the decision, at the attempt a second later and at the exit 600 seconds after the attempt. A positive hindsight bound means some combination of directions could have been positive at those displayed prices. It measures available movement and spread, conditional on risk and visible size. Its direction is learned from the future.

| Recording (UTC) | Decision book usable | All three stages usable and some direction passed risk | Any direction profitable at base expenses | Any direction profitable under stress | Causal candidates with priced endpoints |
| --- | ---: | ---: | ---: | ---: | ---: |
| 05:35 development | 5/16 | 2/16 | 2/2 priced | 1/2 priced | 0 |

At seconds +27 and +37, all-short was the highest modeled basket. Its base net reached $1.10670 and at most $0.06241. Both comparable all-long baskets lost, at $2.75729 and $1.71809. At the prespecified stressed expense the second all-short basket became negative. Eleven of the other 14 clocks failed at decision and three failed one second later at the attempted entry. The queue pattern supplied no prospectively measurable four-leg direction at any of the 16 seconds. This was a single development interval, with no private fills or verified account profit. [Frozen grid](crypto-trader-skills/research/new-strategies/quote_opportunity_protocol.md) · [All directions and vetoes](crypto-trader-skills/research/new-strategies/quote_opportunity_1796276100_results.json) · [Independent reconstruction](crypto-trader-skills/research/new-strategies/quote_opportunity_checks.py)

#### Completed recordings

Each row has 16 overlapping horizons. The two hindsight columns divide by the number with a fully priced, risk-admissible path. A zero denominator means no priceable observation.

| Recording | Decision books eligible | Complete priced path | Any positive direction at base costs | Any positive direction at stress | Highest optimistic base net USD | Priced causal signals |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [05:35 development](crypto-trader-skills/research/new-strategies/quote_opportunity_1796276100_results.json) | 5/16 | 2/16 | 2/2 | 1/2 | +1.10670 | 0 |
| [06:05 forward](crypto-trader-skills/research/new-strategies/quote_opportunity_1796277900_results.json) | 4/16 | 2/16 | 2/2 | 2/2 | +3.04002 | 0 |

</details>

<details>
<summary>Independent check of three ten-minute market-order windows</summary>

Original file · [quote_path_independent_readout.md](crypto-trader-skills/research/new-strategies/quote_path_independent_readout.md)

Two entry books passed the relative timing test, at 03:15 and 03:45 UTC on December 3. Both could support all 16 proposed three-contract direction combinations under the modeled risk and margin budget. Even a hindsight choice of the best direction for each leg and the best observed common exit second produced a loss in both windows. The 03:30 entry was unavailable. Under the strict local-clock interpretation, none of the three entries and none of the 1,800 four-coin exit seconds passed. [Full independent results](crypto-trader-skills/research/new-strategies/quote_path_independent_results.json)

| UTC entry | Valid relative exit seconds / 600 | Best net at any observed second | Best net with 1.5× costs | Best net at 600 seconds | Best deadline with 1.5× costs |
|---|---:|---:|---:|---:|---:|
| 03:15 | 285 | −$0.187334 at 450 s | −$0.584750 at 450 s | −$0.657912 | −$1.055118 |
| 03:30 | 269 | Entry unavailable | — | Entry unavailable | — |
| 03:45 | 255 | −$0.029089 at 451 s | −$0.426884 at 451 s | −$0.499040 | −$0.896310 |

The 03:30 BTC and XRP snapshots were respectively 3.956 and 4.247 seconds old when the exchange published them, exceeding the 3-second bound. Across the twelve entry legs the exchange publication timestamps led local receipt by approximately 87–117 milliseconds. This explains the entry failure under strict time ordering. It cannot identify the true physical clock offset.

For the two usable relative entries, the four first post-boundary receipts spanned 230 ms and 98 ms. The largest spans among complete exit buckets were 307, 501 and 419 ms respectively. No selected book was replaced by another recorded native snapshot before its bucket's final selected receipt. In 9, 6 and 1 of the valid relative exit seconds, at least one selected exchange update was over 3 seconds old by the final local receipt. Each second is a modeled, asynchronous public-book observation. Missing seconds and unobserved fills remain unknown. The retrospective sign and exit choices provide no trading policy. [Preregistered diagnostic scope](crypto-trader-skills/research/new-strategies/quote_path_protocol.md)

Across fixed directions, peak-to-trough decline on observable net liquidation values ranged from $0.94125 to $1.51933 at 03:15 and $0.94622 to $1.68059 at 03:45, including zero initial P&L in each path. These are sparse marking sensitivities; they cannot establish continuous drawdown or account P&L.

The independent checker validates source registration/terminal events and sequence, selects the first native book strictly after each boundary by binary search, checks levels and sizes, recomputes the risk reserve, constructs all fixed-direction outcomes and independently maximizes each leg at every valid second. It matched all 7,212 selected symbol receipts and every configuration's extrema, deadline, cost stress and next-second profit counts against the primary result. [Independent checker](crypto-trader-skills/research/new-strategies/quote_path_independent.py) · [Primary result](crypto-trader-skills/research/new-strategies/quote_path_results.json)

</details>

<details>
<summary>Did a better exit time offer a profitable four-coin basket on the live tape?</summary>

Original file · [quote_path_readout.md](crypto-trader-skills/research/new-strategies/quote_path_readout.md)

Of three registered entry times, two showed enough timely depth for three contracts on every coin under the feed-relative clock test. Across those two entries there were 540 complete whole-second exit snapshots. Even with hindsight, none of the 16 possible direction combinations could cover the quoted spread, fees and assumed execution costs at any observable exit second. This result holds on these recorded samples. Prices at missing seconds, prices between samples and actual fills remain unknown. [Rules frozen before the third outcome finished](crypto-trader-skills/research/new-strategies/quote_path_protocol.md) · [All 16 directions](crypto-trader-skills/research/new-strategies/quote_path_results.json)

| Entry UTC, December 3 | Available exit seconds / 600 | Entry depth for four coins | Best modeled net at any observable exit | Best modeled net at 10 minutes |
|---|---:|---|---:|---:|
| 03:15 |285|Yes|−$0.1873|−$0.6579|
| 03:30 |269|Incomplete|Unknown|Unknown|
| 03:45 |255|Yes|−$0.0291|−$0.4990|

At 1.5 times modeled fees and execution drag, the best cases were −$0.5848 and −$0.4269 respectively. All 16 directions at both measurable entries met the fixed modeled margin and planned-risk check. These are public book sensitivities. Each leg uses its first receipt in the one-second window; prices can change between legs. A second check requiring exchange publication no later than local receipt had zero usable four-coin entries and no measured P&L. The scorer also verified the maximum across all 16 combinations independently by calculating the best attainable side for each individual leg. [Source-checked quote data](crypto-trader-skills/research/new-strategies/quote_path_inputs.json.gz) · [Scoring and risk checks](crypto-trader-skills/research/new-strategies/quote_path.py)

The original depth-replenishment signal returned no proposal on all three clocks. Its finite native tape ended on its registered deadline at 03:55:04 UTC with 22,036 records. The two eligible research entries in the table are hypothetical controls. There were no private orders or realized results in this study. [Original decision results](crypto-trader-skills/research/new-strategies/depth_replenishment_final_results.json)

</details>

<details>
<summary>Could a short wait yield a tradable four-coin basket?</summary>

Original file · [quote_queue_readout.md](crypto-trader-skills/research/new-strategies/quote_queue_readout.md)

In the December 3 05:35 UTC development recording the fixed four-coin quote failed on ETH. Waiting for the **first** second with four acceptable quotes found all four at 05:35:32. One second later the attempted marketable entry no longer had four eligible books. The four quotes at the exact 05:45:33 deadline were eligible. The persistent imbalance signal also lacked a usable prior four-coin snapshot. No executable quote pair, fees-adjusted P&L or order resulted. The selection at :32 used only data available by then. For this recording the originally registered :30 failure was already known when designing this queue.

On December 3 the two new decision slots were registered at 06:05 and 06:20 UTC before capture. Each uses at most eleven one-second checks at +30 to +40 seconds, allowing one attempt at the second after the first acceptable decision. Hence the direction signal and the attempt at a price can fail separately. The original risk limits and three-second freshness threshold apply to every possible book consistent with the pre-decision clock readings. The fixed-clock comparison, including the 05:35 original, remains intact. A displayed price can disappear before a marketable order reaches the exchange.

The independent verifier rebuilt the timing interval from wire replies, selected all feasible snapshots, verified their depth and timestamps, recalculated direction and classified each endpoint. The public top-of-book feed reports best bid and ask. The exchange documents that unchanged quotes can have a five-second publication interval, which matters under the campaign's three-second threshold. [Delta feed specification](https://docs.delta.exchange/#ob_l1) · [Registered rule](crypto-trader-skills/research/new-strategies/quote_queue_protocol.md) · [Development result](crypto-trader-skills/research/new-strategies/quote_queue_1796276100_results.json) · [Independent verification](crypto-trader-skills/research/new-strategies/quote_queue_checks.py)

#### Completed registered observations

| UTC clock | First eligible decision (seconds after slot) | Causal direction BTC/ETH/SOL/XRP | Attempt priced | Deadline priced | Candidate net USD | All-long control net USD |
| --- | ---: | --- | --- | --- | ---: | ---: |
| [05:35 development](crypto-trader-skills/research/new-strategies/quote_queue_1796276100_results.json) | 32 | No signal | No | Yes | Unavailable | Unavailable |
| [06:05 forward](crypto-trader-skills/research/new-strategies/quote_queue_1796277900_results.json) | 37 | No signal | Yes | Yes | Unavailable | -3.97736 |

</details>

<details>
<summary>How often did the registered London and New York windows produce an R6 signal?</summary>

Original file · [r6_clock_history_readout.md](crypto-trader-skills/research/new-strategies/r6_clock_history_readout.md)

**New York produced at least one reconstructed signal on 11 of 14 dates (78.6%). London did so on 4 of 14 (28.6%).** Across all 504 scheduled clocks, 62 passed the original historical decision gates. Twelve of the 14 dates had at least one signal. London was first on four, New York on eight, and neither signalled on two. Three dates had signals in both windows.

These are observed frequencies in fourteen previously used calendar days. They measure neither the probability of filling a demo order nor the next session’s win rate. The secondary minute model could fully price only 14 of 62 hypothetical baskets. Four were profitable; the priced subset lost $12.42 after fees and modeled execution drag, with nine other admitted exits unobservable. Some hypothetical holdings overlap.

#### Registered clock coverage

The London window ran 07:55–09:20 UTC every day. New York ran 14:25–15:50 UTC. Each had 18 decisions per date. The funding rule excluded the top of an hour and positions whose ten-minute hold could reach the next hour. No scheduled five-minute Binance feature or Delta history window was missing after the explicitly labeled December 2 source fallback.

| Session and dates | Scheduled clocks | Funding excluded | Inactive prior Delta candle | R6 abstentions | Signals | Sessions with ≥1 signal |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| London, all dates | 252 | 70 | 11 | 157 | 14 | 4 / 14 |
| New York, all dates | 252 | 56 | 5 | 143 | 48 | 11 / 14 |
| London, weekdays | 180 | 50 | 9 | 118 | 3 | 2 / 10 |
| New York, weekdays | 180 | 40 | 2 | 91 | 47 | 10 / 10 |
| London, weekends | 72 | 20 | 2 | 39 | 11 | 2 / 4 |
| New York, weekends | 72 | 16 | 3 | 52 | 1 | 1 / 4 |

On weekdays, the first window to signal was London twice and New York eight times. On weekends, London was first twice, while both remaining weekend dates had no signal. The windows share market conditions and nearby clocks can repeat the same positioning change. Treat the 62 signals as clustered observations.

| UTC date, 2026 | London count | First London UTC | New York count | First New York UTC |
| --- | ---: | --- | ---: | --- |
| Nov 19 | 0 | — | 5 | 15:15 |
| Nov 20 | 0 | — | 9 | 15:05 |
| Nov 21, Sat | 7 | 08:10 | 1 | 15:40 |
| Nov 22, Sun | 4 | 08:30 | 0 | — |
| Nov 23 | 0 | — | 5 | 15:10 |
| Nov 24 | 2 | 09:05 | 4 | 15:25 |
| Nov 25 | 0 | — | 10 | 14:25 |
| Nov 26 | 0 | — | 5 | 15:10 |
| Nov 27 | 1 | 08:10 | 1 | 15:45 |
| Nov 28, Sat | 0 | — | 0 | — |
| Nov 29, Sun | 0 | — | 0 | — |
| Nov 30 | 0 | — | 2 | 15:25 |
| Dec 1 | 0 | — | 4 | 15:10 |
| Dec 2 | 0 | — | 2 | 15:15 |

#### Native testnet minute replay

Each signal received the same $136.80 starting cash, no prior exposure, and three contracts on each of BTC, ETH, SOL and XRP. This standalone comparison keeps all signals, including those too close to carry consecutive ten-minute positions in one account. The archived five-minute signal could be observable while the one-minute entry or exit lacked activity. Fees here are 5.9 bp per side plus 3 bp execution allowance. Stressed costs multiply both by 1.5.

| Session | Signals | Inactive prior minute | Insufficient entry volume | Admitted, unknown exit | Wins / priced baskets | Gross USD | Fees USD | Drag USD | Known net USD | Stress net USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| London | 14 | 6 | 4 | 1 | 1 / 3 | +1.11 | 1.55 | 0.79 | −1.23 | −2.40 |
| New York | 48 | 20 | 9 | 8 | 3 / 11 | −2.55 | 5.72 | 2.91 | −11.19 | −15.50 |

The count of fully priced outcomes is a property of historical candles, not a fill rate. Aggregate trade volume can arrive after the modeled opening price. The archive contains no contemporaneous four-coin order book, account cash, local receipt timestamps, or revision history establishing what could have traded.

#### Sources and reproduction

The [protocol](crypto-trader-skills/research/new-strategies/r6_clock_history_protocol.md) fixes the dates, both sessions, ten-minute holding horizon and seven-observation Binance lag. The [calendar](crypto-trader-skills/research/new-strategies/positioning_session_protocol.md) and [divergence rule](crypto-trader-skills/research/new-strategies/round6_rules.py) retain their original versions. Binance supplied 104 verified daily ZIPs for Nov 19–Dec 1 (two archive types, four symbols, thirteen dates). The eight Dec 2 ZIP endpoints lacked published archives at capture time. All four symbols were reconstructed for that date using 32 original-definition public five-minute REST requests across both sessions. These responses can use different ratio precision than the daily archives. Excluding this fallback date leaves London at 4/13 and New York at 10/13. Native Delta coverage was obtained with 56 five-minute public response pages plus 96 one-minute traded/mark pages for the signalled dates.

The [portable inputs](crypto-trader-skills/research/new-strategies/r6_clock_history_inputs.json.gz) contain the exact lagged feature rows, trimmed candle paths, source hashes and query identities. SHA-256 is `85bd0c9c824c80bc32a96f6e797de049382e29875ec0fc97a288d448531cba6e`. Run `python -B r6_clock_history.py` to reconstruct and verify the [per-date results](crypto-trader-skills/research/new-strategies/r6_clock_history_results.json). The [independent checks](crypto-trader-skills/research/new-strategies/r6_clock_history_checks.py) cover source, decision and economic reconstruction. No authenticated account action or live schedule change occurred.

</details>

<details>
<summary>How much could R6 actually pay per side?</summary>

Original file · [r6_cost_hurdle_readout.md](crypto-trader-skills/research/new-strategies/r6_cost_hurdle_readout.md)

At the original 62 production-model basket prices, R6 earned **$8.1141 before charges on $55,050.5235 of entry-plus-exit turnover**. Total net would have broken even at **1.4739 basis points per side**. A strict majority means at least 32 winners; this needed costs below **0.5751 bp**. The median basket's break-even rate was 1.2795 bp. With even-sized groups, the midpoint median can be higher than the cost at which a majority wins.

At 8.9 bp, 21 of 62 won and the model lost $40.8809. Merely reaching zero net at that cost would require an extra $40.8809 of signed gross P&L, or 7.4261 bp of aggregate turnover. If each basket gained the same additional return proportional to its own turnover, an improvement strictly greater than 8.3249 bp would be required for a majority. The workbook and table round these cutoffs to four decimal places. The unrounded boundary is in the [results](crypto-trader-skills/research/new-strategies/r6_cost_hurdle_results.json).

#### Cost thresholds by cohort

| Completed model baskets | Count | Aggregate break-even (bp) | Median (bp) | Cost for majority must be below (bp) | Extra to break even at 8.9 (bp) | Uniform extra for majority must exceed (bp) |
|---|---:|---:|---:|---:|---:|---:|
| Production, 62 independent opportunities | 62 | 1.4739 | 1.2795 | 0.5751 | 7.4261 | 8.3249 |
| Production, 37 running-account closes | 37 | 1.8538 | 1.9839 | 1.9839 | 7.0462 | 6.9161 |
| Production, paired demo dates | 14 | -0.3538 | -0.2059 | -0.9869 | 9.2538 | 9.8869 |
| Demo, paired dates | 14 | -1.1693 | -1.2605 | -1.9812 | 10.0693 | 10.8812 |
| Production, London | 14 | 6.3109 | 5.4806 | 3.6534 | 2.5891 | 5.2466 |
| Production, New York | 48 | 0.0954 | 0.0577 | -0.1613 | 8.8046 | 9.0613 |
| Historical July production account | 23 | 0.3010 | -0.0382 | -0.0382 | 8.5990 | 8.9382 |
| Historical August production account | 12 | 8.0325 | 1.3353 | 1.2022 | 0.8675 | 7.6978 |

For each leg, turnover equals three times the venue contract multiplier times the sum of its entry and exit prices. Signed gross is quantity times direction times the price change. Each basket's break-even rate is its gross divided by its turnover times 10,000. The pooled threshold uses sums before dividing. For a strict majority, sort individual rates in descending order and take the rate at position floor(N/2)+1. Charging exactly that rate leaves the marginal basket at zero. A negative threshold requires a subsidy for the applicable objective at those prices.

#### Fixed-price sensitivity

Each cell gives **net winners / total modeled net USD** at the column cost. The number of completed baskets appears in the first column.

| Completed cohort (count) | 0 bp | 2.36 bp | 4.13 bp | 5.9 bp | 8.9 bp |
|---|---:|---:|---:|---:|---:|
| Production, 62 independent opportunities (62) | 33 / 8.1141 | 28 / -4.8778 | 27 / -14.6218 | 25 / -24.3657 | 21 / -40.8809 |
| Production, 37 running-account closes (37) | 21 / 6.0933 | 17 / -1.6640 | 17 / -7.4819 | 16 / -13.2999 | 13 / -23.1609 |
| Production, paired demo dates (14) | 7 / -0.4344 | 6 / -3.3319 | 6 / -5.5050 | 5 / -7.6782 | 5 / -11.3615 |
| Demo, paired dates (14) | 6 / -1.4418 | 5 / -4.3518 | 5 / -6.5343 | 5 / -8.7168 | 4 / -12.4159 |
| Production, London (14) | 9 / 7.7052 | 8 / 4.8238 | 7 / 2.6627 | 7 / 0.5017 | 6 / -3.1611 |
| Production, New York (48) | 24 / 0.4089 | 20 / -9.7016 | 20 / -17.2845 | 18 / -24.8674 | 15 / -37.7197 |
| Historical July production account (23) | 11 / 0.6624 | 8 / -4.5310 | 6 / -8.4260 | 5 / -12.3210 | 2 / -18.9228 |
| Historical August production account (12) | 8 / 9.9663 | 4 / 7.0382 | 4 / 4.8420 | 4 / 2.6459 | 4 / -1.0763 |

The 37 production account closes overlap the 62 standalone offers. The other signals were 20 overlaps and five planning vetoes in the original chronological model. London and New York partition the 62. The separate 14-clock paired comparison uses only clocks with completed baskets on both venues; nine further modeled demo admissions lacked exit prices. The earlier July/August rows use the original production-tick chronological cohorts and their own different dates. They provide a timing comparison, not additional independent validation of the 62 signals. [Production session study](crypto-trader-skills/research/new-strategies/r6_session_transport_readout.md) · [Earlier production comparison](crypto-trader-skills/research/new-strategies/positioning_public_results.json)

Only the London subset covered a hypothetical 5.9 bp rate among the two sessions (7/14 winners, +$0.5017). In August the aggregate could pay 8.0325 bp while a majority required below 1.2022 bp. In both cases dollar gains could be concentrated in a minority of baskets. The five cost levels are arithmetic sensitivities using identical decisions, fill assumptions and quantities. No rerouting, repricing, queue priority, realized rebate or maker fill is established. The independent checker reconstructed turnover separately from recorded fees and execution drag, used rational order statistics, and verified 40 scenario rows across eight overlapping cohorts. [Reconstruction](crypto-trader-skills/research/new-strategies/r6_cost_hurdle.py) · [Independent checker](crypto-trader-skills/research/new-strategies/r6_cost_hurdle_checks.py)

</details>

<details>
<summary>An earlier portfolio exit increased the win count and the loss</summary>

Original file · [r6_exit_lock_readout.md](crypto-trader-skills/research/new-strategies/r6_exit_lock_readout.md)

Applying the existing delayed profit-taking rule to exactly the same 62 R6 production entries increased the number of winners from **21 to 24** (33.9% to 38.7%). Net P&L fell from **−$40.88 to −$42.11**. Nine exits improved and seven worsened. Three losing baskets became winners, but the total gain from the improvements was smaller than the dollars lost on the worsened exits. The models used a completed mark candle to generate the exit decision and an additional full minute before execution. Actual fills remain unobserved. [Frozen transfer](crypto-trader-skills/research/new-strategies/r6_exit_lock_protocol.md) · [Per-offer prices, timing and results](crypto-trader-skills/research/new-strategies/r6_exit_lock_results.json.gz)

| Production chronological comparison | Original | Earlier exit |
|---|---:|---:|
| Closed baskets | 37 | 38 |
| Winners | 13 | 16 |
| Net after both fees and execution allowance | −$23.16 | −$24.19 |
| Net at 1.5× modeled costs | −$37.79 | −$39.21 |
| Maximum closed-equity drawdown | $23.84 | $24.19 |

On the first seven dates the earlier exit lost $40.20 over 47 standalone baskets versus the original $38.92 loss. On the next seven dates it lost $1.91 over 15 versus $1.96 for the original. The early close triggered and executed 16 times on production. On native testnet it triggered six times, but only three of the early exits had sufficient volume. Both policies had 14 known outcomes and nine unresolved exits; only 12 completed on the same clocks. On those 12 each won three, and early closing lost $13.90 versus $12.73. The apparently smaller loss across all 14 known outcomes compares different samples.

**Decision.** Keep the original demo pilot unchanged. Increasing the fraction of winning baskets did not establish a positive expectancy. [Implementation](crypto-trader-skills/research/new-strategies/r6_exit_lock.py) · [Independent mark/price and chronology checks](crypto-trader-skills/research/new-strategies/r6_exit_lock_checks.py)

</details>

<details>
<summary>Can the nine missing R6 basket exits be recovered?</summary>

Original file · [r6_exit_trace_readout.md](crypto-trader-skills/research/new-strategies/r6_exit_trace_readout.md)

**No additional basket could be priced.** On the original 62 fixed offers, 14 stand-alone four-leg baskets still have a modeled net result. Four of those 14 were winners, and their combined result was −$12.415891422. Nine other baskets lack one or two exits. The known components of an incomplete basket cannot be added to those 14 as though the basket had closed.

#### Exact deadlines on Delta India testnet

The 10 missing legs are all ten-minute timeout exits. There were three contracts per leg. The table gives USD after modeled fees and execution costs on the 26 legs with prices. Each last-column figure is an algebraic bound conditional on the unresolved contracts all closing at some nonnegative price at that time. Numbers in the last column are rounded **outward** to cents. Every interval permits both a positive and a negative outcome.

| November 2026 date | Entry UTC | Exit due UTC | Missing three-contract legs | Known leg net, USD | Conditional basket bound, USD |
|---|---|---|---|---:|---:|
| 19 | 15:15 | 15:25 | SOL long, XRP long | −1.1306 | ≥ −231.78 |
| 20 | 15:15 | 15:25 | XRP short | +5.8274 | ≤ +8.61 |
| 20 | 15:30 | 15:40 | XRP short | −0.9160 | ≤ +1.83 |
| 20 | 15:45 | 15:55 | XRP short | −0.2228 | ≤ +2.51 |
| 22 | 08:45 | 08:55 | SOL short | −0.3120 | ≤ +211.53 |
| 24 | 15:25 | 15:35 | XRP short | −2.0385 | ≤ +0.70 |
| 24 | 15:30 | 15:40 | SOL short | −0.4675 | ≤ +207.35 |
| 24 | 15:45 | 15:55 | XRP long | −0.4292 | ≥ −3.18 |
| 26 | 15:40 | 15:50 | XRP long | +0.0876 | ≥ −2.75 |

#### What the market records establish

- **One-minute trade data.** For nine legs the archived wide query returned a carried candle with zero contracts, and a second query for the exact UTC minute returned an empty list. For SOL on Nov 24 at 15:40, both queries returned one contract at $69.461. The price for the other two contracts is unknown. The original model requires at least three contracts of volume in that minute.
- **Five-second trade data.** The native endpoint rejected five-second bars for SOL and XRP at all ten deadlines. Its historical BTC control on Nov 23 at 14:05 UTC returned all 12 successive five-second bars, each with at least three contracts. BTC cannot price an exit in an altcoin.
- **Public trade prints.** Each of the ten dated requests to the native symbol trades endpoint returned 50 Dec 3 prints. None matched its historical minute. Separate recent SOL and XRP controls also returned 50 prints each. The official REST reference describes a recent-trades feed. [Delta public trades](https://docs.delta.exchange/#get-public-trades)
- **Trade Data downloads.** The Delta Demo frontend offers a trade-data dashboard. Its native testnet futures filter and Nov 2026 SOLUSD/XRPUSD daily file lists each returned HTTP 401 to public reads. The dashboard labels its partitions India and Global. No file for these minutes with verified testnet provenance was obtained. The available account connector exposes recent public trades and account-specific fill exports, with no matching market-archive operation. [Delta Demo Trade Data](https://demo.delta.exchange/app/trade_history)
- **Price bounds.** The legacy modeled fee and execution drag total 0.00089 times traded value per side. At unknown exit price x, a missing leg contributes q × [s × (x − entry) − 0.00089 × (entry + x)], where q is the quantity and s is +1 for long or −1 for short. Both sides of each interval cannot be bounded by evidence. A planned stop does not provide an observed execution price.

#### Reproduction

The [frozen protocol](crypto-trader-skills/research/new-strategies/r6_exit_trace_protocol.md), [market receipts](crypto-trader-skills/research/new-strategies/r6_exit_trace_market.json.gz), [archive access receipts](crypto-trader-skills/research/new-strategies/r6_exit_trace_archive.json), and [per-basket results](crypto-trader-skills/research/new-strategies/r6_exit_trace_results.json) preserve the queries, response digests, size checks and full-precision bounds. Run `python r6_exit_trace.py` and `python r6_exit_trace_checks.py` from this directory to verify locally without network access. No orders were submitted.

</details>

<details>
<summary>The first R6 opportunity rarely had a measurable demo outcome</summary>

Original file · [r6_first_offer_readout.md](crypto-trader-skills/research/new-strategies/r6_first_offer_readout.md)

Over 14 dates, 12 produced at least one public signal. Choosing solely the earliest public signal on each date gave **one measurable winner of +$0.50093, one admitted basket with an unknown exit, and ten offers that failed activity or entry-volume checks**. The first offer across the entire period was the unresolved New York basket on November 19. A live experiment with one shared cohort allowance cannot count later favorable offers as though that first trade had already settled. [Decision chronology](crypto-trader-skills/research/new-strategies/r6_first_offer_results.json) · [Original pilot](crypto-trader-skills/research/new-strategies/round6-execution-study.md)

| Daily selection | Offers selected | Failed activity / volume | Admitted | Known winners / settled | Known net | Possible past win fraction among admitted |
|---|---:|---:|---:|---:|---:|---:|
| First public signal, either session | 12 | 10 | 2 | 1/1 | +$0.50093 | 50–100% |
| First eligible using strictly prior minute and portfolio planning | 12 | 7 | 5 | 2/3 | +$0.38818 | 40–80% |
| First London signal | 4 | 4 | 0 | — | — | Undefined |
| First New York signal | 11 | 8 | 3 | 1/1 | +$0.50093 | 33.3–100% |

These are separate per-date counterfactuals with overlapping observations. The 14-day account study includes nine unresolved exits among 23 admitted independent baskets altogether. Four of the 14 with complete results won, for −$12.41589. Consequently the fraction of past winners among the 23 could be as low as 4/23 (17.4%) or as high as 13/23 (56.5%) without further price evidence. The nine unresolved baskets would have to average +$1.37954 after costs merely to break even across the 23. This arithmetic does not bound dollar outcomes or establish future win probabilities.

The independent implementation rebuilt each selection from only available evidence before the current entry. November 28 and 29 had no public signal. No result here was an account fill. [Protocol](crypto-trader-skills/research/new-strategies/r6_first_offer_protocol.md) · [Implementation](crypto-trader-skills/research/new-strategies/r6_first_offer.py) · [Independent checks](crypto-trader-skills/research/new-strategies/r6_first_offer_checks.py)

</details>

<details>
<summary>What must be running for the next R6 demo order</summary>

Original file · [r6_operability_check.md](crypto-trader-skills/research/new-strategies/r6_operability_check.md)

At about 05:08–05:11 UTC on December 3, 2026, the public positioning observer was the only matching Python trading process. No Windows scheduled task with an action naming this private controller or its registered positioning observer was found. The project script and wrapper search found an exact-slot, foreground private controller but no process connecting receipt arrival to private dispatch across the registered schedules. **The public worker by itself will collect the next signal and take zero orders.** External schedulers with unrelated names were outside this check.

The two December 3 windows had zero original receipts at inspection. The first time-eligible London decision is 08:05 UTC (13:35 IST), and the first New York decision is 14:25 UTC (19:55 IST). Of their 18 observed clocks each, 13 and 14 respectively pass the funding-time check alone. Both legacy hold markers were present and neither study-specific hold marker, lifecycle database or private receipt database was present. These are filesystem observations; current balances, orders, linked day postings and wallet identity require fresh private inspection at dispatch. At this audit the only visible quota window was weekly with 58% remaining. A five-hour remaining figure was unavailable.

**Existing attended path.** Before an eligible minute, use the already verified offline Python environment for the pinned Delta MCP client. Monitor the original schedule folder or poll `positioning_session_handoff_check.review(slot)` in-process while the receipt is pending. On `public_signal_verified` during an authorized test, immediately invoke `ioc_live_study.py --arm-slot <that exact epoch>` through that environment. The handoff gives the full command. A separate preview checks private eligibility but doubles much of the work and does not reserve a slot. The controller itself repeats private preflight, enforces the original receipt and rejects local entry transmission at or after slot + 60 seconds. There is no guarantee of a valid signal, a reachable exchange, completion before expiry, or a full four-coin fill. [Exact invocation and registered schedules](crypto-trader-skills/research/new-strategies/positioning_session_handoff.md)

**Unattended gap.** A bounded dispatcher could reuse the existing enrolled schedules, public verification and private one-slot controller. It would wait for immutable receipts, dispatch only once per fresh qualifying slot, and own recovery of a previously enrolled basket. A prestarted pinned runtime or authenticated session can remove startup delay from the 60-second budget. The account mutex should cover the real operation; the dispatcher should not hold the account mutex while waiting hours for a signal. Keep quota admission with the component that can observe live Codex usage, preserving the applicable 15% reserve and reporting missing windows. A stand-alone Python process currently has no verified source for that app reading. Authorizing an order, enabling optional leverage adjustment and enabling a future unattended process are separate operational decisions; the existing default mode uses current leverage. This audit did not arm or install a dispatcher.

**Retry and ownership.** Both study controllers share the OS-level account lease. The R6 controller checks the testnet identity, original registered binding and digest, existing journals and holdings; if there is a recorded R6 cohort it cannot start a second one. An ineligible price or stale/thin product may be retried twice by the initial setup within the same slot, subject to its time and journal checks. After a possible private transmission or lost reply, use the existing journal and `--recover`. Recovery disables new entries and checks order IDs, owner, side, size, attached bracket protection and fees. A transport error printed as `not_verified` cannot establish that no order was sent. A resumed controller with a previously started journal can protect and unwind its owned exposure. The ten-minute deadline runs from the first confirmed fill. [Controller](crypto-trader-skills/research/new-strategies/ioc_live_study.py) · [Broker transmission boundary](crypto-trader-skills/research/new-strategies/pilot_delta_broker.py) · [Lease and recovery](crypto-trader-skills/research/new-strategies/pilot_supervisor.py)

Independent offline verification ran eight test modules with **53 tests passing** under the pinned environment. They include original-minute expiry, duplicate enrollment across studies, changed inputs, lost responses, disallowed margin changes, partial entries and settlement. Separately, earlier testnet evidence contains 236 acknowledged three-contract IOC buys with attached brackets, of which 204 filled; it does not measure an R6 signed cohort. [Historical exchange evidence](crypto-trader-skills/research/new-strategies/ioc_pilot_evidence.md)

</details>

<details>
<summary>Timing of four market reads through the existing Delta demo order path</summary>

Original file · [r6_quote_latency_readout.md](crypto-trader-skills/research/new-strategies/r6_quote_latency_readout.md)

Three read-only snapshots on December 3 around 06:04 UTC used the original IOC market reader on one authenticated India testnet connection. Each snapshot requested current product terms, configured leverage, the ticker and the book for all four coins. Only timestamps and public market fields were kept. The check ends at the joint return of the four requests. No order call is exposed by this measurement.

| Snapshot | Seconds to return the four markets | Coins passing timestamp, price and size checks at completion |
| --- | ---: | --- |
| 1 | 1.750 | SOL |
| 2 | 1.978 | None |
| 3 | 1.915 | None |

The native three-second freshness condition failed for at least one last-book-update timestamp and one ticker mark timestamp in each snapshot. Four-book reads at a different time or via another transport can produce different results. The complete live private controller would also have to verify direction, funding time, account state, buying power and protection of existing legs. No existing limit was changed. [Sanitized public field measurements](crypto-trader-skills/research/new-strategies/r6_quote_latency_results.json) · [Read-only check](crypto-trader-skills/research/new-strategies/r6_quote_latency.py)

</details>

<details>
<summary>Reading volatile fields last reduced waiting but yielded no four-coin snapshot</summary>

Original file · [r6_quote_schedule_readout.md](crypto-trader-skills/research/new-strategies/r6_quote_schedule_readout.md)

In eight authenticated India testnet snapshots on December 3, 2026, both schedules produced **zero fully fresh four-coin baskets out of four attempts each**. Reading product and leverage information first brought the book and mark reads closer to the decision time. In that schedule, half the books and more than half the marks already exceeded the three-second age limit when received.

| Measurement | Existing IOC reader (A) | Stable reads first (B) |
|---|---:|---:|
| Four-coin passes | 0/4 | 0/4 |
| Coin-level passes | 1/16 | 2/16 |
| Books stale when received | 4/16 | 8/16 |
| Books fresh at receipt but stale by decision | 1/16 | 0/16 |
| Marks stale when received | 10/16 | 9/16 |
| Marks fresh at receipt but stale by decision | 4/16 | 1/16 |
| Median time from book receipt to decision | 0.686 s | 0.053 s |
| Median time from ticker receipt to decision | 0.896 s | 0.238 s |
| Median duration of a whole snapshot | 1.260 s | 1.594 s |

The four adjacent pairs ran in AB, BA, BA, AB order from 06:08:31.914 through 06:09:32.836 UTC by the host clock. The difference in passing coins (B minus A) was +1, 0, 0 and 0. All 128 scheduled instrument reads completed, in addition to the initial authenticated-environment check. Both methods used actual exchange publication, host receipt and basket completion times. Neither produced a future-dated book or mark at receipt. Individual endpoints' staleness uses the unchanged host-clock policy and can include source update age, transport latency and host/exchange clock difference. A marginal coin pass at two distinct market times cannot isolate a scheduling effect.

This sample supports fetching the most time-sensitive observations close to the decision when measuring delays. It supplies no evidence that reordering makes the full basket executable under the existing gates. Market eligibility alone does not test a direction, margin, position risk, account limits or fill. The experiment used read-only calls and its process exited after the eighth snapshot.

Run `python -B r6_quote_schedule.py` and `python -B r6_quote_schedule_checks.py` to replay the preserved sample offline. The independent check rebuilt all quote timing classifications and the table from the public fields. The captured JSON has SHA-256 `667ab157bdbc09ebfa86f9352b6c987ce0b9924eda56585759aebeeb29bbb443`. [Registered comparison](crypto-trader-skills/research/new-strategies/r6_quote_schedule_protocol.md) · [Eight original snapshots](crypto-trader-skills/research/new-strategies/r6_quote_schedule_results.json)

</details>

<details>
<summary>R6 on production prices at the same historical signal times</summary>

Original file · [r6_session_transport_readout.md](crypto-trader-skills/research/new-strategies/r6_session_transport_readout.md)

All 62 originally selected R6 signals could be priced as standalone baskets on Delta India production candles. The four-coin rule earned **+$8.11 gross** and lost **$40.88 after $32.48 in fees and $16.52 in estimated execution drag**. There were 21 net winners (33.9%). Stressing costs to 1.5× increased the loss to $65.38. These figures include the 48 clocks that had no complete corresponding testnet basket.

| Matched-time policy or session | Production winners / standalone baskets | Net USD |
|---|---:|---:|
| Original R6 sides | 21/62 | −40.8809 |
| Reverse all R6 sides | 17/62 | −55.0552 |
| Always long | 24/62 | −68.2654 |
| R6 original, London subset | 6/14 | −3.1611 |
| R6 original, New York subset | 15/48 | −37.7197 |

In chronological order, each policy started with $136.80 and could own a single basket. R6 completed **37 baskets**, with 13 winners, +$6.09 gross, **−$23.16 net**, −$37.79 under stress and $23.84 maximum drawdown. It passed over 20 signals while a prior basket was open and vetoed five more at planning. The reverse and all-long accounts completed 30 and 15 baskets respectively, ending at −$25.96 and −$33.02 net. Their different admissions make terminal comparisons different from matched-time comparisons. The compressed results also list the common completed chronological clocks and their paired dollar returns.

On the **14 clocks where both venues had a complete independent modeled R6 basket**, production lost $11.36 with 5 winners and testnet lost $12.42 with 4 winners. Of the 62 testnet signals, 26 had an inactive prior trade minute, 13 lacked three contracts at entry, and nine admitted baskets lacked a verified exit price. The first testnet admission had an unknown exit. Its chronological model suspended the remaining 61 signals. A terminal account return cannot be determined for that path. The 62 production mark-to-mark endpoints independently yielded 18 winners and −$39.99 net after estimated costs.

The original 504-clock study selected these 62 signals using historical testnet activity and lagged Binance data. Production prices assess how this *same selection* behaved. The test cannot establish a live publication delay, full book depth, actual fills, or independent performance of a production-generated signal. The model uses minute-wide volume to support opening prices retrospectively. A next decision exactly at a prior exit-evidence clock reuses capital under the registered optimistic boundary convention.

The independent verifier checked all 62 original timestamps and signed baskets, 96 original production responses containing the required 495 distinct one-minute timestamps, and both venues' three policies, controls, fees, overlap skips, unknown exposure and drawdowns. Portable replay uses `python -B r6_session_transport.py` and `python -B r6_session_transport_checks.py --portable`. Omit `--portable` for the original source-cache check. No account orders were submitted. [Frozen comparison](crypto-trader-skills/research/new-strategies/r6_session_transport_protocol.md) · [Results](crypto-trader-skills/research/new-strategies/r6_session_transport_results.json.gz)

</details>

<details>
<summary>Did ETH&#x27;s past profitable days identify the next four-coin trade?</summary>

Original file · [renewal_pattern_readout.md](crypto-trader-skills/research/new-strategies/renewal_pattern_readout.md)

**Keep this candidate out of demo admission.** Across two later, disjoint blocks, ETH produced 123 raw signals on 960 scheduled clocks. Zero passed the pre-entry rule requiring repeated positive days after costs. The filtered model therefore had zero exposure and an undefined win rate. Historical production candles could price 112 independent unfiltered baskets; 24 won, and their combined after-cost result was −$90.22. Fees and execution drag outweighed small positive combined gross P&L in both blocks.

#### What came from the workbook

In the catalogue's 30-minute reference/later periods, strategy #1829 had pooled net gains of 109.41 and 56.66 USDT. ETH supplied +128.96 and +59.74, whereas BTC returned −19.54 and −3.08. The verified source applies a 3-bar smoothed 14-bar stochastic to closing prices and Bollinger conditions. One implementation detail matters: the script calls the first Bollinger return upperBB. Pine returns the basis first. Its short entry actually requires a close above the basis and K above 80. Its long entry requires a close below the lower band and K below 20. The transfer uses ETH's entry condition as a direction for four fixed-size coins and imposes its own ten-minute exits. [Catalogue source](https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E5%8A%A8%E9%87%8F%E9%9C%87%E8%8D%A1%E8%BF%BD%E8%B8%AA%E6%AD%A2%E6%8D%9F%E7%AD%96%E7%95%A5DYNAMIC-MOMENTUM-OSCILLATOR-TRAILING-STOP-STRATEGY.md) · [Pine tuple semantics](https://www.tradingview.com/pine-script-docs/language/variable-declarations/) · [Workbook audit](crypto-trader-skills/research/new-strategies/catalogue_uncertainty_readout.md)

#### Where the repeated-day test failed

The pre-specified training block covered September 1–15, 2025. Of its 160 raw patterns (131 short, 29 long), 159 had complete production ten-minute trade-price endpoints. Only 19 covered the modeled costs, and their total across all priced outcomes was −$312.26. In the training block itself, nine early signals would have qualified using only already-completed days; none won and they totaled −$22.82. These training observations are shown separately from the later evaluation.

| At block start | Short: profitable / measured prior dates | Mean short day ($) | Long: profitable / measured prior dates | Mean long day ($) | Later patterns retained |
|---|---:|---:|---:|---:|---:|
| Nov 11–20, 2026 | 0 / 13 | −1.7162 | 2 / 8 | −1.7646 | 0 / 53 |
| Nov 22–Dec 1, 2026 | 0 / 20 | −1.4150 | 4 / 16 | −1.1670 | 0 / 70 |

The estimator refreshed at midnight UTC using only earlier sampled dates. Each date with at least one priced observation contributed its mean for that sign. It required at least two winning dates, more than half of measurable dates profitable and a positive average across dates. No unsampled interval supplied evidence. The fixed endpoint comparison in the first later period had 11/52 positive (−$43.52) and one missing; the second had 14/61 positive (−$46.19) and nine missing. Candle opens and total minute volume model an endpoint; simultaneous displayed liquidity and actual fill prices remain unverified.

#### Unfiltered baskets through the planner

Each standalone observation starts with $136.80 and three contracts per coin. Stops, limits and earlier candle gaps can change results versus simply valuing the fixed ten-minute endpoint.

| Period | Venue | Wins / priced | Additional unknown exits | Gross ($) | Fees ($) | Execution drag ($) | Net ($) | 1.5× cost net ($) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Nov 11–20 | Production | 11 / 52 | 0 | +0.1488 | 29.2318 | 14.8636 | −43.9466 | −65.9943 |
| Nov 11–20 | Demo | 2 / 14 | 6 | −6.2943 | 7.8585 | 3.9959 | −18.1487 | −24.0759 |
| Nov 22–Dec 1 | Production | 13 / 60 | 3 | +1.7313 | 31.8213 | 16.1803 | −46.2703 | −70.2711 |
| Nov 22–Dec 1 | Demo | 0 / 3 | 3 | −0.5001 | 1.5743 | 0.8005 | −2.8748 | −4.0622 |

On the same 52 and 60 standalone production clocks, always long lost $37.61 and $45.53; reversal lost $44.68 and $49.85. The unfiltered chronological production account closed 24 baskets with seven wins, −$20.89 net and $20.89 maximum drawdown in the first period. In the second, five of 21 known closes won (−$13.78); a further unpriced exit suspended the account. Demo terminal P&L was unknown in both blocks. In contrast, the repeated-day filter opened no modeled positions in either holdout and finished at its original simulated cash on both venues.

#### Validation

The independent checker rebuilt all 1,680 clock decisions using decimal arithmetic and the squared band inequality, separately pooled previous dates, and revalued four-coin endpoint fees. It checked eight venue/period/policy paths and 16 chronological controls, with 2,360 price, fee, risk or missing-outcome leg reconstructions across those comparisons. No exchange orders were sent. The 2026 dates had appeared in unrelated research, and results do not establish a future win probability. [Frozen protocol](crypto-trader-skills/research/new-strategies/renewal_pattern_protocol.md) · [Portable inputs](crypto-trader-skills/research/new-strategies/renewal_pattern_inputs.json.gz) · [Results](crypto-trader-skills/research/new-strategies/renewal_pattern_results.json.gz) · [Independent verifier](crypto-trader-skills/research/new-strategies/renewal_pattern_checks.py)

</details>

<details>
<summary>Does the March entry-price veto transfer to the public India market?</summary>

Original file · [repricing_public_readout.md](crypto-trader-skills/research/new-strategies/repricing_public_readout.md)

**The same fractional forecast admitted all 139 classifiable four-coin entries.** With only its price anchor changed from the testnet close to the contemporaneous Delta India production close, the veto rejected nothing. Its simulated sequential account exactly matched the no-veto baseline. The alternative that carried the literal testnet target prices across venues rejected 84 entries; its own account settled 13 baskets, won one, and lost **$9.58** after costs. Neither version advances to account testing. This retrospective comparison used public candles on 14 dates. [Frozen comparison](crypto-trader-skills/research/new-strategies/repricing_public_protocol.md) · [Results and event records](crypto-trader-skills/research/new-strategies/repricing_public_results.json.gz)

##### What the entry classifications predicted

| Model and classification | Original signals | Fully priced | Net wins | Gross USD | Fees | Execution drag | Net USD | Net at 1.5× costs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Literal testnet price target, retained | 55 | 54 | 4 | +10.22 | 34.21 | 17.39 | −41.39 | −67.19 |
| Literal testnet price target, rejected | 84 | 81 | 5 | +5.02 | 51.71 | 26.29 | −72.99 | −111.99 |
| Fractional forecast at production close, retained | 139 | 135 | 9 | +15.23 | 85.92 | 43.69 | −114.38 | −179.18 |
| Fractional forecast at production close, rejected | 0 | 0 | — | — | — | — | — | — |

Both arms retained 55 of 139 classifiable clocks and disagreed on the other 84. They never both vetoed a clock. The 54 priced consensus-retained baskets lost $41.39 and 81 priced disagreements lost $72.99. In March 16–23 the literal arm retained 2/23 winners and rejected 3/41; in March 24–31 it retained 2/31 and rejected 2/40. Under the fractional arm the two periods had 5/64 and 4/71 winners. A four-coin entry could not be classified at one clock. Four other clocks had insufficient exit evidence, three involving XRP and one SOL. Win counts are after-cost/model-priced baskets. [Per-period results](crypto-trader-skills/research/new-strategies/repricing_public_results.json.gz)

##### Sequential accounts with cash, margin and daily risk

| Arm | Net wins / known settlements | Known gross | Fees | Drag | Known net | Stressed known net | Drawdown of recorded closes | Full net |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| No veto | 2/11 | +5.09 | 6.95 | 3.53 | −5.39 | −10.63 | 7.56 | Unknown |
| Literal | 1/13 | +2.52 | 8.02 | 4.08 | −9.58 | −15.62 | 10.93 | −9.58 |
| Fractional | 2/11 | +5.09 | 6.95 | 3.53 | −5.39 | −10.63 | 7.56 | Unknown |

Each arm started with $136.80, carried settled cash and IST daily loss through both March partitions and enforced the original $10 per-leg/$30 daily reserve. The baseline and fractional accounts suspended after one unresolved exit. The literal account never admitted that unknown exit, remained observable, and lost money in each period. Its original, independent daily risk and capital checks vetoed 100 of 140 plans. As a separate fixed-cash comparison the literal rule won 1/25 priced standalone opportunities versus 3/57 in the baseline and fractional arms. Different sequential admissions prevent a matched complete-account claim for the literal arm against the other two. [Separate account histories](crypto-trader-skills/research/new-strategies/repricing_public_results.json.gz)

##### Source of the cross-venue difference

The median absolute distance between the venues' immediately preceding trade closes was 1.04 bp for BTC, 2.01 bp for ETH, 241.42 bp for SOL and 37.16 bp for XRP. At one XRP timestamp the captured testnet reference was $0.0001 and the production reference was $1.4491. The literal target therefore carries the original venue's price discrepancies into the new veto. Applying the original forecast ratio to the production reference removes that discrepancy. [Public market inputs](crypto-trader-skills/research/new-strategies/repricing_public_candles.json.gz) · [Original testnet residual capture](crypto-trader-skills/research/new-strategies/residual_newdays_capture.json.gz)

As a separate, post-specified matched-label diagnostic, hold the original **testnet classifications** fixed while changing only the venue used to price the outcomes. Among the original 24 retained proposals, production prices yielded **2/24 winners, −$19.88**. Among the original 22 rejected proposals, production prices yielded **2/21 winners, −$14.33**. Restricting to the exact clocks with an observable trade outcome on both venues gives **1/5 winners, −$4.19** in the retained group and **1/8, −$4.15** in the rejected group at production prices. The original testnet figures for those same clocks were 4/5 and 0/8. This is the direct test of whether the previously reported split transfers to contemporaneous prices; the production data did not reproduce it. [Original classifications](crypto-trader-skills/research/new-strategies/repricing_transfer_results.json) · [Matched-label diagnostic](crypto-trader-skills/research/new-strategies/repricing_public_results.json.gz)

Each leg used three equivalent contracts with the original 5.9 bp fee and 3 bp execution allowance per side. Public production contract sizes matched the campaign sizes for all four instruments. Current production BTC tick size was $0.50 versus the original $0.10. A separately frozen current-tick sensitivity produced the same account net and settlements. Actual historical fee tier, March product settings and historical bid/ask depth at the signal instants were unverified. Delta documents historical candles, current REST depth and live depth streams. No timestamp-matched archived production books were available in this study. A candle's volume does not prove that three contracts stood at the quoted open. No private production account was accessed and no order was submitted. [Tick sensitivity](crypto-trader-skills/research/new-strategies/repricing_public_tick_note.md) · [Official market-data documentation](https://docs.delta.exchange/)

Run `python -B repricing_public_check.py` for the offline audit. The independently reconstructed forecasts, 280 veto decisions, 420 chronological account decisions, 420 market endpoints and 1,656 priced component legs reconciled. The portable input contains 57,784 minute records selected from 112 public date/series responses, with source URLs and digests. [Verifier](crypto-trader-skills/research/new-strategies/repricing_public_check.py) · [Capture](crypto-trader-skills/research/new-strategies/repricing_public_capture.py)

</details>

<details>
<summary>Production tick-size sensitivity</summary>

Original file · [repricing_public_tick_note.md](crypto-trader-skills/research/new-strategies/repricing_public_tick_note.md)

After validating public product metadata, before any outcome was scored, the BTCUSD production tick was observed at $0.50 versus $0.10 in the original demo specification. All four contract quantities matched. Keep the original $.10 primary calculation as previously registered. Add a separate descriptive rerun substituting only $.50 for BTC order-level rounding and planning. This tests the effect of the currently reported tick; March tick history is unverified. Both arms keep positions, targets, source and production decision clocks, fees and costs fixed.

</details>

<details>
<summary>Does the entry-price veto transfer to the March residual strategy?</summary>

Original file · [repricing_transfer_readout.md](crypto-trader-skills/research/new-strategies/repricing_transfer_readout.md)

**The check separated profitable and losing candle-price observations in both March partitions before portfolio admission. It did not establish better account results.** Under the portfolio limits just one retained and one rejected standalone basket had fully measurable exits. Both chronological accounts entered the same first basket and suspended with an unknown exit. This finding supports further observation of the entry-price check. It does not qualify the strategy or the check for account trading. [Registered transfer](crypto-trader-skills/research/new-strategies/repricing_transfer_protocol.md) · [Full results](crypto-trader-skills/research/new-strategies/repricing_transfer_results.json)

The original residual model predicts a ten-minute log return for each of BTC, ETH, SOL and XRP. This experiment converted each forecast to a terminal trade-price target at its original decision clock. It kept the sides, contract sizes and 26.7 bp stressed cost threshold fixed, then recomputed the remaining expected dollar move using each active entry-minute open. If the expected move fell to or below the same hurdle, the rule rejected the basket. All 140 existing signals across 14 UTC dates were included. None of the 140 had archived contemporaneous executable bid and ask in this test. [Original signal and eligibility rules](crypto-trader-skills/research/new-strategies/residual_newdays_protocol.md) · [Transfer calculation](crypto-trader-skills/research/new-strategies/repricing_transfer.py)

| Same March signals | Retained | Rejected | Entry price unavailable |
|---|---:|---:|---:|
| Original signals | 24 | 22 | 94 |
| Complete four-coin costed candle paths before portfolio filters | 5 | 8 | 0 |
| Net-winning candle paths | 4 | 0 | — |
| Gross USD on complete paths | +15.1710 | −38.3469 | — |
| Fee / execution allowance USD | 3.2075 / 1.6309 | 5.2285 / 2.6586 | — |
| Net USD / stressed net USD | +10.3326 / +7.9133 | −46.2339 / −50.1775 | — |
| Always-long net on the same complete paths | −7.7756 (5) | −22.8129 (8) | — |
| All-signal mark endpoint net USD | −19.2250 | −21.0718 | −82.9869 |
| Positive mark endpoints / observed | 5/24 | 5/22 | 26/94 |

The first partition had four priced retained baskets (+$6.3066) and five priced rejected baskets (−$29.5958). The second had one priced retained (+$4.0260) and three priced rejected (−$16.6382). Two large losing candle outcomes account for $41.2479 of the rejected group's $46.2339 net loss. The other six also lost. In the 24 retained signals, 19 candidate exits could not be fully priced; 14 of 22 rejected signals also lacked a complete exit. A success rate inferred only from the five priced retained cases would be sensitive to this missing exposure. Fee-adjusted mark-to-mark endpoints, fully observed for all signals, were negative in all three groups. [Results by clock and chronological partition](crypto-trader-skills/research/new-strategies/repricing_transfer_results.json)

**What could the account have done?** Under the $136.80 starting cash, 80% margin allocation, up to 5× leverage, three contracts per leg, $10 leg and $30 daily planned risk gates, 12 retained and seven rejected baskets could enter standalone. Only one per group settled in the candle model. The retained result was +$4.0260 (+$3.5689 stressed), against +$4.2960 always-long and +$4.1598 mirrored on that same clock. The rejected result was −$0.6169 (−$1.0719 stressed), against +$4.5194 always-long and +$3.7892 mirrored. Removing that one loss is the only observed portfolio-admissible improvement among the priced cases. The remaining 17 admissible exposures lack complete exits.

Both sequential accounts began with 16 planning vetoes and one reserve veto before their first entry, on March 19 at 13:05 UTC. The repricing check retained it. SOL and XRP each reported less than three contracts in the deadline minute. Both accounts consequently suspended, with zero prior closes and 122 later signals skipped. Their terminal P&L, drawdown and win rates remain unknown. Entries, stops, targets and deadlines are historical price sensitivities, and three contracts of total minute volume do not prove depth at the open. Zero account orders were placed. [Per-leg paths and account state](crypto-trader-skills/research/new-strategies/repricing_transfer_results.json)

The audit grouped eight public trade/mark requests per date into 112 queries, retaining only the registered opening and exit windows. Independent arithmetic reproduced 140 target vectors and classifications, all matched mark endpoints, stop/target chronology and costs across 441 priced leg sensitivities including controls. It also reconciled 344 rows with the earlier four-clock minute capture. Run `python -B repricing_transfer_checks.py` to verify offline. [Portable minute observations](crypto-trader-skills/research/new-strategies/repricing_transfer_minutes.json.gz) · [Independent verifier](crypto-trader-skills/research/new-strategies/repricing_transfer_checks.py)

</details>

<details>
<summary>What five-second prices can verify about the March residual baskets</summary>

Original file · [residual_5s_readout.md](crypto-trader-skills/research/new-strategies/residual_5s_readout.md)

Delta India testnet returned zero five-second BTCUSD and ETHUSD trade candles for each of the four pre-existing March attempts. At the first attempt the endpoint explicitly rejected five-second SOLUSD, XRPUSD and all four MARK-prefixed symbols. The other three attempts were probed only for the two supported identifiers. Fourteen original HTTP responses and their digests are preserved. Each successful query covered the entry through the final five-second deadline bucket. [Public source receipts](crypto-trader-skills/research/new-strategies/residual_5s_inputs.json.gz) · [Per-attempt audit](crypto-trader-skills/research/new-strategies/residual_5s_results.json)

The two positive five-minute simulations both depended on SOL reaching its target. This source supplies no five-second confirmation of those targets or their sequence, and cannot resolve the other two March attempts' missing XRP executions. A successful empty response establishes what the endpoint returned for that query; the market may still have traded. The original +$8.50 is a combined estimate from two settled candle simulations on one date. It remains in the historical results with the two unresolved attempts and cannot count as demo P&L. [Original March analysis](crypto-trader-skills/research/new-strategies/residual_newdays_readout.md)

Run `python -B residual_5s.py` in this directory to check the archived responses. The separate `--collect` operation creates a new cache and refuses to overwrite an existing capture.

</details>

<details>
<summary>How often could any four-coin direction clear costs?</summary>

Original file · [residual_ceiling_readout.md](crypto-trader-skills/research/new-strategies/residual_ceiling_readout.md)

Across 14 eligible March dates, all four Delta marks were observable at both ends of **1,008 non-overlapping ten-minute intervals**. On **721** intervals the best of the 16 possible long/short assignments in hindsight cleared the base round-trip cost; on **545** it cleared costs increased by 50%. These are upper bounds for mark-to-mark endpoint movement at three contracts per asset. Intraperiod stops, targets, depth, funding and executable prices could produce different results. [Captured candles and dates](crypto-trader-skills/research/new-strategies/residual_newdays_readout.md)

At every clock the original planner received only thirteen preceding completed trade candles and the static product specifications. With independent starting equity of $136.80, a flat account, zero prior daily loss, a 5× leverage ceiling, 80% margin cap, $10 per-leg and $30 total daily risk limits, **360** clocks admitted directions. At each of those clocks all 16 assignments passed. At 420 clocks the planner or its direction-aware reserve rejected all 16. On 212 clocks the last trade candle lacked activity. Another 16 had gaps in recent trade history. The experiment resets account assumptions at every clock, so it cannot estimate the effects of actual cash depletion, open exposure or prior losses. [Day-level results, input hashes and fixed random seed](crypto-trader-skills/research/new-strategies/residual_ceiling_results.json)

| Direction choice | All 1,008 clocks, wins | 360 plan-feasible clocks, wins | 95 plan-feasible frozen signals, wins | Sum of mark changes after estimated costs on 95 signals |
|---|---:|---:|---:|---:|
| Best direction after observing each outcome | 721 | 244 | 64 | +$72.84 |
| Always long | 256 | 115 | 26 | −$99.26 |
| Always short | 384 | 98 | 30 | −$79.98 |
| Price-independent seeded random direction | 296 | 98 | 30 | −$88.84 |
| Frozen residual directions | — | — | 23 | −$106.38 |

**Direction selection and trading costs both constrained this rule.** Among the 95 signal clocks with a feasible plan, 31 could not clear costs under any direction. The remaining 64 had a profitable hindsight assignment, but only 23 worked under the frozen signal. Across all 360 feasible clocks, 1,576 of 5,760 direction/time combinations cleared costs (27.4%). The expected net from uniformly random signs at these clocks sums to −$338.00, equal to the estimated trading costs. These sums are diagnostics across fixed-capital offers and cannot be booked as realized P&L. The earlier execution-model replay had two fully priced simulated baskets, one unobservable entry and one unobservable exit. [Original replay](crypto-trader-skills/research/new-strategies/residual_newdays_results.json)

At each date and clock, each sign multiplies its own signed dollar mark change. The exact maximum sums the four absolute dollar changes and subtracts the same modeled round-trip cost on all legs. Explicit enumeration of 16 signed baskets agrees with that identity on every clock. An independently written verifier recomputed the ceiling directly from archived mark opens and known contract sizes. The daily JSON includes each control, positive counts, sample counts and signed sums. [Replay](crypto-trader-skills/research/new-strategies/residual_ceiling.py) · [Independent check](crypto-trader-skills/research/new-strategies/residual_ceiling_checks.py)

```powershell
python -B residual_ceiling.py
python -B residual_ceiling_checks.py
```

</details>

<details>
<summary>Prospective residual study at 02:58:58 UTC on December 3</summary>

Original file · [residual_forward_review_readout.md](crypto-trader-skills/research/new-strategies/residual_forward_review_readout.md)

**Six of 141 scheduled decision clocks had finished. None produced a signal.** All 24 expected phases for those clocks were recorded. The public observer collected no orders or fills and had no model exposure to reconcile. Win rate, drawdown from settled trades and net P&L are undefined. Another 135 decision clocks were scheduled after the cutoff. [Verified counts](crypto-trader-skills/research/new-strategies/residual_forward_review_results.json) · [Registration](crypto-trader-skills/research/new-strategies/residual_forward_registration.json)

| Decision UTC | Verified result |
|---|---|
| 01:05, 01:20, 01:35 | XRP failed the frozen positive-volume history requirement at all three. |
| 02:05, 02:20 | XRP had an incomplete trade or mark history at each clock. |
| 02:35 | All four preceding trade histories had 13 active candles. The notional-weighted dislocation forecast was 0.531 basis points against a 26.7 basis-point requirement. |

The review pins the registered worker, original strategy and dependency hashes. It rebuilds each signal using only the eight timestamped public history responses available during its observation window and checks decision, entry and exit ordering. A future signal receives two distinct estimates. The delayed closed-candle replay uses the original brackets, modeled stop gaps, exact ten-minute candle deadline, combined margin, daily loss control and costs. It records an unresolved exit when trade data are insufficient. Its candle opening price may predate completion of the decision request. A separate public quote comparison requires the registered fresh bid, ask, displayed depth and mark, applies direction-specific entry and exit sides, and estimates 5.9 basis points of commission and 3 basis points of additional execution cost per side. Its endpoint request starts 600 seconds after the entry batch completed. The actual delay and leg receipt times are retained. The endpoint alone cannot verify intraperiod stop fills or an exact executable quote at the deadline.

The portable snapshot contains decoded public data, source URLs, timestamps and the original HTTP body digests as recorded by the collector. The original wire bodies cannot be reconstructed from normalized bar values. The archive contains no account responses. [Sealed inputs](crypto-trader-skills/research/new-strategies/residual_forward_review_inputs.json.gz) · [Auditor](crypto-trader-skills/research/new-strategies/residual_forward_review.py)

From this directory run `python -B residual_forward_review.py` to rebuild the saved report and `python -B residual_forward_review_checks.py` to run the chronology, gap, directional cost and exposure fixtures. To review a newer snapshot, use `--asof` with an elapsed timezone-qualified timestamp, plus distinct `--snapshot` and `--out` destinations to retain this checkpoint.

</details>

<details>
<summary>Did the missing BTC mark hide a valid residual signal?</summary>

Original file · [residual_gap_readout.md](crypto-trader-skills/research/new-strategies/residual_gap_readout.md)

At 05:35 UTC the native testnet returned HTTP 502 for the BTC mark candles. The seven other required price series were received. The observer correctly left the live decision unavailable. A later request to the same public endpoint returned all 13 required five-minute marks, **209.72 seconds after the original deadline**. Replaying those 13 values with the original seven receipts gave the rule's `below_cost` outcome. Later history cannot establish which values a successful on-time response would have contained. The original clock remains unavailable for enrollment and has no trade P&L. [Original and later request digests](crypto-trader-skills/research/new-strategies/residual_gap_result.json) · [Archived public response](crypto-trader-skills/research/new-strategies/residual_gap_response.json.gz) · [Reconstruction](crypto-trader-skills/research/new-strategies/residual_gap_replay.py)

</details>

<details>
<summary>One-minute verification of the two March wins</summary>

Original file · [residual_minute_readout.md](crypto-trader-skills/research/new-strategies/residual_minute_readout.md)

Neither of the two profitable five-minute baskets reproduced as a positive basket under a one-minute check. The analysis covers all four March enrollment attempts logged by the original replay, including the two originally unresolved cases. The eight trade and mark streams for each attempt came from a separate request to Delta India's testnet candle endpoint. All times below are UTC. [Original March result](crypto-trader-skills/research/new-strategies/residual_newdays_readout.md) · [Public one-minute inputs](crypto-trader-skills/research/new-strategies/residual_minute_tape.json)

| Original five-minute result | One-minute trade-trigger net | One-minute mark-trigger net | Evidence |
|---|---:|---:|---|
| First settled basket | −$0.3943 | −$0.5250 | An XRP trade minute opened at $0.0001 after the long entry at $1.4401. The trade-trigger model incurred a gap through the stop. In the mark-trigger model SOL exited at the deadline. |
| Second settled basket | Unknown | Unknown | SOL had no positive-volume entry minute and XRP had no positive-volume deadline minute. |
| Missing XRP entry | Unknown | Unknown | XRP still lacked a positive-volume entry minute. |
| Missing XRP exit | Unknown | Unknown | XRP still lacked a positive-volume deadline minute. |

Both models require an active one-minute entry candle at the exact scheduled minute. The trade-trigger model watches each trade candle, honors adverse opening gaps and prices an ambiguous touch at the stop first. The mark-trigger variant watches each mark candle and uses the following trade minute's open after a trigger, capping favorable target improvement. Both use the original position sizes and costs. The mark variant approximates the timing of an exchange bracket. The extreme XRP price is a reported testnet candle value. Its presence does not establish queue depth or an actual fill for three contracts. The entry-minute open itself may occur later within its minute. These are conditional execution sensitivities; the original five-minute result and the private ledger are preserved. [All legs](crypto-trader-skills/research/new-strategies/residual_minute_results.json) · [Reconciliation](crypto-trader-skills/research/new-strategies/residual_minute_checks.py)

Run `python -B residual_minute.py score` and `python -B residual_minute_checks.py` from this directory. The optional `capture` command checks the public source against the sealed inputs.

</details>

<details>
<summary>Residual transmission on previously unused four-market dates</summary>

Original file · [residual_newdays_readout.md](crypto-trader-skills/research/new-strategies/residual_newdays_readout.md)

**Two simulated baskets won, both on March 19, 2026 UTC. Consistent profitability is unverified.** Their combined gross was $10.407900, estimated fees $1.265393, execution drag $0.643420, net $8.499087, and stressed net $7.544681. The all-long comparison at those two clocks netted −$1.153829. Both wins depended on SOL reaching its 2% target. Only one target was also touched by the contemporaneous mark bar. Delta trade candles supply the modeled fills; no private execution was observed. [Frozen protocol](crypto-trader-skills/research/new-strategies/residual_newdays_protocol.md) · [Settlement and signal evidence](crypto-trader-skills/research/new-strategies/residual_newdays_results.json)

The rule combines the median-adjusted BTC and ETH trade/mark dislocations as a common pressure estimate, then subtracts each asset's own local dislocation. Exact thresholds, times, execution assumptions and source hashes were saved before fetching these blocks. The enrollment SHA-256 was `4abd5d3c1c3618a7070b4bfad63f1c642a0e3ec897bbb339f21d41a04a18f37f`. The newly acquired Delta capture SHA-256 was `224ae8690569780fcc77cada6bd4c74078a20fcc847d6939d6ded513d3474e44`. [Date exclusions](crypto-trader-skills/research/new-strategies/residual_newdays_enrollment.json) · [Public Delta candles](crypto-trader-skills/research/new-strategies/residual_newdays_capture.json.gz)

| February and March 2026 | February 16–28 | March 16–31 |
|---|---:|---:|
| Scheduled clocks | 936 | 1,152 |
| Clocks excluded because another archive used the UTC date | 72 | 144 |
| Eligible dates with at least one bar for every required stream | 0 / 12 | 14 / 14 |
| Signals | 0 | 140 |
| Rejected by planning or actual modeled opening budget | 0 | 17 |
| Unobservable entry / exit | 0 / 0 | 1 / 1 |
| Signals after suspension | 0 | 119 |
| Known completed baskets / winning baskets | 0 / 0 | 2 / 2 |
| Known settled-equity drawdown | — | $0.00 |
| Matched always-long wins | — | 1 / 2 |

Eight named prior candle archives and the early R6 series were screened by date, including warmups and BLS controls. February 28, March 27 and March 31 were excluded. Of the other 26 dates, 12 had zero four-stream-pair coverage and 14 March dates supplied the data. This establishes novelty relative to the nine named campaign sources. Other research outside this inventory may have seen those dates. Nine admissible March clocks lacked recent complete histories and 330 had inadequate prior activity. The 65 signals in the first half of the March window and 75 in the second were retained. After one XRP exit became unobservable, the block's simulated account stopped enrolling. A separate earlier XRP opening was also unobservable. The full account result and drawdown are unknown. [Replay and risk controls](crypto-trader-skills/research/new-strategies/residual_newdays.py)

**Underlying directional comparison.** All 140 signal timestamps had the mark at entry and ten minutes later. The proposed directions cleared estimated trading costs at 36 clocks, versus 35 for always long. Seventeen decisions won under both assignments, 19 only under the proposed directions and 18 only under always long. The win-frequency difference was +0.71 percentage points. Resampling 14 complete UTC dates gave a paired 95% interval of −7.19 to +8.99 points. Net across these hypothetical mark endpoints, before margin or brackets, was −$123.28 candidate versus −$161.31 always long. The paired per-signal net advantage had a 95% interval of −$0.46 to +$1.09. Model uncertainty, testnet activity and alternate fills can materially change the estimates. The nominal day-bootstrap lower mean of +$4.25 for settled baskets reflects just one trading date. One date gives no evidence of between-day repeatability. Neither primary period passed registration. [Day-cluster sensitivity and SOL mark ranges](crypto-trader-skills/research/new-strategies/residual_newdays_sensitivity.json)

The secondary verifier rebuilt all 140 decisions from truncated tapes and independently priced 8 observed legs, 140 markouts, both cost settings and budget reserves. To reproduce with the included sealed capture, run the following commands from this directory. The optional `collect` action queries the public endpoint and checks the saved capture.
```powershell
python -B residual_newdays.py score
python -B residual_newdays_verify.py
python -B residual_newdays_sensitivity.py
```

</details>

<details>
<summary>Out-of-sample availability for the frozen residual strategy</summary>

Original file · [residual_replication_readout.md](crypto-trader-skills/research/new-strategies/residual_replication_readout.md)

**None of 75 newly registered UTC dates supplied the eight required Delta India testnet streams.** All 5,400 scheduled clocks lacked the required price history. There were zero generated signals, zero modeled or exchange trades and zero unresolved entered trades. Net P&L, win probability and trade drawdown cannot be estimated from these windows. The two previously modeled March 19 wins remain the only two settlements in the original March study and this independent historical test combined. [Three-window results](crypto-trader-skills/research/new-strategies/residual_replication_results.json) · [Original March results](crypto-trader-skills/research/new-strategies/residual_newdays_readout.md)

| Pre-registered block | Enrolled dates | Scheduled clocks | Dates with all eight streams | Settled baskets |
| --- | ---: | ---: | ---: | ---: |
| November 1–30, 2025 | 30 | 2,160 | 0 | 0 |
| December 1–30, 2025 | 30 | 2,160 | 0 | 0 |
| January 16–30, 2026 | 15 | 1,080 | 0 | 0 |

Prior studies and warmups covered every June 16–30, July 16–30 and September 16–30 date. All UTC days in April through October were represented in at least one of the archived campaign datasets. The February dates with missing bars had already been requested during the original test. The account and registered forward-testing period from November 16 onward was also excluded. The remaining 75 dates were selected using calendar coverage before fetching prices. The enrollment identifies the prior dataset for each preferred date, every eligible replacement date and the hashes of the original signal, fees, risk engine and score calculation. The independence claim applies to the named Delta studies and exclusions. [Frozen date enrollment](crypto-trader-skills/research/new-strategies/residual_replication_enrollment.json)

Each block queried all four five-minute trade series and all four mark series, including a one-day warmup. No rows were present. Four independent same-endpoint checks returned HTTP 200 and successful JSON. The three earlier BTC check dates returned empty arrays. The March 19 positive control returned 288 in-range five-minute BTC candles. This distinguishes a missing historical sample from a transport failure. It leaves the performance on those earlier dates unknown. [Dated request evidence](crypto-trader-skills/research/new-strategies/residual_replication_endpoint_checks.json)

The runner calls the unchanged residual proposal, admission, risk and settlement logic. Its rule and dependencies matched the SHA-256 hashes in the original registration. The capture SHA-256 was `8de7a65a82fe7deb9befe80c5b711de41f603fb7804a74b06c7ea407c8744e68`. The local raw archive expands to 24 named empty series. The registration fingerprint is `4b8e6eddc24d7463e1c6ca4b9605fe963de98ec7a332b9cec9d6ae58d1bf7bcb`. Run the following from this directory on the project host to reproduce. [Replication runner](crypto-trader-skills/research/new-strategies/residual_replication.py)

```powershell
python -B residual_replication.py register
python -B residual_replication.py collect
python -B residual_replication.py score
```

</details>

<details>
<summary>Second prospective positioning window</summary>

Original file · [resumed_forward_readout.md](crypto-trader-skills/research/new-strategies/resumed_forward_readout.md)

**The 18-clock public study finished with one divergence signal and zero eligible baskets.** All 18 decision receipts were saved. The first clock lacked enough input for the frozen rule. Of 17 evaluable clocks, one passed both direction and activity, two passed activity alone, five passed direction alone and nine passed neither. Position build and deleveraging reversal produced zero signals. [Terminal counts and receipt hashes](crypto-trader-skills/research/new-strategies/resumed_forward_final.json) · [Per-clock gate checks](crypto-trader-skills/research/new-strategies/resumed_forward_final_gates.json)

At 01:40 UTC on December 3, the divergence rule proposed selling BTC and ETH and buying SOL and XRP. The weighted trailing activity was 33.0664 basis points against a 26.7 bp threshold. All four REST books exceeded the three-second age limit at the decision, with exchange-update ages of 6.994, 3.843, 3.677 and 3.468 seconds respectively. This was the only recorded veto reason at that clock. Every clock had at least one book already stale at its own receipt. The public-only schedule generated zero exchange orders or fills and no win rate or P&L. [Quote timing](crypto-trader-skills/research/new-strategies/resumed_forward_final_age.json) · [Independent raw comparison](crypto-trader-skills/research/new-strategies/public_window2_verify.py)

The first window's 18 raw five-minute decisions reproduced both published summaries exactly. Four complete fresh books were unavailable at all 18 clocks. The frozen divergence direction condition passed at 12 clocks, and no clock cleared the 26.7 basis-point trailing activity threshold. The 18 observations contain zero candidate baskets, so after-cost win rate and net P&L cannot be estimated. [First-window counts](crypto-trader-skills/research/new-strategies/round6_live-final.json) · [Threshold decomposition](crypto-trader-skills/research/new-strategies/round6-gate-final.json)

The second public window registered at 00:40:14 UTC on December 3, 2026, before any scheduled decision. It comprises all 18 five-minute slots from 00:45 through 02:10 UTC (06:15 through 07:40 IST). Its seven registered code, protocol and calibration hashes match the original schedule, and its decision interval is disjoint from the first window. Publication delays, data errors, stale quotes, missed slots, failed directions and budget vetoes all remain in the denominator of scheduled decisions. The collector receives the Binance observations before the decision and the Delta demo inputs independently around the close. [Exact registration](crypto-trader-skills/research/new-strategies/resumed_forward_schedule.json) · [Observer and prefetch timing](crypto-trader-skills/research/new-strategies/round6_live.py)

This run measures signal and publicly observable execution eligibility using the registered illustrative funding and margin assumptions. Its 18 clocks were explicitly excluded from account admission. The third observation window has its own independently registered account conditions. [Eligible schedules](crypto-trader-skills/research/new-strategies/round6_enrollment.py) · [Separate account study](crypto-trader-skills/research/new-strategies/resumed_forward_admission.md)

The unchanged status reader reproduces each source-receipt hash, the decoded fields, the joint market-input hash and the frozen signal directions. Run it on the corresponding local capture directory after the scheduled end. A missed observation stays missing and never becomes a historical fill.

#### Why the first four-quote check failed

On each of the 18 clocks at least one of the four quotes was already over three seconds old when its own response arrived. ETH alone exceeded three seconds at all 18 receipts, BTC at 15, SOL at 10 and XRP at six. Median exchange-to-receipt ages were 4.725, 4.219, 4.330 and 2.025 seconds for ETH, BTC, SOL and XRP respectively. Even making a decision immediately after receiving the last response would have yielded zero simultaneous fresh sets with those recorded quotes. These exchange-to-local elapsed times include exchange timestamp age and possible clock offset. They cannot isolate network transit. This is a retrospective data-quality attribution and preserves the independent activity veto at all 18 decisions. A prospective streaming-feed experiment would need synchronized local/exchange clocks and prospective receipt logging to test whether four timely books are obtainable. [Per-clock measurements](crypto-trader-skills/research/new-strategies/resumed_forward_quote_age.json) · [Reproduction script](crypto-trader-skills/research/new-strategies/resumed_forward_quote_age.py)

</details>

<details>
<summary>Three ridge forecasts cleared estimated costs. None beat the matching all-long direction.</summary>

Original file · [ridge_forecast_readout.md](crypto-trader-skills/research/new-strategies/ridge_forecast_readout.md)

**Do not promote the forecast into demo trading.** An unpenalized intercept and fixed-penalty ridge model trained on 522 native Delta demo observations from 15 August dates. On 2,160 later scheduled clocks, it had complete forecast inputs at 1,690 and cleared the stressed cost hurdle only three times. All three signals assigned BTC, ETH, SOL and XRP long. Two October signals exceeded the model account’s margin capacity. The sole risk-admitted November basket lost **$1.63333719** after modeled costs and **$2.108005785** under cost stress. [Frozen protocol](crypto-trader-skills/research/new-strategies/ridge_forecast_protocol.md) · [Predictions, model constants and outcomes](crypto-trader-skills/research/new-strategies/ridge_forecast_results.json.gz)

| Evaluation dates, UTC | Forecasts / scheduled | Signals / active dates | Selected mark wins / net / stress | Jointly priced protected baskets | Candidate net | Opposite net | All-long net |
|---|---:|---:|---|---:|---:|---:|---:|
| October 1–15, 2026 | 792 / 1,080 | 2 / 2 | 2/2, +$0.95105, −$0.19163 | 0 | — | — | — |
| November 1–15, 2026 | 898 / 1,080 | 1 / 1 | 0/1, −$1.86958, −$2.34424 | 1 | −$1.63334 | −$0.26534 | −$1.63334 |

October’s two marks were positive at base charges. The two opportunities still required a bare minimum $129.22 and $127.01 margin even at five-times leverage before adding fees. Both exceed the $109.44 standalone margin cap. October’s running account therefore finished flat with zero settlements. Its win rate has no denominator. In November the model projected +$3.00540 of gross movement against a $1.43279 stressed round-trip hurdle on November 12 at 11:35 UTC. All four observed mark paths stayed inside their stop and target until the ten-minute exit. Three contracts per symbol produced −$0.68400 gross, $0.62933589 fees and $0.32000130 extra execution cost. The running candidate’s one close reduced its modeled balance from $136.80 to $135.16666281. The stressed counter-direction also lost ($0.74001), despite positive gross movement.

Among all eligible clocks before the cost screen, candidate reference marks won 66/792 in October, losing $941.19 net, and 103/898 in November, losing $918.31. These totals are stand-alone directional diagnostics with no account stop, margin check or evidence of simultaneous executable size. Positive-volume trade and mark inputs were required; every abstention is recorded. No private orders, fills or funding were involved.

The forecast uses the last three five-minute returns of each coin plus the market mean and cross-coin dispersion over each interval. All predictor candles closed at least five minutes before entry. Each training day has equal aggregate weight. Training-only means and scales, a fixed penalty of one, and all four fitted dollar outputs were frozen for validation. Other studies previously examined these periods, so they are later-calendar validations of this specification. Rare cost clearance and identical selected directions leave no evidence of an advantage over simply holding all four coins long at those times.

The second implementation rederived features with log price ratios, fit an augmented weighted least-squares system by SVD with an explicit unpenalized intercept, and reconciled every held-out forecast. It checked all 2,160 timestamps, 5,070 marked policy outcomes and 12 matched protective leg paths across the three policies. Source archives are pinned to SHA-256. [Research program](crypto-trader-skills/research/new-strategies/ridge_forecast.py) · [Independent checks](crypto-trader-skills/research/new-strategies/ridge_forecast_checks.py)

</details>

<details>
<summary>Could adding DOGE improve four-market eligibility?</summary>

Original file · [rotation_five_report.md](crypto-trader-skills/research/new-strategies/rotation_five_report.md)

The frozen rotation admitted **0 of 18** archived decision times. The fixed four-market comparison also admitted **0 of 18** under the same 24-positive-bar requirement. At 12 clocks exactly two of the five markets had qualifying histories; at six clocks only one did. Each of the five possible four-coin combinations failed its own history gate. The additional five-product snapshot at 00:56:25 UTC on December 3 also admitted neither basket. This study found no observed eligibility gain. No cohort reached the margin or P&L stage. [Decisions and gate counts](crypto-trader-skills/research/new-strategies/rotation_five_results.json)

| Positive volume in all 24 preceding completed bars | Historical qualifying clocks / 18 | December 3 snapshot |
| --- | ---: | --- |
| BTCUSD | 18 | 24/24 positive |
| ETHUSD | 12 | 23/24 positive |
| SOLUSD | 0 | 18/24 positive |
| XRPUSD | 0 | 19 of 24 timestamps present |
| DOGEUSD | 0 | 23 of 24 timestamps present |

The contemporaneous Delta India testnet public products identified live linear perpetuals with contract values of 0.001 BTC, 0.01 ETH, 1 SOL, 1 XRP and 100 DOGE. After collecting the completed candle histories, the observer fetched five books in parallel and judged them at one local decision time. All five had at least three contracts on both sides. BTC, ETH and SOL had exchange-update ages of 4.13, 3.14 and 3.82 seconds. XRP and DOGE passed the three-second quote test with ages of 0.80 and 2.76 seconds. The observation was 85 seconds after the 00:55 five-minute boundary and serves as a public eligibility snapshot, not a registered timed R6 entry. [Public product, book and candle receipts](crypto-trader-skills/research/new-strategies/rotation_five_receipts.json)

For the historical comparison, the four original symbols use their actual contemporaneous product snapshots, bars, books and decision timestamps. The DOGE endpoint supplied 41 historical five-minute candles, fetched after the period. Its contract multiplier in this historical sensitivity comes from the current product snapshot. No contemporaneous historical DOGE book was available. Ranking turnover is approximated by multiplying each closing price by reported volume and contract value, as in the project's existing planner; no turnover ranking between four eligible symbols occurred in these observations. Positive-volume screening needs no multiplier assumption.

This registered study required positive volume on all 24 consecutive candles, a stronger activity requirement than the divergence rule's positive final candle. Its result applies to that specific liquidity filter. A shorter or more tolerant filter would be a different research question. All five combinations use the same three-contract joint planner, fees, margin budget and risk calculation. Two fixture checks separately exercised passing baskets, a stale or missing DOGE book, omission of inactive or incomplete histories, and rotation selection before quote eligibility. [Registration](crypto-trader-skills/research/new-strategies/rotation_five_protocol.md) · [Replay](crypto-trader-skills/research/new-strategies/rotation_five.py) · [Fixture verification](crypto-trader-skills/research/new-strategies/rotation_five_checks.py)

Run `python -B rotation_five.py` with the sealed public input file and original local 18-clock capture to rebuild the result. Run `python -B rotation_five_checks.py` for fixtures. The original private account study and its approved four-product scope remain separate.

</details>

<details>
<summary>Forced-liquidation history and four-coin Delta coverage</summary>

Original file · [round10-availability.md](crypto-trader-skills/research/new-strategies/round10-availability.md)

**Verified overlap was zero days.** Binance publishes dated, side-labeled forced-order snapshots for COIN-M perpetuals. The archive ended in October 2024. Across its entire date range, the Delta India demo endpoint returned zero five-minute BTCUSD candles. BTC is a required leg of the four-coin basket. Consequently this investigation ends at data availability, before registering a trading rule or estimating P&L.

| Binance COIN-M perpetual | Daily liquidation ZIPs listed | First UTC date | Last UTC date |
| --- | ---: | --- | --- |
| BTCUSD_PERP | 472 | 2023-06-25 | 2024-10-14 |
| ETHUSD_PERP | 474 | 2023-06-25 | 2024-10-14 |
| SOLUSD_PERP | 455 | 2023-06-25 | 2024-10-14 |
| XRPUSD_PERP | 389 | 2023-06-25 | 2024-10-13 |

Exactly **380 dates** had files for all four instruments. For each contract, the final ZIP matched its published SHA-256 checksum. The parsed CSV included the exchange timestamp in milliseconds, forced order side, original quantity, last-fill quantity, cumulative fill quantity, prices and order status. An event’s timestamp does not establish when a local trading system received it. The public USD-M daily and monthly directory listings had no liquidation-snapshot category. [Binance COIN-M archive](https://data.binance.vision/?prefix=data/futures/cm/daily/liquidationSnapshot/) · [USD-M daily index](https://data.binance.vision/?prefix=data/futures/um/daily/)

**Delta coverage check.** The script queried BTCUSD at five-minute resolution in 96 consecutive windows of at most five days, covering June 25, 2023 through October 14, 2024 inclusive. Every request succeeded with zero records. A separate daily-resolution check across the entire period returned zero rows for each of the four contracts. As a positive control, the same demo API returned all 288 five-minute candles for each symbol on August 16, 2026. That date falls within the historical research windows and outside the Binance liquidation archive. [Delta demo candle endpoint](https://cdn-ind.testnet.deltaex.org/v2/history/candles?symbol=BTCUSD&resolution=5m&start=1786838400&end=1786924799)

**Bybit check.** The public directory lists trades, spot data, index series and MetaTrader candles. Twelve actual USDT perpetual trade files were sampled across four coins on July 16, August 16 and September 16, 2026. All had trade timestamps, side, size, price, ordinary trade identifiers and an RPI field. None identified a forced liquidation. Bybit also documents a dedicated real-time liquidation feed with event time, position side and executed size. We found no dated download for that stream in the verified official public archive. Ordinary trade direction cannot establish a forced close. [Bybit archive](https://public.bybit.com/) · [Bybit liquidation feed](https://bybit-exchange.github.io/docs/v5/websocket/public/all-liquidation)

There is no measured trade count, win rate, drawdown or return for this hypothesis. An official dated event feed overlapping the Delta tape, or contemporaneous collection of both feeds for a new period, would change that conclusion. [Machine-readable source checks](crypto-trader-skills/research/new-strategies/round10-availability.json) · [Reproduction script](crypto-trader-skills/research/new-strategies/round10-availability.py)

</details>

<details>
<summary>What happened in the ten minutes after the 170 signals?</summary>

Original file · [round10proxy-markouts.md](crypto-trader-skills/research/new-strategies/round10proxy-markouts.md)

The signed basket rose on 96 of 170 clocks (56.5%), but only 54 (31.8%) moved far enough to cover the registered cost allowance. Its average gross move was −0.37 basis points. The average move after the allowance was −18.18 basis points. An always-long basket measured at exactly the same times had a stronger average gross move of +5.84 basis points and also fell short of the allowance.

| Directions at the same 170 clocks | Positive gross moves | Gross moves above allowance | Mean gross, bp | Mean after allowance, bp |
|---|---:|---:|---:|---:|
| Frozen signal | 96 | 54 | −0.37 | −18.18 |
| Always long | 103 | 59 | +5.84 | −11.96 |
| Reverse every signal direction | 74 | 47 | +0.37 | −17.43 |

| UTC block in 2024 | Signals / UTC dates | Intervals overlapping prior signal | Positive signal / above allowance | Mean signal gross / after allowance, bp |
|---|---:|---:|---:|---:|
| April 1–15 | 113 / 12 | 65 | 59 / 36 | −4.17 / −21.98 |
| May 1–15 | 38 / 9 | 23 | 25 / 12 | +9.04 / −8.76 |
| June 1–15 | 19 / 5 | 11 | 12 / 6 | +3.41 / −14.39 |

Both prices were available for every leg at all 170 clocks. For each asset we used the Binance USD-M candle open at the scheduled decision and the candle open exactly ten minutes later. Each base quantity stays fixed across both endpoints and across all three direction methods. The basket move is the sum of signed price differences times those quantities, divided by that clock's initial basket notional. The allowance applies 5.9 basis points of fee plus 3 basis points of drag on both starting and ending notionals. Table means give each clock equal weight. These are observed historical candle moves with an illustrative cost threshold. They do not model fills, spreads at the decision instant, stop/target touches, or actual account P&L. [Official price source](https://data.binance.vision/?prefix=data/futures/um/monthly/klines/)

The detector chose all-long directions on 136 clocks. Among the 34 where it differed, it beat always-long 15 times and trailed 19 times. The 170 observations span 26 dates, and 99 intervals overlap the previous observation. They cannot support a 170-independent-trade win-rate estimate. Neither the signal nor its reversal showed a positive mean after the allowance on these dates. The [registered test](crypto-trader-skills/research/new-strategies/round10proxy-report.md) admitted zero baskets under its budget.

The [independent offline verifier](crypto-trader-skills/research/new-strategies/round10proxy-markouts.py) reconstructs the signals from checksummed archives and emits [all matched observations and block summaries](crypto-trader-skills/research/new-strategies/round10proxy-markouts.json). Run it with the existing cache using the arguments `--cache F:/Trade-research-scratch/round10proxy --out research/new-strategies/round10proxy-markouts.json`.

</details>

<details>
<summary>Binance forced-liquidation snapshot test</summary>

Original file · [round10proxy-report.md](crypto-trader-skills/research/new-strategies/round10proxy-report.md)

The frozen four-asset rule produced 170 synchronized signals across 7,512 covered five-minute decisions. Every signal exceeded the allowed margin before fees. The account model therefore admitted zero baskets. Win rate, realized profit and loss per trade, and drawdown on traded capital have no observations. The separate [price-movement diagnostic](crypto-trader-skills/research/new-strategies/round10proxy-markouts.md) examines what followed those signals.

| UTC block in 2024 | Dates with all four daily files | Covered decisions after funding exclusions | Four-asset signals | Lowest to highest initial margin, USDT before reserves | Admitted |
|---|---:|---:|---:|---:|---:|
| April 1–15 | 15/15 | 3,234 | 113 | 130.90–181.11 | 0 |
| May 1–15 | 12/15 | 2,568 | 38 | 123.42–152.14 | 0 |
| June 1–15 | 8/15 | 1,710 | 19 | 145.35–167.51 | 0 |

The most permissive registered leverage was 5×. At the illustrative 136.80 USDT balance, the 80% allocation allowed 109.44 USDT including fee reserves. The least expensive signal still needed 123.42 USDT before reserves. Each signal required the same base quantities of 0.003 BTC, 0.03 ETH, 3 SOL and 3 XRP.

Of 180 requested daily COIN-M files, 163 passed the publisher checksum and 17 returned HTTP 404 for both the file and its checksum. All 12 monthly USD-M price files passed the publisher checksum. The 22,800 raw force rows yielded 11,400 retained distinct snapshots. We excluded clocks that depend on an absent archive. A one-minute lag between the latest eligible event time and the decision is assumed because the archive lacks live receipt times. The feed can omit intervening force orders. The rule measures only recorded snapshots and compares contract quantities within each inverse perpetual. [Official forced-order archives](https://data.binance.vision/?prefix=data/futures/cm/daily/liquidationSnapshot/) · [Official USD-M candle archives](https://data.binance.vision/?prefix=data/futures/um/monthly/klines/)

An independent implementation read the ZIPs again, verified all 175 publisher digests, reconstructed every covered decision and matched the signed four-coin proposals and individual margin floors. The BTC, ETH, SOL and XRP prices come from Binance USD-M. The test contains no Delta execution or account activity. See the [frozen rule](crypto-trader-skills/research/new-strategies/round10proxy-protocol.md), [replay](crypto-trader-skills/research/new-strategies/round10proxy.py), [source manifest and results](crypto-trader-skills/research/new-strategies/round10proxy-results.json), and [independent check](crypto-trader-skills/research/new-strategies/round10proxy-markouts.py).

</details>

<details>
<summary>Independent audit of the Delta trade and mark replay</summary>

Original file · [round2-audit.md](crypto-trader-skills/research/new-strategies/round2-audit.md)

All 90 settled simulated trades and all nine sets of signal and coverage counters reconciled to the saved candles. The locked July 1–15, 2026 block contained seven settled trades and two unresolved exits. None of the three rules met the registered sample and economic requirements. The positive July basis result rests on one XRP trade and omits an unresolved SOL position. [Frozen protocol](crypto-trader-skills/research/new-strategies/round2-protocol.md) · [Saved replay](crypto-trader-skills/research/new-strategies/round2.json)

#### Signal timing and checks

The compressed input SHA-256 was `b3cf299b0270ed5f9502f1841286669a1062009a10f51fc0b06d2192dab72bc5`. The three signal source hashes matched the replay receipt. An independent traversal invoked those frozen signal functions and reconstructed scheduling, eligibility, bracket crossings, deadlines and costs without importing the replay engine. It matched every saved entry, side, price, exit time and reason. Decimal arithmetic reproduced the gross P&L, commissions, execution drag, winner counts and cumulative closed-trade drawdowns.

For each decision at time t, the final input candle started at t minus five minutes and ended at t. The audit required the traded candles and marks for both instruments at every five-minute timestamp of the lookback. BTC and ETH were mutual peers, as were SOL and XRP. All three rules received this same coverage check, including the basis rule which only reads the traded symbol and its mark. The eligible decision times fell at minutes 05 through 45 of each UTC hour. This kept the modeled holding interval away from the hour boundary. No position overlapped another position on the same symbol within a rule. No $10 trade-risk or $30 daily-loss veto occurred. Signal inputs exclude entry and exit bars. Availability of a positive-volume entry bar and the first recorded price in it are evaluated retrospectively.

#### Locked July trades

The entry and deadline prices below are the opening prints of their five-minute trade candles. Every settled July trade exited on the ten-minute deadline under this convention. Each price is in USD per coin, and net P&L includes round-trip modeled fees and execution drag.

| Rule | Entry UTC | Instrument | Side | Entry | Exit | Net USD |
| --- | --- | --- | --- | ---: | ---: | ---: |
| Absorption | July 4 01:10 | SOL | Short | 81.9800 | 82.0700 | −0.708014 |
| Absorption | July 5 09:05 | XRP | Short | 1.1400 | 1.1380 | −0.000082 |
| Absorption | July 7 08:05 | XRP | Short | 1.1270 | 1.1260 | −0.003016 |
| Basis convergence | July 7 14:45 | XRP | Long | 1.1150 | 1.1240 | +0.021022 |
| Mark lead | July 4 00:10 | SOL | Long | 82.5000 | 82.6489 | +0.005752 |
| Mark lead | July 8 07:45 | BTC | Short | 62,797.5000 | 62,861.5000 | −0.527510 |
| Mark lead | July 12 05:25 | SOL | Short | 76.7021 | 76.7021 | −0.409589 |

| July rule | Resolved / triggered | Gross USD | Fees USD | Drag USD | Net USD | Stressed net USD | Closed drawdown USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Absorption | 3 / 4 | −0.261000 | 0.298388 | 0.151723 | −0.711111 | −0.936167 | 0.711111 |
| Basis convergence | 1 / 2 | +0.027000 | 0.003963 | 0.002015 | +0.021022 | +0.018033 | 0.000000 |
| Mark lead | 3 / 3 | +0.254700 | 0.786255 | 0.399791 | −0.931346 | −1.524369 | 0.937099 |

#### Coverage and execution limits

Each 15-day block had 4,320 expected timestamps per series. All four mark series were complete in all three blocks, including the one-day warm-ups. The marks carried null volume. Every stored series had unique, ordered, five-minute-grid timestamps and internally consistent, positive finite OHLC values. The following counts cover the test dates. In addition, four SOL warm-up bars were missing in May and five XRP warm-up bars in June.

| Month | Missing BTC / ETH / SOL / XRP trade bars | Zero-volume BTC / ETH / SOL / XRP trade bars |
| --- | --- | --- |
| May | 1 / 0 / 1 / 5 | 21 / 42 / 430 / 1,203 |
| June | 0 / 0 / 2 / 18 | 9 / 32 / 681 / 924 |
| July | 0 / 0 / 0 / 16 | 9 / 30 / 486 / 1,194 |

The July 4 12:45 UTC SOL absorption entry and July 5 12:40 UTC SOL basis entry both had observed trade bars. Neither touched the modeled bracket, and both deadline bars had zero volume. The engine withheld their P&L and stopped assessing further SOL signals for that rule through the end of July 15. This removed 2,475 and 2,260 subsequent SOL decision times within eligible hours, respectively. The same mechanism removed 465 XRP slots for May absorption, 1,102 XRP slots for May mark lead and 3,201 SOL slots for June mark lead. Signal frequency and closed-trade drawdown are conditional on this censoring. Missing exits leave the eventual liquidation value unknown.

Five-minute timestamps place the first trade somewhere within its candle. Data publication delay, order arrival relative to that print, bid/ask spread, executable size and intrabar price order are unavailable. Three May trades, one per rule, touched both stop and target within a candle. The adverse-first convention assigned the stop. July had zero dual touches. A candle reaching a stop establishes a price range, while an actual closing order can slip or fill partially. The model applies a fixed cost per side. It has no dated account margin, maintenance-margin, leverage, liquidation or fill ledger. Its realized drawdown omits intratrade marks and unresolved positions. Hour filtering avoids scheduled boundary exposure under modeled timing. Funding debits, exact holding periods and realized account P&L require reconciliation to actual fills and cash flows.

#### Evidence needed for a passive-order experiment

A separate test could post one small, fixed-price passive quote at a predeclared level and measure the value of spread capture after adverse selection, fees and the cost of exiting. Passive quoting is an established order family. This would test a different execution hypothesis from the three directional candle rules above.

1. Freeze the contract, side-selection rule, tick-rounded limit, size, quote lifetime, latency allowance, exit rule and costs before observing outcomes. Archive the same testnet product's timestamped REST L2 bid and ask prices and sizes, request/receive times, tick and contract units. Verify that the proposed quote would remain passive at modeled arrival using a fresh book. Delta documents price levels and public trades separately. [L2 order book](https://docs.delta.exchange/#get-l2-orderbook) · [Public trades](https://docs.delta.exchange/#get-public-trades)
2. Capture continuous same-venue public trades with aggressor side, exchange timestamp, price and size. A conservative historical proxy requires sells strictly below a resting buy price, or buys strictly above a resting sell price, after eligibility and before expiry. Bound credited quantity by witnessed through-volume and the proposed order size. Ambiguous ordering, stale books, gaps or unknown coverage leave the outcome unresolved. Preserve no-fill and partial-fill cases. REST returns recent trades, so widely spaced polls can lose events. A contemporaneous sequenced book feed can expose gaps and improve reconstruction. [Public trades](https://docs.delta.exchange/#get-public-trades) · [Delta WebSocket feeds](https://docs.delta.exchange/#websocket-feed)
3. Displayed size and same-price prints cannot establish queue position. Even a strict trade-through remains a counterfactual under assumptions about order acceptance, matching priority and the effect of inserting the quote. For exits, save contemporaneous opposite-side depth sufficient for the remaining quantity and model the price at each consumed level. Score all eligible quotes, fill rate, time to fill, partial fills, adverse price change, fees, exit costs and net P&L. A demo-account claim requires order acceptance/cancel timestamps, individual fills, charged fees and signed funding for the relevant order. [User fill history](https://docs.delta.exchange/#get-user-fills-by-filters)

</details>

<details>
<summary>Early-2026 replication of large-trader divergence</summary>

Original file · [round6-early-report.md](crypto-trader-skills/research/new-strategies/round6-early-report.md)

Across 45 calendar days, the unchanged four-coin strategy produced **15 observable proposals and zero affordable entries**. January and February contributed no usable Delta trade history. March supplied 453 observable decision times. These three periods yield no estimate of win probability, net earnings or drawdown. [Frozen supplement](crypto-trader-skills/research/new-strategies/round6-early-registration.md) · [Results](crypto-trader-skills/research/new-strategies/round6-early-results.json)

| 2026 UTC block | Scheduled slots | Observable slots | Signals | Plan veto / opening veto | Settled / unresolved baskets | Wins / settled | Base net USD | Stressed net USD |
|---|---:|---:|---:|---:|---:|---|---|---|
| January 1–15 | 3,240 | 0 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | Undefined | Undefined |
| February 1–15 | 3,240 | 0 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | Undefined | Undefined |
| March 1–15 | 3,240 | 453 | 15 | 14 / 1 | 0 / 0 | 0 / 0 | Undefined | Undefined |

**What blocked March.** At the last completed trade price, 14 baskets already needed more than the $109.44 cap even with every leg at 5× leverage and before fee reserves. The fifteenth signal, on March 15 at 03:15 UTC, passed planning at $108.87 including the reserve. The next candle's opening prices required $110.28, exceeding the cap by $0.84. Modeled basket risk at that opening was $8.89. No exchange orders were sent.

**Coverage.** Each fortnight had 4,320 five-minute candles expected per coin. The Delta endpoint returned zero for each coin in January and February. In March it returned 806 BTC, 806 ETH, 806 SOL and 805 XRP candles. Respectively 806, 806, 732 and 679 had positive volume. The available BTC timestamps ran from March 13 through 15. Of the 3,240 March slots after the hour-boundary filter, 2,673 lacked the required four-coin Delta history and 114 had an inactive prior candle. The original funding-boundary filter separately excluded 1,078 slots per block. Binance indicator history covered all scheduled slots. Missing Delta history leaves actual market activity unknown.

**Reproduction and scope.** The [runner](crypto-trader-skills/research/new-strategies/round6_early_replay.py) verifies the frozen supplement and the six original R6 source hashes, then scores the original rule with $136.80 illustrative initial cash per block. The four Delta linear contracts settle and quote in USD. Three contracts represent 0.003 BTC, 0.03 ETH, 3 SOL and 3 XRP. The instrument sizes and fees come from the original November snapshot. Historical changes in specifications and actual execution at the candle opening cannot be verified from this dataset. Binance USDⓈ-M perpetuals provide the USDT-denominated public positioning and price inputs. The model does not substitute Binance prices for Delta executions.

The [public-input manifest](crypto-trader-skills/research/new-strategies/round6-early-manifest.json) lists 208 Binance archives verified against publisher checksums and 96 successful Delta REST responses, of which 88 were empty after date filtering. A second pass independently checked each cached file's SHA-256 digest and each Delta response's in-range observation count. The compressed Delta dataset has SHA-256 `25ddbf3b1564621aaa80116cecae0b61a074a36bcc096035ce1a2a8e03a085ad`. Reproduce the report with `python -B round6_early_replay.py <cache-directory> <output-directory>`. Raw inputs stay in the cache directory. No observed basket qualified for the original performance threshold. [Original R6 protocol](crypto-trader-skills/research/new-strategies/round6-protocol.md)

</details>

<details>
<summary>Binance positioning signals on Delta four-coin baskets</summary>

Original file · [round6-report.md](crypto-trader-skills/research/new-strategies/round6-report.md)

**None of the three candidates qualified.** Large-trader divergence produced positive base net P&L in July and August, but the July margin was four cents across 13 baskets and disappeared under higher costs. In September all 216 proposals across the three rules exceeded the four-coin margin budget. The final block supplies evidence about account feasibility, with no settled trades on which to estimate win rate.

These are simulations of BTC, ETH, SOL and XRP traded together on Delta India testnet. Each settled basket counts once. The earlier real demo ledger and the historical catalogue served as design evidence. No new account order or ledger entry was made. [Registered rules and evaluation criteria](crypto-trader-skills/research/new-strategies/round6-protocol.md)

| UTC dates in 2026 | Rule | Signals | Settled baskets | Wins | Entry dates | Gross USD | Base net USD | Stressed net USD | Unresolved entries / exits |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| July 16–30 | Position build | 13 | 9 | 0 | 4 | −5.2215 | −13.0395 | −16.9485 | 2 / 0 |
| July 16–30 | Large-trader divergence | 29 | 13 | 4 | 6 | +11.1996 | +0.0410 | −5.5383 | 6 / 1 |
| July 16–30 | Deleveraging reversal | 12 | 2 | 2 | 2 | +2.7285 | +1.0287 | +0.1788 | 2 / 1 |
| August 16–30 | Position build | 69 | 3 | 1 | 2 | −1.1892 | −3.8589 | −5.1937 | 0 / 0 |
| August 16–30 | Large-trader divergence | 237 | 7 | 3 | 2 | +11.8218 | +5.3483 | +2.1115 | 0 / 1 |
| August 16–30 | Deleveraging reversal | 52 | 1 | 0 | 1 | −5.1696 | −6.0970 | −6.5607 | 0 / 0 |
| September 16–30 | Position build | 47 | 0 | — | 0 | — | — | — | 0 / 0 |
| September 16–30 | Large-trader divergence | 148 | 0 | — | 0 | — | — | — | 0 / 0 |
| September 16–30 | Deleveraging reversal | 21 | 0 | — | 0 | — | — | — | 0 / 0 |

**Economic interpretation.** July large-trader divergence earned $11.1996 gross and paid $7.3973 in modeled commissions and $3.7613 in execution drag. August's $5.3483 base gain occurred across only two entry dates. Its adjusted lower day-bootstrap mean was −$0.7541 per basket. One unresolved exit suspended the August account, so the observed trades leave substantial selection uncertainty. July deleveraging reversal's two winners cannot establish repeatability, and its sole settled August basket lost $6.0970. Position build lost money in both periods that had fills.

**Why the final period generated no trades.** The illustrative account allowed 80% of $136.80, or $109.44, for margin. Across every September proposal, the four required three-contract notionals divided by five summed to $119.21–$150.17. This already exceeds the allocation before adding fee reserves or padded planning prices. Increasing capital, changing leverage or reducing contract sizes would constitute a different experiment.

#### Evidence, coverage and reproducibility

The two workbook checks used the pooled 30-minute records for IDs #1829, #3874 and #4885 and independently summed all 209 demo closes, commissions and gross-winner-to-net-loser conversions. These earlier outcomes motivated the 30-minute external features and the cost hurdle. None of those catalogue systems was copied or ranked as a Delta trade recommendation.

All 204 requested Binance public files passed the publisher's SHA-256 sidecar checks. They comprise 12 monthly five-minute USD-M kline files and 192 daily metrics files for four instruments, including warm-up. The four-symbol Delta tape hash is `155fa02c4fe6f3f26fcab1d14a21a733c3834da25cc1928481cc70142dd0b235`. Of 3,240 scheduled, funding-eligible portfolio decisions in each block, 2,040 July, 2,559 August and 2,627 September decisions had an active preceding Delta trade on every coin and complete histories. Missing Delta histories excluded 113, 61 and 57 decisions respectively. Inactive last bars accounted for the remaining exclusions. Every scheduled decision had complete external feature timestamps. Binance historical metrics have no contemporaneous local receipt timestamps. The replay leaves five minutes after the last kline closes as an assumed availability margin. Candle opens cannot establish synchronized executable size on Delta. [Source URLs and hashes](crypto-trader-skills/research/new-strategies/round6-manifest.json) · [Delta candle capture](crypto-trader-skills/research/new-strategies/round6-delta.json.gz)

The frozen rule hash before inspecting these evaluation windows was `b869ebc48f133c44e87e1d2b88ca8a8ec2d568c669374b02a0b6ad06d4e1bf3d`. Synthetic checks covered directional signs, declining versus rising open interest, and a peer timestamp mismatch. An independent decimal replay verified all 35 complete baskets and 140 legs against the underlying bars, including signed quantities, rounded stops and targets, adverse-first exits, commissions, execution drag, stress and maximum settled-equity drawdown. A separate calculation reproduced the binding September margin floor for every proposal. August dates overlap earlier BTC/ETH work and September partly overlaps the prior catalogue windows. The project cannot claim that those markets and dates were previously untouched. [Complete results](crypto-trader-skills/research/new-strategies/round6-results.json) · [Independent checks](crypto-trader-skills/research/new-strategies/round6_verify.py)

To reproduce from this directory, point the cache argument at a writable directory with space for the public archives. The checked-in Delta capture may be copied into that cache before collection. The four commands below register no orders.

```powershell
python -B round6_rules.py
python -B round6_inputs.py F:/codex-temp/round6-public
python -B round6_replay.py F:/codex-temp/round6-public F:/codex-temp/round6-recheck.json
python -B round6_verify.py F:/codex-temp/round6-public F:/codex-temp/round6-recheck.json
```

</details>

<details>
<summary>Round 6 public forward observation</summary>

Original file · [round6_live-report.md](crypto-trader-skills/research/new-strategies/round6_live-report.md)

The three frozen Round 6 signals are being evaluated once per five-minute close for 18 scheduled slots from **20:30 to 21:55 UTC on December 2, 2026**, equivalent to 02:00–03:25 India time on December 3. The observation uses Binance USD-M derivatives as external inputs and Delta India testnet as the venue for public prices, product terms and displayed depth. Each slot can report a direction for all four markets despite a funding, quote freshness, depth or margin veto. This study records public suggestions and eligibility. Filled basket count, win rate and realized P&L require actual orders and fills.

#### Mapping frozen inputs to the live feed

At the first slot, 20:30 UTC, all 16 Binance responses arrived 23.6 seconds before the decision. Each rule returned no signal. The 24 required Delta bars existed for each coin, but XRP's last bar had zero trade volume. Only XRP's book met the three-second freshness test. The decision was recorded 8.87 seconds after the scheduled close. The remaining 17 slots were pending at this checkpoint. [First-slot evidence](crypto-trader-skills/research/new-strategies/round6_live-first.json)

| Frozen input | Official public REST series | Units and label |
|---|---|---|
| Close, total volume and taker-buy volume | `/fapi/v1/klines` | USDT per coin, base coin, base coin. Kline timestamp is the interval opening instant. The close field is final only after the interval ends. |
| Open interest | `/futures/data/openInterestHist` | `sumOpenInterest` is quantity. Dividing the paired quote-value field by the quantity recovered between 99.86% and 100.09% of the contemporary coin price across calibration observations. |
| Top-trader position ratio | `/futures/data/topLongShortPositionRatio` | Dimensionless ratio of long to short positions among the top 20% of users by margin balance. Archive column `sum_toptrader_long_short_ratio`. |
| Global account ratio | `/futures/data/globalLongShortAccountRatio` | Dimensionless ratio of long to short account counts. Archive column `count_long_short_ratio`. |

The official REST reference identifies the exchange timestamp for each metric sample. It does not certify the exact aggregation interval, sampling instant within the interval, or publication delay. Each metric is treated as a timestamped observation. Its time label alone cannot establish when it became knowable. [Binance futures REST documentation](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data) · [Official Binance archive](https://github.com/binance/binance-public-data)

For seven consecutive December 1 UTC timestamps per market, the checked daily files and REST returned identical close, total base volume, taker-buy base volume and open interest on all four symbols. The position and account ratios tracked the exact archive timestamp more closely than either adjacent five-minute timestamp on every market. The maximum relative difference was 0.00251% for position ratios and 0.02544% for account ratios. A signal close to a frozen ratio threshold can therefore differ between feeds. Each of the eight archive ZIPs matched its publisher SHA-256. Seven timestamps per instrument establish sample agreement only. [Calibration and hashes](crypto-trader-skills/research/new-strategies/round6_live-calibration.json)

A public, independently timed probe at 20:25:53 UTC saw the 20:25 BTC top-position and BTC, ETH and XRP global-account observations before 20:30. Those values could not include the complete five minutes after their labels. Other symbols and open-interest responses still showed 20:20 at that observation. A second probe 19 seconds later gave the same pattern. By 20:26:58, the 20:25 open-interest values were also visible for BTC, SOL and XRP, alongside more ratio updates, while ETH open interest still carried the preceding label. First appearance could have occurred earlier. The bounded evaluator addresses variation in publication delay by retaining the actual pre-decision receipts. [Timed publication checks](crypto-trader-skills/research/new-strategies/round6_live-publication.json)

#### Decision and evidence rules

At 25 seconds before each scheduled slot, request exactly seven external stamps from 40 to 10 minutes before the slot. The newest five-minute kline closed five minutes before the decision. Require all four assets to have all four sources by the slot and compare overlapping decoded observations against previous receipts. Missing rows, clock errors, changed inputs, and cross-symbol mismatches are recorded. For the frozen signal, use the latest completed Delta trade close to weight each fixed three-contract position. An incomplete 24-bar Delta planning history, inactive final trade candle or late capture prevents a budget pass even when the direction can be computed.

After the close, request the current four Delta products and top-of-book prices and quantities. Require all four books to be no more than three seconds old when evaluated. Apply the existing four-product risk calculation using a $136.80 illustrative balance, zero prior daily loss, 80% maximum cash allocation, leverage up to 5×, $10 planned loss per leg, $30 combined daily cap and at least three displayed contracts on the side required for each leg. Check the hourly funding boundary through the ten-minute deadline. A passing diagnostic reserves that candidate's next ten minutes against overlapping suggestions. Actual cash, exposure, trading permissions and fills are unknown. The rounded public ratios and unavailable account information preclude an account-level execution claim.

The local run directory retains the immutable schedule, exact source requests, response measurement hashes, raw and normalized external observations, Delta candles, products, timestamped book prices and sizes, missing inputs, revisions and one receipt per recorded slot. The status reader replays the frozen directions and verifies input hashes. Missed slots stay missed.

Run `python -B round6_live_checks.py` for offline tests. Run `python -B round6_live_status.py F:/codex-temp/round6-live-forward-20261203` to read the current counts. To resume an interrupted registered collection, run `python -B round6_live.py F:/codex-temp/round6-live-forward-20261203` after ensuring the preceding collector has exited. [Frozen rule](crypto-trader-skills/research/new-strategies/round6_rules.py) · [Observer](crypto-trader-skills/research/new-strategies/round6_live.py) · [Offline checks](crypto-trader-skills/research/new-strategies/round6_live_checks.py)
#### Completed observation window

All 18 scheduled decisions from 20:30 to 21:55 UTC on December 2 were recorded. None of the three positioning rules generated a signal. The divergence rule met its directional conditions at 12 decisions, while trailing activity ranged from 2.98 to 12.91 bp and never cleared the registered 26.7 bp threshold. Each clock also lacked a full set of four sufficiently fresh Delta order books. Eleven clocks had a missing or inactive preceding Delta candle. These overlapping checks describe one market session.

No cohort entered the authorized account study. The authenticated Delta India demo account reported zero open positions and zero open or pending orders at the post-window check. There is no realized P&L or win-rate estimate for this study window. [All 18 public decision receipts and fingerprints](crypto-trader-skills/research/new-strategies/round6_live-final.json) · [Decision conditions](crypto-trader-skills/research/new-strategies/round6-gate-final.json)

</details>

<details>
<summary>Round 7 — a cost-aware state model for four-coin baskets</summary>

Original file · [round7-report.md](crypto-trader-skills/research/new-strategies/round7-report.md)

**The frozen policy failed both full chronological tests.** August had one settled basket, a $22.25 loss. October had 691 proposals and none passed pretrade planning. The nine-day November 23–December 1 replication produced two winners among four settled baskets and −$1.46 net. One unresolved XRP exit on November 23 suspended the simulated account for the remainder of that block. Its four closes therefore describe the opening day alone.

| UTC block in 2026 | Eligible clock slots | Observable states | Action proposals | Settled baskets | Wins | Gross USD | Fees USD | Execution drag USD | Base net USD | Stressed net USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| August 1–15 | 1,080 | 454 | 357 | 1 | 0 | −21.3780 | 0.5804 | 0.2951 | −22.2535 | −22.6912 |
| October 16–30 | 1,080 | 841 | 691 | 0 | — | — | — | — | — | — |
| November 23–December 1 | 648 | 447 | 337 | 4 | 2 | +1.7499 | 2.1295 | 1.0828 | −1.4624 | −3.0686 |

The August SOL leg entered at $84.116 and gapped through its stop to a modeled $76.993 exit. Its gross loss was $21.369. This illustrates why a $10 planned-loss ceiling cannot guarantee the realized loss of a three-contract leg. In the recent block one trade-print requirement failed at entry twice, once each on two separate basket proposals. No partial basket entered the settled account. Following the unresolved exit, 330 further proposals were recorded while the account was suspended. [Test results and unresolved paths](crypto-trader-skills/research/new-strategies/round7-results.json)

#### What the training data taught the model

The test used one fitted policy, trained on the May, June and July 1–15 Delta trade and mark archives. Eight states combined market direction, relative altcoin direction and unusual trade-to-mark premiums. Each state could select all long, all short, long the two majors versus short the two altcoins, the reverse, or no trade. The model used whole-day weighting and five days of shrinkage toward each action's pooled training result. It preferred the highest estimated base-net win probability among actions with positive shrunk stressed expectancy. [Registered thresholds and splits](crypto-trader-skills/research/new-strategies/round7-protocol.md)

There were 3,720 settled counterfactual action labels, with 60 from May, 2,064 from June and 1,596 from July. Several labels can represent different actions applied to the same market opportunity. The fitted policy chose all long in five states and stayed flat in the other three. Its selected training-state win estimates ranged from 25.9% to 44.0%. The fitted artifact hash was `43c7fa772fc45461ff8f1a72c60c94ba1599c05073fe91aabda8507fa6f65d87` before test collection. The deployment simulation applied the original cash, margin, four-contract-market and loss limits to each subsequent decision. [Frozen estimates and training coverage](crypto-trader-skills/research/new-strategies/round7-frozen.json)

**A handful of deadline prices distorted the estimated payoff.** The all-long training action had 929 labels on 34 dates. Its day-weighted mean stressed return was +54.51 bp while its median label was −25.32 bp. Five labels exceeded +200 bp after stress. The largest, +4,801.74 bp on the basket, came from a July 12 12:05 UTC entry whose SOL price moved from $76.77 to a $153.8839 deadline open. Under the shared five-minute engine, the opening price at the deadline closes the position if neither of the two preceding candles triggered its bracket. A price jump first appearing in the deadline candle can therefore produce an exit well beyond the nominal target. A live protective order and timed close could execute in a different order.

As a diagnostic after the test, clipping only positive training labels above +200 bp reduced the day-weighted all-long stressed mean to **−5.81 bp**. This sensitivity did not select another model, alter any reported trade, or change the registered gate. The archive supports a finding about sensitivity to rare testnet prints. It does not establish that those payouts were obtainable at size. [Independent tail and settlement checks](crypto-trader-skills/research/new-strategies/round7-verification.json)

#### Probability and verification

The Brier score measures squared error between a preassigned win probability and the actual binary result. Lower is better. In August the state estimate scored 0.1200 versus 0.1145 for the pooled same-action training estimate. In the recent block it scored 0.2924 versus 0.2761. October has no score. Neither comparison favors the state probabilities, and five settled observations across the experiment cannot establish calibration.

The raw eight-series test archive has SHA-256 `27e3d6bbd6a06087410c0985c9acb67c865028d44978a61b90ca427d374e856d`. Independent decimal checks reconstructed all five settled baskets and 20 legs, verified their pre-entry states and selected sides, and reproduced costs, stressed P&L, settled-equity drawdown and Brier scores. The dates are outside the model's training set but overlap other project research, including four-READY collection dates. The recent nine-day block cannot meet the ten-active-date requirement. No private exchange endpoints were called. [Full public test archive](crypto-trader-skills/research/new-strategies/round7-delta.json.gz) · [Verification program](crypto-trader-skills/research/new-strategies/round7_verify.py)

Run from this directory with a writable path for rechecks. The retained full input is sufficient for both test scoring and verification.

```powershell
python -B round7_model.py
python -B round7_replay.py train delta-round2.json.gz F:/codex-temp/round7-model-recheck.json
python -B round7_replay.py score F:/codex-temp/round7-model-recheck.json round7-delta.json.gz F:/codex-temp/round7-results-recheck.json
python -B round7_verify.py delta-round2.json.gz round7-delta.json.gz F:/codex-temp/round7-model-recheck.json F:/codex-temp/round7-results-recheck.json F:/codex-temp/round7-verification-recheck.json
```

</details>

<details>
<summary>R8 passive entry and profit exit</summary>

Original file · [round8-readout.md](crypto-trader-skills/research/new-strategies/round8-readout.md)

The four-coin research rule entered zero historical baskets. The November archive lacked individual trades. On the December pre-registration tape, BTC's exchange quote missed the three-second age limit at one required endpoint of each decision. No historical win rate or net return per filled basket can be estimated.

| Historical UTC decision on 2 December | BTC quote that exceeded three seconds | Age by exchange clock |
| --- | --- | ---: |
| 19:30 | Current | 3.994 s |
| 19:45 | One minute earlier | 3.499 s |
| 20:00 | Current | 5.010 s |

ETH, SOL and XRP had eligible quotes at both endpoints of all three historical decisions. Across 23 November archive chunks, the inventory found 65,885 book updates, 32,954 marks, 34,064 candles and zero individual trade prints. Passive entry and exit depend on the aggressor's side, trade price and size, which those archived candles cannot supply. [Archive inventory](crypto-trader-skills/research/new-strategies/round8-old-archive.json)

The first preregistered forward decision, 20:15 UTC, also produced zero baskets. The last BTC and ETH top-of-book messages had arrived just 53 ms and 60 ms earlier, but the underlying venue books were 3.504 s and 6.481 s old. SOL and XRP met both endpoint requirements. An independent pass over the sealed raw rows reproduced the venue ages. Across the three historical and first forward clock there were zero submissions, fill proxies, timed liquidations, or realized trades. The win rate and average trade P&L are undefined. [Forward evidence](crypto-trader-skills/research/new-strategies/round8-results.json)

**The second prospective clock produced one unresolved entry proposal.** At 20:30 UTC the one-minute midpoint moves were −7.150 bp ETH, −4.726 bp BTC, −4.142 bp SOL and 0.000 bp XRP. All four quotes passed the illustrative budget and 250 ms activation check. The model posted BTC and ETH bids at $59,742.50 and $1,677.10, with SOL and XRP offers at $73.616 and $0.9425, three contracts each. At 20:30:02 UTC ETH's book first failed the freshness/continuity check. By then the tape had demonstrated zero entry contracts by strict trade-through. What happened to the modeled resting quotes afterward is unknown. The original capture ended 194.418 seconds after that decision, before a potential ten-minute exit. The successor recording has a different connection. Across both forward clocks there was one proposal, one unresolved entry, zero settled baskets, and zero Delta account orders. No base or stressed P&L can be assigned. [Final first-archive results](crypto-trader-skills/research/new-strategies/round8-results.json)

The frozen rule attempts three contracts per symbol and ranks four recent midpoint changes, buying two laggards and selling two leaders when dispersion is at least 5 bp. A passive entry or profit exit needs a sufficiently large opposing trade strictly through the posted price. Resting queue position, actual order arrival and exchange acknowledgments are unobserved. A 250 ms delay, fee model and crossing costs quantify assumptions. The 1% stop uses the liquidation-side quote on a one-second grid and may miss within-second excursions. The shared ten-minute liquidation uses the exact earliest fill plus 600 seconds. [Frozen protocol](crypto-trader-skills/research/new-strategies/r8-protocol.md) · [Replay](crypto-trader-skills/research/new-strategies/r8_replay.py)

Delta identifies buyer maker/taker role and provides separate trade occurrence, publication and top-book update timestamps. A recently received quote can therefore have an old exchange timestamp. The published maximum update interval for unchanged L1 data is five seconds, longer than this research rule's three-second freshness limit. [Delta public feed specification](https://docs.delta.exchange/#websocket-feed)

The offline checks exercised wrong-side and at-touch prints, late order activation, partial entry cancellation and taker cleanup, two partial profit-exit paths, the first-fill shared deadline, unobservable exits, protective stops and budget vetoes. [Checks](crypto-trader-skills/research/new-strategies/r8_checks.py) · [Sealed run results](crypto-trader-skills/research/new-strategies/round8-results.json)

#### Successor recording at 20:45 UTC

The registered account remained blocked by its unresolved 20:30 proposal. The first successor message was received at 20:33:20.220 UTC, 5.802 seconds after the predecessor's last message. The new recorder reused connection number 1 in a separate run. Its observations cannot determine whether any predecessor quotes filled or remained open.

A separately initialized flat diagnostic also had no 20:45 entry. BTC's latest book arrived 79 ms before the decision, but its exchange timestamp was 4.644282 seconds old, over the frozen three-second maximum. BTC passed at the earlier endpoint. ETH, SOL and XRP passed at both endpoints. The independent raw-data audit agreed with the frozen replay for every symbol, so no model returns or win rate arise from this slot.

Four sealed successor chunks contained 41,858 observations through 20:49:59.913 UTC, including 39,772 book updates and 93 trades. Compressed and expanded hashes, declared row counts and the local observation sequence all matched. The original protocol, replay and product metadata fingerprints matched the predecessor result. The recorder's sequence establishes local file completeness within this segment. The public exchange feed provides no proof of every venue-side event. [Successor evidence](crypto-trader-skills/research/new-strategies/round8-successor.json) · [Independent audit](crypto-trader-skills/research/new-strategies/r8_successor.py) · [Audit checks](crypto-trader-skills/research/new-strategies/r8_successor_checks.py)

</details>

<details>
<summary>Round 9 · CPI and jobs release continuation</summary>

Original file · [round9-report.md](crypto-trader-skills/research/new-strategies/round9-report.md)

**The first five minutes moved more on release days, but entering afterward lost money in both periods.** On the 16 dates with complete paired mark observations, the event's four-coin median absolute move exceeded its control on 12. Only four event baskets had complete, affordable modeled outcomes. Their combined gross was −$1.22. After $2.21 of estimated fees and $1.12 of execution drag, net was −$4.55. One basket earned a cent. The August 7 basket has an unknown outcome and contributes nothing to these settled-only totals. The evidence does not support positive expectancy or promotion.

| Fixed-capital result | January–June | July–December 2 |
|---|---:|---:|
| Verified releases | 12 | 10 |
| All eight decision inputs present and trades active | 5 | 9 |
| Signals | 3 | 5 |
| Minimum-margin vetoes | 0 | 3 |
| Opened with unresolved exit | 0 | 1 |
| Settled baskets / net winners | 3 / 1 | 1 / 0 |
| Gross | −$1.30 | +$0.08 |
| Fees / assumed execution drag | $1.64 / $0.84 | $0.57 / $0.29 |
| Net / stressed net | −$3.78 / −$5.02 | −$0.77 / −$1.20 |
| Mean net per settled event basket | −$1.26 | −$0.77 |
| Paired settled controls / mean control net | 3 / −$2.11 | 1 / −$0.25 |
| Mean paired event less control net | +$0.85 | −$0.52 |
| Dates with all four marks on event and control | 6 | 10 |
| Median first-five-minute motion, event / control | 22.19 / 10.10 bp | 31.44 / 14.25 bp |
| Event motion greater than control | 4 of 6 | 8 of 10 |

The return comparison uses the event's direction for all four legs on a previous same-weekday, same-Eastern-clock day. Other news could occur on a control day. Removing control dates that themselves had an enrolled release produced two shared controls for the motion analysis, March 27 and August 28. The 16 motion comparisons are dependent. The four settled return pairs each use a distinct control day. The rule required ten settled pairs in each period. Neither reached that minimum.

#### Verified clock and historical scope

The BLS archives contained eleven eligible CPI releases and eleven Employment Situation releases, including January releases for December 2025. Each individual bulletin gave an 8:30 a.m. Eastern embargo time. Employment and CPI dates in February were February 11 and 13 respectively. July employment was released on Thursday, July 2. The March 11 and November 6 releases fell across a daylight-saving clock change from their controls, so their UTC times differ by one hour from the matched prior week. The study uses the official embargo clock. Actual wire delivery and exchange reaction timestamps were unavailable. The full 22-row register stores each individual official URL and the verified header. [BLS CPI archive](https://www.bls.gov/bls/news-release/cpi.htm) · [BLS employment archive](https://www.bls.gov/bls/news-release/empsit.htm) · [Release register](crypto-trader-skills/research/new-strategies/round9-bls.json)

The public Delta India testnet capture covers 42 distinct twenty-minute windows with 940 of 1,344 possible five-minute trade and mark candles. None of the six January–March release windows had the initial four marks or trades. XRP's May 8 opening signal bar and all four July 14 opening trade bars were missing. Retaining the dates in the denominator gives 14 evaluable releases out of 22. These historical periods overlap earlier work. The fixed later split is a chronological test on reused history. [Public Delta candle endpoint](https://cdn-ind.testnet.deltaex.org/v2/history/candles) · [Raw capture](crypto-trader-skills/research/new-strategies/round9-delta.json.gz) · [Frozen design](crypto-trader-skills/research/new-strategies/round9-protocol.md)

#### Eight trigger decisions

| Release date | Event | Four-leg side | Modeled event net or disposition | Matched control net or disposition |
|---|---|---|---:|---:|
| April 3 | Employment | Short | +$0.01 | −$4.01 |
| June 5 | Employment | Short | −$2.66 | −$0.72 |
| June 10 | CPI | Long | −$1.13 | −$1.61 |
| July 2 | Employment | Short | −$0.77 | −$0.25 |
| August 7 | Employment | Short | SOL exit unobservable | Trade input unavailable |
| September 4 | Employment | Short | $125.38 minimum margin | Planning veto |
| September 11 | CPI | Long | $124.09 minimum margin | Planning veto |
| November 10 | CPI | Short | $109.50 minimum margin | Planning veto |

The margin allowance was $109.44 on $136.80 fixed cash, four markets with three contracts each. The November event exceeded it by just over six cents. The four settled baskets used modeled planning margin of $99.83–$108.15 and combined planned loss of $7.51–$8.39. No account balance, position or actual fill was involved. On August 7 SOL traded in the entry and next five-minute bars but recorded zero volume in the deadline bar. The other three exits cannot determine the complete basket outcome. [Event-level records and leg cash flows](crypto-trader-skills/research/new-strategies/round9-results.json)

The entry and deadline prices use trade-candle opens. Trade volume anywhere within a five-minute candle only establishes trading somewhere in that interval. Candle opens do not establish simultaneous quotes, an immediate fill of three contracts, available size, or a timely ten-minute close. The mark depends in part on local market behavior. Costs and instrument metadata are modeled using the fixed November 18 product snapshot across dates. Results use a fresh cash illustration per release, so totals sum observations and cannot describe the drawdown of a continuously running account.

#### Reproduction

From this directory, run `python -B round9_replay.py` for the event records and `python -B round9_verify.py` for the offline checks. The checks cover DST and control collisions, direction confirmation, the exact cost threshold, missing/zero-volume inputs, source replay, and independent settlement arithmetic for every leg of all eight settled event/control baskets. The capture SHA-256 is `5735f6e29bb6d6f764af64d48ceaa763b5396291acd4fbea52d6b658c75e2b53`. The results record input and model version hashes. [Replay](crypto-trader-skills/research/new-strategies/round9_replay.py) · [Collector](crypto-trader-skills/research/new-strategies/round9_collect.py) · [Checks](crypto-trader-skills/research/new-strategies/round9_verify.py)

For Windows Python environments without an IANA time-zone database, install the verified `tzdata==2025.1` package to reproduce the New York release and control clocks. The research uses the Eastern time shown in each publisher header.

</details>

<details>
<summary>Earlier-day price movement as a four-coin entry screen</summary>

Original file · [seasonal_room_readout.md](crypto-trader-skills/research/new-strategies/seasonal_room_readout.md)

Across ten later dates, the frozen screen identified hours in which prices more often moved far enough to cover costs. It did not establish a profitable direction. The Delta demo model could enter neither of the two residual signals it retained. On production prices those two modeled baskets earned **$0.066 after base costs** and **lost $0.735 under stressed costs**.

The screen used only November 11–20 to estimate movement at each exact UTC minute. Seven of 72 offsets passed. They were 02:05, 14:35, 15:05, 15:35, 17:20, 17:35 and 23:05 UTC. Those same times were applied without updates on November 22–December 1. The project had previously studied these dates. Only the new screen was frozen before testing.

| Outcome using all four mark open-to-open moves | Selected (70 clocks) | Outside screen (650 clocks) |
|---|---:|---:|
| Demo, maximum move above base costs | 36/70 (51.4%) | 196/650 (30.2%) |
| Demo, maximum move above stressed costs | 24/70 (34.3%) | 99/650 (15.2%) |
| Production, maximum move above base costs | 39/70 (55.7%) | 223/650 (34.3%) |
| Production, maximum move above stressed costs | 27/70 (38.6%) | 116/650 (17.8%) |

These ceilings grant advance knowledge of all four subsequent directions. The actual rule had to choose its directions with information available at entry. Candles cannot establish executable depth or a fill. The standalone model allocates fresh capital to each offer.

| Historical model | Offers | Settled | Net wins | Before costs | Fees | Execution allowance | After costs | Stressed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Demo residual | 12 | 2 | 1 | −$2.39 | $1.07 | $0.55 | −$4.01 | −$4.82 |
| Demo residual with screen | 2 | 0 | — | — | — | — | — | — |
| Demo always-long | 720 | 54 | 13 | $3.34 | $28.51 | $14.50 | −$39.67 | −$61.18 |
| Demo always-long with screen | 70 | 10 | 4 | −$5.91 | $5.22 | $2.65 | −$13.78 | −$17.71 |
| Production residual | 12 | 12 | 3 | $5.78 | $6.36 | $3.24 | −$3.82 | −$8.62 |
| Production residual with screen | 2 | 2 | 1 | $1.67 | $1.06 | $0.54 | $0.07 | −$0.74 |
| Production reverse at these same two decisions | 2 | 2 | 0 | −$1.67 | $1.06 | $0.54 | −$3.27 | −$4.07 |
| Production always-long | 720 | 619 | 109 | −$32.00 | $326.93 | $166.23 | −$525.16 | −$771.74 |
| Production always-long with screen | 70 | 62 | 13 | −$20.78 | $32.71 | $16.63 | −$70.13 | −$94.80 |

The chronological production residual model measured the same two screened settlements with $0.62 maximum drawdown. The unrestricted residual had $3.82 drawdown. On demo, both screened clocks lacked active prior trades, leaving equity flat. All four always-long chronological accounts stopped at their first entered basket with an unknown exit; their terminal return and drawdown remain unknown. The two residual settlements give little evidence on future win probability.

An independent implementation reproduced all 720 decisions, exact seasonal medians, both venues' hindsight counts, each known basket settlement, fees, stress, and chronological statuses. Run `python -B seasonal_room.py` and `python -B seasonal_room_checks.py` from this directory. Adding `--raw` to the checker compares captured Delta venue responses against cached originals. [Frozen rule](crypto-trader-skills/research/new-strategies/seasonal_room_protocol.md) · [Results and per-clock evidence](crypto-trader-skills/research/new-strategies/seasonal_room_results.json.gz)

</details>

<details>
<summary>July and August transfer of the seasonal four-coin screen</summary>

Original file · [seasonal_room_transfer_readout.md](crypto-trader-skills/research/new-strategies/seasonal_room_transfer_readout.md)

The earlier-day screen kept **zero of 24 residual signals** in two additional ten-day evaluation windows. It kept 2 of 12 in the November study. Across 30 evaluation days the resulting rule produced no native demo settlements. Its two modeled production settlements both occurred in November and earned $0.066 at base costs, losing $0.735 under cost stress. There is insufficient evidence to estimate its win probability for trading. [November results](crypto-trader-skills/research/new-strategies/seasonal_room_readout.md)

| Evaluation dates (UTC) | Passing intraday offsets | Later clock opportunities retained | Original residual offers | Gated residual offers |
|---|---:|---:|---:|---:|
| July 11–20 | 1/72, 15:20 UTC | 10/720 | 9 | 0 |
| August 11–20 | 0/72 | 0/720 | 15 | 0 |

July 1–10 and August 1–10 separately supplied the same-time-of-day medians. For each month four official Binance USD-M minute archives passed their published checksums. The ten later days contributed no prices to their respective screen. All 1,440 later clocks had the eight endpoint marks across the two venues. With perfect direction chosen after the move, 3/10 July selected production endpoints could cover stressed costs, versus 58/710 outside. Native demo counts were 3/10 and 61/710. In August, all 36/720 stressed-cost-capable production endpoints and 40/720 demo endpoints were outside the screen. A price move can cover costs even when recent training days at that time were quiet.

| Original residual, independent offered baskets | Settlements | Wins | Gross | Fees | Execution allowance | Net | Stressed net | Chronological max drawdown |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| July demo | 0/9 | — | — | — | — | — | — | Unknown |
| July production | 8/9 | 0 | −$0.40 | $4.52 | $2.30 | −$7.22 | −$10.64 | $7.22 |
| August demo | 1/15 | 0 | −$0.59 | $0.58 | $0.29 | −$1.46 | −$1.90 | $1.46 |
| August production | 10/15 | 0 | $1.55 | $5.64 | $2.87 | −$6.96 | −$11.22 | $6.96 |

Declining all residual offers avoided $14.18 of modeled production losses across the two periods. Every July/August comparison of the gated residual against same-clock long or reverse has denominator zero. On demo, one July entry had an unknown exit, so its total avoided loss or profit is unknown. The gated always-long control did have ten July offers. Its production model won 3/10 for −$2.43 net and −$6.71 stressed. Its demo model settled only one of ten, earning $2.07 net and $1.64 stressed. The August screen gave this control no opportunities.

The eight July production residual losses were concentrated on July 18 (two, −$1.52) and July 19 (six, −$5.70). August's ten were concentrated on August 12 (four, −$2.76), 13 (four, −$3.07), 16 (one, −$0.83) and 18 (one, −$0.29). The August 20 residual generated two offers and neither settled. The small number of dates and empty filtered groups preclude a reliable trade-level or day-level profitability interval.

The portable results retain every calendar day and arm, costs, independent and chronological results, inactive entry and unobservable exit states, and per-clock settlement. An independent replay reproduced all earlier-day medians and 1,440 later classifications, both venues' marks and the modeled outcomes. Run `python -B seasonal_room_transfer.py` and `python -B seasonal_room_checks.py 07 08` in this directory. Add `--raw` to the checker to compare saved venue inputs with the original response cache and training inputs with the official Binance archives. [Registration](crypto-trader-skills/research/new-strategies/seasonal_room_transfer_protocol.md) · [July results](crypto-trader-skills/research/new-strategies/seasonal_room_07_results.json.gz) · [August results](crypto-trader-skills/research/new-strategies/seasonal_room_08_results.json.gz)

</details>

<details>
<summary>Did the strongest closes outperform after a common shock?</summary>

Original file · [shock_recovery_readout.md](crypto-trader-skills/research/new-strategies/shock_recovery_readout.md)

Among 1,440 scheduled observations, 45 met the frozen shock-and-recovery conditions. Public production trade data priced 44 four-coin baskets. Three made money after costs (6.8%), and base modeled net was **−$35.86**. Seven complete testnet baskets all lost money. The recovery ranking did not produce an edge sufficient to pay trading costs on either venue in either block. The candidate stays outside the demo loop. [Frozen rule and workbook motivation](crypto-trader-skills/research/new-strategies/shock_recovery_protocol.md) · [Individual decisions](crypto-trader-skills/research/new-strategies/shock_recovery_results.json)

All four coins first had to move in the same direction over fifteen minutes, with a median move greater than 17.8 bp. We then watched the following five minutes. Two coins needed to close above the midpoint of their own mark-price range and two below. The first pair went long and the second short, three contracts per coin. The final input minute ended sixty seconds before the decision. Both venues used identical directions from the public testnet marks; pricing and liquidity were assessed separately. This uses the composition of the response to a common shock, extending the workbook investigation beyond the original all-long, relative-return extrapolation and buyer-volume rules.

| Independent opportunity result | Nov 11–20 demo | Nov 11–20 production | Nov 22–Dec 1 demo | Nov 22–Dec 1 production |
|---|---:|---:|---:|---:|
| Signals from 720 clocks per block | 28 | 28 | 17 | 17 |
| Entered baskets lacking a measurable exit | 6 | 1 | 1 | 0 |
| Inactive prior trades or insufficient entry volume | 16 | 0 | 15 | 0 |
| Fully priced baskets | 6 | 27 | 1 | 17 |
| Positive after costs | 0 | 2 | 0 | 1 |
| Gross P&L | +$0.46 | +$0.86 | −$1.00 | −$0.12 |
| Commissions plus added execution cost | $4.97 | $23.12 | $0.79 | $13.47 |
| Base net | −$4.51 | −$22.27 | −$1.79 | −$13.59 |
| Net at 1.5× costs | −$7.00 | −$33.83 | −$2.18 | −$20.32 |

Across the 27 jointly priced first-block production opportunities, candidate, always-long and reversed directions returned −$22.27, −$32.41 and −$23.98, respectively. In the second block the corresponding 17 outcomes were −$13.59, −$5.45 and −$13.51. The controls were scored at the same candidate admission times. On all eligible testnet marks, average costed ten-minute P&L after a qualifying shock was −$0.815 and −$0.816 in the two blocks. For otherwise eligible range splits without a qualifying shock, averages were −$0.851 (45 clocks) and −$0.737 (56 clocks). The shock condition's modest relative advantage in the first block reversed in the second.

The chronological account model started with $136.80 per venue and block, allowed up to 5× leverage and 80% combined margin, and checked a $10 planned per-leg loss and $30 daily loss allowance. The model used 1% stops, 2% targets, a ten-minute deadline, and requisite volume in both selected trade minutes. The first testnet block closed two baskets at −$1.66 before an unresolved exit. The second had no complete close before suspension. The first production account closed 14 baskets at −$10.98, had one planning veto and then suspended on an unknown exit. None of these three accounts has a known terminal result. The second production account has a known ending result: 17 closes, **−$13.59 terminal net and $13.59 maximum close-to-close drawdown**.

Both blocks have been used in earlier project research, and the same periods and conditions on two venues do not constitute four independent trials. Native tick sizes were applied, particularly BTC at $0.10 on testnet versus $0.50 in production. Contract quantities matched. The historical traded-minute volumes cannot establish the order-book depth present at the minute open. The independent verifier rebuilt all 1,440 classifications, including the one-minute information cutoff, and checked 1,140 candidate/control leg outcomes (including missing prices), fees, reserved risk and chronological drawdown. No orders were sent. [Public input receipts](crypto-trader-skills/research/new-strategies/shock_recovery_inputs.json.gz) · [Independent verifier](crypto-trader-skills/research/new-strategies/shock_recovery_verify.py)

</details>

<details>
<summary>Can catalogue rules 1482 and 4623 support a ten-minute Delta trade?</summary>

Original file · [source-transfer.md](crypto-trader-skills/research/new-strategies/source-transfer.md)

Both passed the earlier pooled screen for at least 30 closes per selection window, positive net under increased costs and zero unsettled positions. Their original fills used changing equity-based quantities. Six fixed-size transfer diagnostics below all lost after costs. These two existing public strategies therefore provide source hypotheses, with no verified edge for three-contract demo orders. [Workbook screen](crypto-trader-skills/research/workbook-analysis-2026-12-03.md)

#### What the source actually does

**1482 · Dynamic Envelope Moving Average.** The default anchor is the five-bar simple average of OHLC4. It places resting buys 5%, 10% and 15% below the anchor and sells at the corresponding distances above it. Each active rung uses one third of strategy equity divided by limit price. A moving limit at the anchor exits the position. The source declares 1,000 initial capital and allows pyramiding. Its FMZ comment specifies Binance BTC perpetual on a one-hour chart with a 15-minute base, 5 January to 4 February 2024. The catalogue simulation ran on 15-minute Delta trade candles. A five-minute wick at the old limit is insufficient evidence that our own order would fill. [Pinned source, lines 164–245](https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/动态包络均线策略Dynamic-Envelope-Moving-Average-Strategy.md#L164-L245) · [Recorded replay](crypto-trader-skills/research/delta-pinets-catalogue.json)

**4623 · Martingale Strategy with Expanded Moving Average Range.** The first entry buys when the close is more than 1% below the lower of the unequal 55- and 89-bar EMAs. The optional RSI and stochastic filters default to off. Initial units are equity divided by 32 times close. The next order adds the current position size at 2% below average entry. Further adds use 4% below average while open lots are below six. The profit limit is the average entry plus 3% divided by open-lot count. The source's strategy declaration is commented out; the catalogue used an implicit declaration. Its date helper always returns true, and a separate active instruction requests a market close on every bar after the default finish on 1 January 2020. That condition was true throughout the catalogue replay. The FMZ source comment specifies 2 October to 1 November 2023 on Binance BTC perpetual, one-hour chart and 15-minute base. The catalogue used a 15-minute Delta replay. [Pinned source, lines 164–225](https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/拓宽均线区间的马丁格尔止损炒股策略Martingale-Strategy-with-Expanded-Moving-Average-Range-for-Stock-Trading.md#L164-L225) · [Compatibility record](crypto-trader-skills/research/delta-pine-compatibility.json)

##### Catalogue evidence

Reference spans 23 September–20 October 2026 IST inclusive. Later spans 21 October–3 November 2026 IST inclusive. Both periods contributed to member selection. A pooled row sums the two single-asset tests. Stressed net subtracts an extra 50% of recorded fees and execution cost. The numbers are USD on the catalogue's own exposure.

| Rule | Period | Net wins / closes | BTC net | ETH net | Pooled net | Pooled stressed net |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1482 | Reference | 77 / 109 | 600.68 | 220,115.92 | 220,716.60 | 219,149.72 |
| 1482 | Later | 20 / 36 | 28,643.63 | −11.11 | 28,632.52 | 28,466.38 |
| 4623 | Reference | 54 / 272 | −45.35 | 337.18 | 291.83 | 214.21 |
| 4623 | Later | 35 / 164 | 166.47 | −46.69 | 119.77 | 73.82 |

The dominant asset flips in both rules. For 1482 the unusually large dollar gain belongs to the simulated compounding and limit-fill model. For 4623 the pooled positive P&L coexists with less than 22% net wins in both periods. Both source files matched the catalogue's full-document SHA-256 hashes on download. 1482 begins `782b0ba41795c309` and 4623 begins `f14513a007a62891`.

#### Fixed-size transfer diagnostics

An independent [read-only reproduction](crypto-trader-skills/research/new-strategies/catalogue_pair_check.py) checked the published workbook digest. Of 16,002 matching configurations, 6,399 had at least 30 closes in each period. Among those, 67 were net positive in both periods, 27 remained positive under higher costs and 11 of the 67 had zero unsettled exposure in both periods. Exactly the two pooled rows above met both the cost and settlement conditions. The after-cost realized-close drawdowns for #1482 were $2,679.11 and $55.10, in window order. The figures for #4623 were $152.80 and $64.12. Run `python -B catalogue_pair_check.py` to reproduce both identities, figures and screen counts.

Neither source defines a joint BTC/ETH/SOL/XRP entry, executable size for four simultaneous legs, or partial-basket cleanup. Independently pooling BTC and ETH supplies no evidence about those requirements. A position forced out ten minutes after entry can expire before the next completed original 15-minute bar. The envelope levels and EMA pullback can be computed causally from completed bars, but a fixed three-contract cap changes what happens afterward. For #1482 the cap replaces three equity-sized, independently resting levels. For #4623 a three-contract first fill leaves no capacity for the adverse-move doubling that controls its average entry and profit target. The diagnostics below retained only their entry ideas, and did not test four-coin simultaneity.

The following rules were specified before running these two adaptations. The August and November tapes had already been used in round 1. Thus they can diagnose transfer failure. Fresh confirmatory data would be needed for a favorable finding. The original September–October selection periods do not overlap these three diagnostic blocks.

- **1482 adaptation** uses the immediately preceding five completed five-minute OHLC4 values for its simple average. A just-completed positive-volume bar touching exactly one of the first ±5% limits signals a fade at the next traded bar's open. A simultaneous touch of both sides gives no signal. The backtest assigns no resting-order fill at the touch.
- **4623 adaptation** buys on the first positive-volume bar of a fresh move below 99% of the smaller unequal EMA. It detects a false-to-true transition in the eligibility condition. Seed each EMA with the first close after the start or a missing timestamp, update on every available contiguous candle, and allow transitions after 178 completed warm-up bars. Fix quantity; remove averaging and the original date-close condition.
- Both use the common three-contract, ten-minute simulator with hourly funding-boundary exclusions, 1% stop, 2% target, 5.9 bp fee and 3 bp drag each side. USD drawdown is on combined settled BTC and ETH trades. Replay reads the corresponding block's one-day warm-up and discards the entry when the next bar has no observed trade. Risk, portfolio chronology and daily limits use the shared runner. [Protocol](crypto-trader-skills/research/new-strategies/protocol.md) · [Delta input](crypto-trader-skills/research/new-strategies/delta-round1.json.gz) · [Runner at analysis, SHA-256 prefix 8976f136e0a2](crypto-trader-skills/research/new-strategies/replay.py)

| Adaptation | 2026 block (UTC) | Wins / settled | Gross USD | Net USD | Stressed net USD | Drawdown USD |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1482 | Aug 1–15 | 26 / 95 | −16.25 | −49.17 | −65.62 | 70.44 |
| 1482 | Aug 16–31 | 12 / 60 | −35.17 | −58.66 | −70.40 | 62.36 |
| 1482 | Nov 4–18 | 4 / 20 | −4.56 | −8.18 | −10.00 | 8.18 |
| 4623 | Aug 1–15 | 13 / 29 | −11.75 | −20.56 | −24.97 | 49.10 |
| 4623 | Aug 16–31 | 27 / 66 | +6.58 | −14.86 | −25.58 | 35.93 |
| 4623 | Nov 4–18 | 27 / 72 | +4.86 | −9.03 | −15.98 | 10.52 |

One additional 4623 August 16–31 entry lacked a trade price. Drawdown can span multiple days and exceed the daily stop. All six blocks had zero unresolved triggered exits. These rules entered quote-independent candle models; no account order was sent.

#### Independent round 2 check

An independent calculation checked every recorded local-premium entry against lagged trade/mark closes, positive traded volume and hour-boundary eligibility. Four product unit sizes were applied directly to raw entry/exit prices to reconcile gross, fees, execution drag, net and win counts for all eight settled positions. May had 0/6 wins and −$7.86620915, June 0/1 and −$0.57630038, and July 1/1 and +$0.02102187. July also has one triggered position with unobservable exit. The reference is the public mark, and the simulated entry and exit use traded prices. [Round 2 evidence](crypto-trader-skills/research/new-strategies/round2.json)

</details>

<details>
<summary>Did streaming quotes rescue a four-coin R6 decision?</summary>

Original file · [stream_feasibility.md](crypto-trader-skills/research/new-strategies/stream_feasibility.md)

**No registered trade became eligible.** The four-coin divergence rule produced zero signals at the 18 scheduled decisions on December 3, 2026. Seven decisions also had a simultaneous public Delta testnet order-book stream. Keeping each usable REST quote and replacing each failed leg with an already-received streaming quote recovered zero of 19 failed legs. [Decision results](crypto-trader-skills/research/new-strategies/stream_feasibility_results.json)

| UTC decision | Fresh, deep REST legs | Eligible streaming legs | Complete combined basket | Divergence signal |
|---|---:|---:|---|---|
| 03:10 | 0 | 0 | No | No |
| 03:15 | 2 | 0 | No | No |
| 03:20 | 1 | 0 | No | No |
| 03:25 | 2 | 0 | No | No |
| 03:30 | 1 | 0 | No | No |
| 03:35 | 2 | 0 | No | No |
| 03:40 | 1 | 0 | No | No |

At each original decision instant, the comparison uses the latest streaming snapshot already received for BTCUSD, ETHUSD, SOLUSD and XRPUSD. It requires a positive spread, at least three contracts on both sides, an ordered book, a local receipt since the scheduled clock, and a maximum three-second age. It also requires the exchange update, exchange publication, local receipt and decision timestamps to be ordered. An update in the same local millisecond as the decision would be ambiguous and ineligible. The first eleven scheduled decisions preceded the stream. They contribute to the signal count only. [Portable raw evidence](crypto-trader-skills/research/new-strategies/stream_feasibility_evidence.json.gz)

All 28 latest streaming books displayed enough size. Fifteen passed the three-second decision-age test with all three timestamps at or before the decision. On all 28, exchange publication time was **92.655–123.885 milliseconds later than local receipt time**. That discrepancy prevents verification of the required clock order. It does not by itself measure network latency. The opportunity count therefore stays zero under the frozen rule. There were no account fills or measured trading returns.

Run `python -B stream_feasibility.py` from this directory to replay the saved evidence and compare every result with the published JSON. The archive includes all 18 raw R6 decisions, contiguous native message slices bracketing the seven cutoffs, the observed socket controls, and the hash of the original capture prefix. The replay verifies the registered schedule, original market inputs and divergence rule separately from liquidity. [Replay](crypto-trader-skills/research/new-strategies/stream_feasibility.py)

</details>

<details>
<summary>Can the Delta testnet book clock be calibrated?</summary>

Original file · [time_calibration_report.md](crypto-trader-skills/research/new-strategies/time_calibration_report.md)

**The current public observations establish a one-sided bound.** On December 3, 2026, between 03:02:35 and 03:02:45 UTC, four short connections to Delta India's public testnet socket collected 48 distinct BTC book updates. In 46, Delta's publication timestamp was ahead of the host's recorded receipt. The differences ranged from −32.346 to +90.603 ms, with a median of +86.803 ms. [Recorded public messages and local clocks](crypto-trader-skills/research/new-strategies/time_calibration_sample.json)

For an update published before its receipt, publication timestamp minus local receipt equals publisher-minus-local clock offset minus delivery delay. Assuming a stable offset during these ten seconds, accurate publication stamps and nonnegative delivery delay, allowing a millisecond for local timestamp truncation gives a lower bound of **+89.603 ms** on this publisher's offset. The book samples provide no upper bound on that delivery delay. A current point correction cannot be identified. The observed spread of wall-clock elapsed time minus monotonic elapsed time was 0.961 ms across the sample. This checks for a local clock jump during capture. [Calculation](crypto-trader-skills/research/new-strategies/time_calibration_verify.py)

| Independent measurement | Observed result | Clock identified |
|---|---|---|
| Application ping on each Delta connection | Four pongs carried only a message type. Round-trip times were 167.758–202.730 ms. | Elapsed path time, with no server timestamp. |
| Delta system-status snapshot after subscription | All four returned the same timestamp, December 1 at 11:36:15.252360 UTC. | A timestamp associated with an earlier state snapshot. It preceded the four requests by about 39.4 hours. |
| Eight successful public Delta testnet HTTP responses | Date-header intervals intersected at −918 to +508 ms. | Conditional estimate for the HTTP service or intermediary that generated the whole-second Date header. |
| Eight successful Bybit public time requests | The server-minus-local intervals intersected at +94.773 to +269.571 ms. | Bybit's REST server clock during this sample. Its offset relative to Delta's publisher is unknown. |

The HTTP intervals assume a stable clock and a response timestamp generated between local sending and receiving. For Delta's whole-second header, the calculation allows ±1 second around the printed time rather than assuming truncation. HTTP cache hits or nonzero reported age are excluded. For Bybit the source supplies a timestamp in nanoseconds. All eight values increased. Neither interval certifies an upper bound for Delta's book publisher. The Delta socket documents a pong without a server time, a system-status snapshot on subscription, and distinct book publication and book-update timestamps. [Delta WebSocket ping/pong](https://docs.delta.exchange/#ping-pong) · [Delta book channel](https://docs.delta.exchange/#ob_l1) · [Delta system status](https://docs.delta.exchange/#system_status) · [Bybit time service](https://bybit-exchange.github.io/docs/v5/market/time) · [HTTP Date semantics](https://www.rfc-editor.org/rfc/rfc9110.html#name-date)

**Earlier decisions.** The December 2 matched transport study had 32 native observations whose publication clocks led receipt by 1.643–13.669 ms. During the December 3 00:45–02:10 UTC replication, all 72 led by 40.769–88.697 ms. These are different observations and delivery delays at different times. The new measurements cannot retrospectively qualify the earlier books. A future corrected-time study would need contemporaneous bounds linked to the actual publisher and a pre-registered rule for observations whose possible time intervals overlap the decision. [Earlier decision receipts](crypto-trader-skills/research/new-strategies/book_transport_results.json)

To verify the saved measurements, run `python -B time_calibration_verify.py time_calibration_sample.json`. For a new, independent sample run `node time_calibration.mjs NEW_FILE.json`; the collector refuses to overwrite an existing file. Only public market, system-status, ping and HTTP time requests are sent. It does not change host clock settings.

</details>

<details>
<summary>Prior Treasury auction demand lost on all four priced production signals</summary>

Original file · [treasury_demand_readout.md](crypto-trader-skills/research/new-strategies/treasury_demand_readout.md)

**Keep this rule out of the Delta demo strategy.** Across 42 New York cash opens in July and November 2026, stronger or weaker demand at the preceding U.S. Treasury note auctions produced four directional signals. All four lost on Delta India production prices when modeled with fresh starting cash at each signal. The two signals that could be modeled on testnet also lost. These are historical simulations of BTCUSD, ETHUSD, SOLUSD and XRPUSD baskets with three contracts per coin.

#### Costed results

Amounts are USD. The first table resets the $136.80 virtual account at each signal to compare the candidate, always-long and reversed directions on identical priced clocks. Stress increases the base fee of 5.9 bp and the additional execution allowance of 3 bp per side by 50%.

| Period and venue | Signals | Priced | Wins | Gross | Fees | Added execution cost | Net | Stress net | Matched long net | Matched reverse net |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| July, testnet | 1 | 1 | 0 | +0.0570 | 0.5626 | 0.2861 | −0.7917 | −1.2161 | −0.7917 | −0.9057 |
| July, production | 1 | 1 | 0 | −0.1587 | 0.5627 | 0.2861 | −1.0075 | −1.4319 | −1.0075 | −0.6901 |
| November, testnet | 3 | 1 | 0 | −4.1895 | 0.6401 | 0.3255 | −5.1551 | −5.6380 | +3.5925 | +3.5925 |
| November, production | 3 | 3 | 0 | −9.0759 | 1.7962 | 0.9133 | −11.7855 | −13.1402 | +1.5771 | +6.1957 |

The **chronological November production account** lost $5.1189 on Nov 10, failed the normal planning check on Nov 11, then lost $3.2203 on Nov 24. It closed two baskets, with **−$8.3392 net**, −$9.2150 at stressed costs and $8.3392 maximum closed-equity drawdown. The other three simulated accounts matched their standalone results in the table, with drawdowns of $0.7917, $1.0075 and $5.1551 respectively. Testnet's prior-minute activity check rejected Nov 11 and Nov 24. There were no unresolved exits after an admitted entry. No actual account orders were submitted.

#### Scheduled opportunities and Treasury evidence

The signal used an increase in **both** bid-to-cover and indirect bidders' share of competitive awards versus the previous auction of the same original tenor to go long. Two declines meant short. Mixed results or conflicting auctions mapping to the same NYSE open meant no trade. The demand measure uses accepted primary dealer, direct and indirect competitive awards. Broader investor motives and dealers' hedge positions are unobserved. [Frozen rule](crypto-trader-skills/research/new-strategies/treasury_demand_protocol.md)

| Month | NYSE opens | No qualifying auction mapped to open | Mixed or conflicting | Signals and directions |
|---|---:|---:|---:|---|
| July | 22 | 18 | 3 | July 9 long |
| November | 20 | 15 | 2 | Nov 10 short, Nov 11 short, Nov 24 long |

July 9 used the July 8 auction of a reopened 10-year note. On July 27 the two-year and five-year auctions pointed in opposite directions. Their July 28 opening clock appears once and abstains. The Thanksgiving holiday moved the Nov 25 auction's review to Nov 27, when the NYSE opened at its usual time and closed early. Its evidence was mixed. All July decisions used **13:30 UTC**, all November decisions **14:30 UTC**, including Veterans Day, an NYSE session. [NYSE hours and holiday calendar](https://www.nyse.com/trade/hours-calendars)

The modern TreasuryDirect search returned 45 eligible nominal note auctions from March through November, five per month, including reopenings. All 45 dated results PDFs, separately published XMLs and the current TreasuryDirect index agreed on the CUSIP, bid-to-cover and the three competitive award amounts. The original PDFs were matched by printed release date plus CUSIP. July's archived XMLs give issuer-stated release times. In total 37 of 45 original XMLs report a release minute, between 11:32 and 13:02 Eastern. The eight newer-format XMLs, including November's five, give competitive close times and omit the release minute. November's PDF creation metadata falls on each auction day, but file creation and closing times cannot prove publication or arrival at a historical host. The public source files were retrieved retrospectively. Using only source results with an explicit historical release minute leaves July's one losing signal. [July 8 original results PDF](https://www.treasurydirect.gov/instit/annceresult/press/preanre/2026/R_20260708_2.pdf) · [TreasuryDirect releases](https://www.treasurydirect.gov/auctions/announcements-data-results/announcement-results-press-releases/auction-results/) · [November 25 original XML](https://www.treasurydirect.gov/xml/R_20261125_3.xml)

The 64 public Delta responses, product specifications and compact one-minute paths are in the [market evidence](crypto-trader-skills/research/new-strategies/treasury_demand_delta.json.gz). The [dated PDF extracts and source hashes](crypto-trader-skills/research/new-strategies/treasury_demand_auctions.json.gz), [original XML fields](crypto-trader-skills/research/new-strategies/treasury_demand_xml.json.gz) and [every scheduled clock, control and settlement](crypto-trader-skills/research/new-strategies/treasury_demand_results.json.gz) are portable. Run `python treasury_demand.py` for the offline replay. These dates have previously appeared in unrelated strategies and the sample is too small to infer that reversing the rule would be profitable.

The [independent check](crypto-trader-skills/research/new-strategies/treasury_demand_checks.py) verified all 45 original releases against their PDFs and two independently queried public indexes. The older Fiscal Data table contained 37 eligible records and stopped in October. The current TreasuryDirect index included all 45. The check also reconstructed the 42 opens, four signals, matched controls, marks, fees, risk decisions and closed-equity drawdowns on both venues.

</details>

<details>
<summary>Did two consecutive moves that paid their costs keep going?</summary>

Original file · [trend_room_readout.md](crypto-trader-skills/research/new-strategies/trend_room_readout.md)

**The four-coin trend rule failed its historical qualification.** July lost money. August showed gains on a small number of settlements, but production’s after-cost gain of $4.29 became a $0.34 loss at stressed costs. The testnet account stopped after an unpriceable exit in both blocks, so its terminal P&L remains unknown.

The idea came from the [trade1.xlsx payoff analysis](crypto-trader-skills/research/new-strategies/payoff_frontier_readout.md). Of 31 recorded BTC, ETH, SOL and XRP baskets, seven won and only 16 could have won with the best hindsight directions at their original fixed endpoints. This test looked for evidence of enough movement *before* entry. At each decision, the signs set by the first ten-minute interval had to persist for every coin over the next ten-minute interval. Each interval independently had to cover commission and execution drag. Five minutes separated the last feature candle's close from entry. This differs from the [six-interval volatility test](crypto-trader-skills/research/new-strategies/vol_budget_protocol.md), which summed absolute movement without requiring a consistent sign or sufficient movement in each interval.

#### Signals and data

| Production-derived gate on 1,080 clocks per block | July 16–30, 2026 | August 16–30, 2026 |
| --- | ---: | ---: |
| Missing lookback candles | 0 | 0 |
| At least one candle below three contracts | 11 | 7 |
| One or more coins flat or changed direction | 873 | 886 |
| First ten-minute move did not pay modeled costs | 136 | 97 |
| Second move did not pay modeled costs | 31 | 30 |
| Passed both moves and direction tests | 29 | 60 |

The two venues received identical signals. Although each coin could take its own direction, 88 of 89 selected baskets pointed all four coins the same way. The one mixed-direction opportunity was in August. These datasets were previously used for other strategy research.

#### Running $136.80 account on each venue

| Venue and period | Positive / closed | Trading dates | Gross USD | Fees USD | Execution drag USD | Known net USD | Known stress net USD | Known closed drawdown USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Production, July | 5 / 21 | 7 | −2.79 | 11.91 | 6.05 | −20.75 | −29.73 | 21.02 |
| Production, August | 4 / 10 | 4 | +13.56 | 6.14 | 3.12 | +4.29 | −0.34 | 4.88 |
| Testnet, July, before suspension | 0 / 4 | 2 | −4.23 | 2.27 | 1.15 | −7.65 | −9.36 | 7.65 |
| Testnet, August, before suspension | 4 / 7 | 4 | +14.26 | 4.30 | 2.18 | +7.78 | +4.54 | 4.40 |

Production rejected eight July signals and 50 August signals at planning. In July, on 20 mutually settled production clocks, the candidate lost $22.27 against $12.99 lost by buying everything and $11.99 lost by reversing the signal. In August the candidate led buy-only $6.10 to $3.55 across nine shared clocks and led the reverse $7.74 to −$13.05 across five. In July testnet, one entry could not be priced before one admitted exit suspended the account. August testnet likewise had one admitted unresolved exit. None of the running accounts reached 30 settlements on ten trading dates.

#### Standalone observations

Restarting cash and risk independently for each signal tests entry selection without compounding. July production settled all 29 (7 wins, −$27.50 net, −$39.90 stress), August settled 7 of 60 (4 wins, +$9.18, +$6.02 stress). July testnet settled 15 of 29 (zero wins, −$30.85, −$37.34 stress) and had five unobservable exits. August testnet settled 5 of 60 (2 wins, +$7.12, +$4.86 stress). These are independent model observations and cannot be added to the account ledger.

The [frozen rule](crypto-trader-skills/research/new-strategies/trend_room_protocol.md) names the [production archive](crypto-trader-skills/research/new-strategies/positioning_public_evidence.json.gz), [native testnet tape](crypto-trader-skills/research/new-strategies/round6-delta.json.gz) and prescribed risk model. The [main replay](crypto-trader-skills/research/new-strategies/trend_room.py) and [independent audit](crypto-trader-skills/research/new-strategies/trend_room_checks.py) run offline. The audit rebuilt 2,160 gate decisions, 24 chronological or standalone model/control paths and 1,244 settled or unknown leg outcomes; it also checked embargo, threshold, costs, drawdowns and matched controls. The [portable result](crypto-trader-skills/research/new-strategies/trend_room_results.json.gz) has SHA-256 `4a1091ceafc1c6e6041cc30a12d689973a9c360e8bc622d234b8dd71507eda44`. Historical five-minute traded candle volume establishes neither simultaneous three-contract availability nor actual fills; the venue tick conventions come from archived product metadata.

</details>

<details>
<summary>Can recent volatility identify ten-minute opportunities?</summary>

Original file · [vol_budget_readout.md](crypto-trader-skills/research/new-strategies/vol_budget_readout.md)

**Yes for finding larger moves in these two periods. The test did not establish a profitable direction to trade.** Before each decision, the four-coin filter compared the dollar movement in the last six completed ten-minute intervals with their modeled trading costs. In both periods, the chance that *some* direction could have covered costs was higher among selected clocks. Even the best direction chosen in hindsight had negative average net room under the 1.5× cost assumption in both selected cohorts.

##### Opportunity conditional on the pre-entry filter

The July 16–30 and August 16–30, 2026 UTC samples each contain 1,080 fixed clocks. Prices are Delta India production perpetual traded five-minute candle opens. Each hypothetical leg uses three contracts in BTC, ETH, SOL and XRP. The ten-minute fixed exit does not overlap the following decision. Budget per side is 5.9 bp fees plus 3 bp execution allowance, applied to observed notional. Net USD is the sum across the four legs. A positive hindsight basket means at least one of 16 long/short combinations cleared the budget.

| UTC period and gate | Positive hindsight baskets / priceable | Positive at 1.5× costs | Mean net per basket | Mean net at 1.5× |
|---|---:|---:|---:|---:|
| July, selected | 57/148 (38.51%) | 28/148 | +$0.0072 | −$0.4192 |
| July, rejected | 125/896 (13.95%) | 42/896 | −$0.3707 | −$0.7988 |
| August, selected | 225/428 (52.57%) | 146/428 | +$0.4312 | −$0.0978 |
| August, rejected | 132/634 (20.82%) | 71/634 | −$0.2665 | −$0.7632 |

In July, 30 clocks lacked eligible history. Endpoint evidence was complete for all 148 selected clocks and 896 of 902 rejected clocks. August had 16 unknown histories, with endpoints for all 428 selected clocks and 634 of 636 rejected clocks. A three-contract minimum applies to the total traded during each source candle; volume at the opening price is unknown.

The gate retained 57 of 182 positive observable hindsight outcomes in July (31.3%) and 225 of 357 in August (63.0%). Comparing within UTC days that contained both groups, selected clocks had a higher positive fraction on 10 of 13 days in July and 10 of 14 in August. Equal-weighted daily differences averaged +17.57 and +10.02 percentage points. Dates without both groups were unavailable for this paired comparison. As a supplementary concentration check, dropping the best selected day takes total July hindsight room from +$1.07 to −$3.21. August falls from +$184.54 to +$128.34.

##### Trade direction still matters

| Selected sample and direction rule | July after-cost wins | July total net | August after-cost wins | August total net |
|---|---:|---:|---:|---:|
| Each coin follows its most recent completed ten-minute move | 21/144 | −$131.91 | 100/420 | −$326.43 |
| All four always long | 32/148 | −$117.65 | 118/428 | −$390.52 |
| Best common direction chosen after seeing prices | 57/148 | −$3.34 | 213/428 | +$154.76 |
| Best of all 16 directions chosen after seeing prices | 57/148 | +$1.07 | 225/428 | +$184.54 |

The prior-move rule abstained at four selected July clocks and eight selected August clocks because at least one coin had a flat prior move. The final two rows use future prices to bound directional opportunity. They describe exactly-timed candle endpoints under the specified cost model. Actual quotes, fills, price available for three contracts, portfolio margin and stop outcomes were not observed. These totals sum independent hypothetical baskets with no account admission or compounding.

**Research decision.** Keep this frozen gate as a comparison when testing an independently specified directional signal. Require a fresh period, matched ungated controls and executable price evidence before considering a pilot. The two causal direction rules examined here both lost money in both periods.

The offline replay and an independent integer-arithmetic checker reproduced every gate, all 16 endpoint direction choices, positive counts and stress counts across all 2,160 clocks. The existing archive includes the public response URLs, raw replies and hashes. [Frozen rules](crypto-trader-skills/research/new-strategies/vol_budget_protocol.md) · [Market evidence](crypto-trader-skills/research/new-strategies/positioning_public_evidence.json.gz) · [Full numeric results](crypto-trader-skills/research/new-strategies/vol_budget_results.json) · [Replay](crypto-trader-skills/research/new-strategies/vol_budget.py) · [Independent verification](crypto-trader-skills/research/new-strategies/vol_budget_check.py)

</details>

<details>
<summary>Forward check of the ten-minute volatility gate</summary>

Original file · [vol_forward_readout.md](crypto-trader-skills/research/new-strategies/vol_forward_readout.md)

**Initial checkpoint, December 3, 2026 at 04:41:31 UTC.** All 129 enrolled decision times were still ahead. Neither a win rate nor a net dollar result exists for either group. The registration was recorded at 04:40:22.938 UTC, before the first decision at 05:05. The last enrolled decision is December 4 at 23:35 UTC.

The [July/August study](crypto-trader-skills/research/new-strategies/vol_budget_protocol.md) tested whether recent movement could cover trading costs, using production candle openings. This transfer takes its recent movement from the original native Delta testnet candle responses and measures the subsequent ten minutes against two public order-book snapshots. A decision must finish before any of the four entry requests. A basket needs three displayed contracts on both sides for each of BTC, ETH, SOL and XRP at both timestamps. The snapshots establish displayed prices and size at capture. They do not establish a fill, funding payment or intraperiod stop or target execution.

Read selected and declined groups separately. For each, the highest result across sixteen hindsight direction choices estimates the room available to a perfect direction choice after the risk checks. The other two rules know their directions before entry. One follows each coin’s last ten-minute change and the other buys all four. Compare each rule’s priced denominator, wins and mean net under both the base and 1.5× cost assumptions. A missing receipt, slow response or risk veto can reduce the denominator even when the historical gate is known.

| Evidence | Purpose |
| --- | --- |
| [Protocol](crypto-trader-skills/research/new-strategies/vol_forward_protocol.md) and [registration](crypto-trader-skills/research/new-strategies/vol_forward_registration.json) | Frozen feature, timing, budget, comparison rules, pinned sources and the complete 129-clock calendar |
| [Receipt snapshot](crypto-trader-skills/research/new-strategies/vol_forward_inputs.json.gz) and [result](crypto-trader-skills/research/new-strategies/vol_forward_results.json) | Replayable as-of inputs and per-clock classification or outcome |
| [Evaluator](crypto-trader-skills/research/new-strategies/vol_forward.py) and [independent checks](crypto-trader-skills/research/new-strategies/vol_forward_checks.py) | Rebuild and validate cohort counts, timing, risk, crossed prices and economic calculations |

From this folder, `python -B vol_forward.py verify` verifies the portable published snapshot offline. `python -B -m unittest vol_forward_checks -v` runs eight synthetic tests. On the observer host, `python -B vol_forward.py publish` makes a new checkpoint by reading the existing local receipt stores. It sends no quote request or order. Missing clocks stay visible.

</details>

### Rules and test design

<details>
<summary>Four-coin opportunity cost of abstaining on the future residual clocks</summary>

Original file · [abstention_protocol.md](crypto-trader-skills/research/new-strategies/abstention_protocol.md)

Enroll all 132 clocks in repricing_forward_registration.json, beginning on December 3 at 04:05 UTC. Record public Delta India testnet books for the four registered products whether the residual observer signals, abstains or has missing data. The original observer requests entry books only after a signal. This independent control can estimate what information that selection omits. It does not replace a missing original entry or exit.

Request bid, ask and both displayed sizes in parallel at each clock plus 30 seconds and at that clock plus 630 seconds. Require all requests to start at or after the applicable boundary and every response to finish within three seconds. Check exchange update and local receipt freshness at the last joint receipt using the original three-second bound, correct symbol, finite positive uncrossed quotes, and at least three contracts on each side. Preserve absent and late windows. Keep original public receipt digests; do not retry a missed past price.

At a fully observed pair, compare the original decision label with (a) all long, (b) all short and (c) an explicitly retrospective oracle choosing among all 16 three-contract directions. Cross the bid/ask, then deduct 5.9 bp fee and 3 bp additional execution allowance per side and report 1.5 times stressed costs. For each direction use the existing side-aware risk reserve at the entry prices, fixed 5x and $136.80 illustrative standalone capital, $10 per leg and $30 initial daily loss capacity. Show unknown account P&L, funding, protective-price path and fills separately. The two times are independent public measurements around a ten-minute horizon. Comparisons cannot establish the ability to fill all four legs simultaneously. Portfolio and trade permissions are unchanged.

</details>

<details>
<summary>Volume-weighted transaction price as an execution benchmark</summary>

Original file · [account_edge_protocol.md](crypto-trader-skills/research/new-strategies/account_edge_protocol.md)

Freeze before computing this rule's return. Workbook strategies 1049, 3000 and 5503 used volume-weighted price or volume weighting. Their earlier BTC and ETH results lost after costs in both periods. Use the project's finding that a testnet candle open can be a single atypical print. Test whether a recent, volume-supported transaction level predicts profitable ten-minute reversion, and whether a favorable price still exists when the whole four-coin basket can be entered. Do not transfer a prior win rate.

Use a rolling 30-minute window for each of Delta testnet BTCUSD, ETHUSD, SOLUSD and XRPUSD. Exclude the final minute immediately preceding the decision from the feature. For the remaining 30 complete minutes t−31m through t−2m inclusive, calculate the volume-weighted median of the active minute closes. Each coin uses its own volume measured in contracts. If the cumulative mass reaches exactly half, use the lower price. This aggregation estimates the price near which a majority of volume transacted, with each minute's total volume assigned to its close. Require at least three total contracts and one positively traded last feature minute per coin. The difference between this reference and that last active close sets each side independently. Buy below reference, sell above. At equality, use the side implied by the previous active close within that window; if none or still equal, abstain on the basket. Use actual executed-price history only, with no external, mark or order-book return in the forecast.

Only returned active candles contribute to the reference. A missing or inactive candle contributes neither a price nor volume. The final designated feature minute itself must have a public positive-volume observation. Save the number of observed active minutes for each computed anchor; the archive cannot guarantee that every underlying trade was published.

At minutes 05, 20, 35 of every UTC hour assume half the gap to the estimated reference converges by the ten-minute deadline. This assumption stays fixed. Keep the basket only when projected gross exceeds the standard 17.8 bp round-trip basket cost. At actual modeled entry keep directions fixed and recalculate the signed half-gap from the proposed execution price to the same anchor. Veto if the opportunity no longer covers total costs. A comparison omitting only this repricing veto reports how often paper opportunities disappear. Compare all-long and all-reversed on identical admitted clocks. Rank no variants.

Score November 11–20 and November 22–December 1 separately. These chronological periods were seen by other strategies; treat their results as historical diagnostics. At every candidate entry use the existing four-coin plan and reserve with the last closed active trade minute, unchanged three contracts, USD 136.80 starting cash, max 5× / 80% margin, USD 10 leg / USD 30 IST-day planned risk. Model an entry only when all current active minute bars show at least three contracts. Use 1% stop / 2% target on one-minute mark ranges, earliest causal active trade next minute or exact ten-minute deadline and 5.9 bp fees plus 3 bp allowance per side, stressed 1.5×. Require at least three total contracts in the exit minute. Never infer a complete fill from a candle; minute models are sensitivities. Stop account admission on any unresolved entered basket; retain standalone feasibility at remaining clocks. All three UTC slots avoid funding edges and overlapping ten-minute holds.

At the four pre-existing sealed native Delta bid/ask archives used in the volatility-band transfer, apply this identical signal at each eligible 05,20,35 clock. Use strict fresh and deep public books, cross the actual side, recheck the signed remaining opportunity, and include the observed spread on top of modeled fees and drag. Without a qualified book or source history, retain unknowns. True blind December 3 observation at 03:35 UTC, preregistered before the feature and entry fetches. Seal trade-minute anchors and signs by the clock; use the separately scheduled shared public receipts for entry and the 03:45 UTC deadline. A displayed endpoint is independent of protection and never an account fill. Only repeated positive net and stressed outcomes, matched controls, independent days and sufficient execution observability could warrant further consideration. No orders.

</details>

<details>
<summary>Contemporaneous clock and top-of-book comparison</summary>

Original file · [aligned_books_protocol.md](crypto-trader-skills/research/new-strategies/aligned_books_protocol.md)

Make one prospective 80-second recording using the unchanged public India testnet recorder. Immediately before and after recording each collect one concurrent ordinary NTP sample from Google and Microsoft. Accept a bracket only with both measured sources agreeing at each end. Take the hull of the two endpoint intersections, add a conservative 500 ppm times the whole bracketing interval on each side, plus 1 ms timing allowance. This assumes no host time step, within-run drift bounded by 500 ppm, and errors bounded by the provider evidence; compare monotonic and wall elapsed and flag a discrepancy over 10 ms. No OS clock adjustment.

Score each whole local second from at least 10 seconds after recorder start up to strictly before its deadline; one fixed census and no reruns based on outcome. At each instant use the latest previously received L1 snapshot of each of BTCUSD, ETHUSD, SOLUSD and XRPUSD. Require a single uninterrupted observed subscription since warm-up with no visible reconnect, stall, or book gap through that clock, positive uncrossed prices and at least three visible contracts on both sides. Same-local-millisecond boundary receipts are ambiguous and veto that symbol at that decision instant. Require exchange update no later than exchange publication; publication no later than the earliest compatible local receipt in UTC, and exchange update no older than 3,000 ms at the latest compatible decision time. Apply the same criteria with zero offset and separately for the full corrected interval. Local arrival precedes the decision regardless of UTC correction. Report individual and simultaneous wins, future-packet and stale-update causes, ambiguity and missing data. L1 snapshots cannot prove absence of invisible feed drops or depth beyond the best level. Label timing conditional on exchange UTC convention. No trading, new credentials, existing-worker changes, or assumption that a book alone qualifies a trade.

</details>

<details>
<summary>First feasible paired public order-book clock after the clock-calibration run</summary>

Original file · [aligned_pair_protocol.md](crypto-trader-skills/research/new-strategies/aligned_pair_protocol.md)

Register exactly the December 3, 2026 05:35:00 UTC residual decision (epoch 1796276100), with entry 05:35:30 and exit 05:45:30 UTC, 600 seconds apart. Do not substitute a different clock or price. Start the unchanged public recorder at approximately slot minus 35 seconds, and record for 680 seconds. If delayed beyond its prespecified start window or either phase unavailable, publish missingness. No private endpoint, order or change to another worker. This independent process is finite; if quota hits its reserve, preserve the result already captured and let the bounded recorder terminate automatically. Do not alter system time.

Immediately before each phase (start probes ten seconds beforehand) obtain concurrent ordinary Google and Microsoft NTP responses. Only packets already received and independently verified before that phase may set the primary UTC-minus-host interval. Intersect the providers' conservative intervals, then add 500 ppm for elapsed time between calibration and phase, plus 1 ms on both sides. Compare wall and monotonic readings, veto a discrepancy greater than 10 ms. Repeat the two-provider observation after each boundary, solely as retrospective validation. Keep an uncorrected comparison. Neither post samples nor an after-the-fact signal can promote the primary result.

At each exact UTC phase, bound all possible most recent native L1 snapshots under the entire allowed offset and local millisecond rounding. Include every later snapshot that might have arrived before the boundary after the latest certainly earlier snapshot, including same-ms ambiguities. Use only one uninterrupted acknowledged four-symbol subscription, valid exchange update/publication sequence and prior local arrival. Require positive uncrossed quotes, at least three contracts displayed on both sides, and update no older than three seconds. Account for intervals when assigning recent receipts to the UTC cutoff. If even one feasible snapshot fails a gate, classify the phase as unavailable. Combine uncertain but valid prices by conservatively bounding each symbol's prices, never treating an arbitrary within-ms ordering as exact. Report which snapshots or clocks failed. This assumes exchange UTC semantics, no hidden shifts and bounded host drift.

Look up the original residual study's immutable decision before entry using its existing verification rule and a read-only local database connection. Recheck digest and original completion time; a missing, incomplete or late record cannot identify a live candidate. Always-long is declared in advance. Compare the original candidate and reverse only for a timely original signal. Report all 16 directional combinations as a hindsight opportunity bound only. Three contracts per coin with original contract sizes; cross spread at both entry and exit, apply actual quoted endpoints, 5.9 bp fee + 3 bp additional allowance per side, and 1.5× stress. Apply existing fixed 5× $136.80 standalone/80% margin, $30 daily capacity and $10 per leg side-aware reserve on every feasible entry price. Explicitly label when risk fails. No account, stop/funding path or executable exchange fills are observed. The endpoint is an unconditional ten-minute diagnostic, not a bracket backtest.

</details>

<details>
<summary>BTC cash and perpetual confirmation for a fixed four-altcoin Delta basket</summary>

Original file · [alt_anchor_protocol.md](crypto-trader-skills/research/new-strategies/alt_anchor_protocol.md)

Freeze this independent candidate before data retrieval or scoring. Use the ledger's ETH, SOL, XRP and DOGE, always three contracts each (0.03 ETH, 3 SOL, 3 XRP, 300 DOGE), with contract terms from the public rotation-five receipt. The campaign's BTC and SOL accounted for most of the commission; prior BTC-inclusive studies also showed margin vetoes. Omitting BTC reduces its notional cost but proves nothing about direction or actual funding feasibility. The archived rules and enrollment for other baskets stay separate.

Test two disjoint 14-day market blocks March 16–29 and November 11–24, 2026 UTC, chosen to revisit spring BTC-budget pressure and recently observed autumn conditions. These dates have appeared in other studies. Treat them as historical market episodes; neither is an untouched prospective account test. At each :05,:20,:35 UTC clock, use BTCUSDT spot and USD-M perpetual official Binance five-minute candles for the same three consecutive bars t−20m to t−5m (bar opens t−20m, t−15m, t−10m). Calculate fifteen-minute open-to-close simple returns using the first open and last close on both instruments. Momentum confirmation requires their returns to have the same sign and the smaller absolute move to exceed the previously registered stressed turnover hurdle 26.7 bp. Missing candles, zero volume or disagreement abstain. Use the signed smaller absolute move as the BTC anchor and that single direction on all four legs. No leverage, price or fee on Binance is modeled and BTC is never traded by this candidate.

For the four alts calculate corresponding fifteen-minute Delta testnet mark returns, from the open at t−20m through the minute close ending t−5m. At the last embargoed close weight each alt by its actual three-contract notional. The estimated ten-minute catch-up is the anchor move minus the local mark move in the anchor's sign. Require its total USD sum to exceed the **same stressed 26.7 bp** of basket notional. This is a catch-up assumption, not a fitted hedge ratio. No post-result threshold, replacement asset, alternative direction or date substitution. Record counts for shared BTC-confirmed clocks before the catch-up filter and retain unknowns.

Apply the existing four-leg planner using the latest closed active traded minute and three-contract quantities, 5× max leverage, $136.80 initial capital per block, 80% portfolio margin, $10 per-leg planned loss and $30 IST-day loss/reserve. Recheck using actual opening-minute trade prices only when each coin reports at least three contracts. Stop 1% / take profit 2% from its entry using one-minute Delta marks, conservative ambiguity ordering, immediately following active trade open at a trigger and exact ten-minute deadline otherwise, no favorable target improvement. At least three reported contracts in each exit minute, with 5.9 bp fees and 3 bp allowance per side plus 1.5× stress. Apply the same model to all-long/reversed controls at identical candidate clocks and quote entry/exit markouts separately. Daily usage conservatively includes each losing leg's net amount, plus planned risk of the next cohort. Suspend a sequential account on an unmeasurable entered exit. Report drawdown only on known equity and disclose censored terminal P&L. Sparse historical trade candles can support sensitivity results but cannot verify simultaneous executable displayed depth, queue or fills.

On the candidate's prespecified signal clocks compare combined initial margin/fee reserve at fixed 5× for ETH/SOL/XRP/DOGE against BTC/ETH/SOL/XRP at identical pre-entry closed marks and side. Use the same paired observations, capital, zero prior daily loss and reserve formula. This optional margin diagnostic does not grant admission or establish trading returns. No live orders.

</details>

<details>
<summary>Public Delta India price transfer for the frozen 71 alt-anchor signals</summary>

Original file · [alt_public_protocol.md](crypto-trader-skills/research/new-strategies/alt_public_protocol.md)

Register before retrieving production prices. Use the 38 March 16–29 and 33 November 11–24 UTC signals and their sides from the original Delta demo and Binance study. No exchange orders. Do not regenerate features with production prices or enlarge the sample. This is a conditional venue comparison on previously studied dates, not prospective strategy validation. All signals and schedules are bound to the normalized SHA-256 of the original alt_anchor_results.json.

Read only the public India production products and one-minute OHLCV endpoints at api.india.delta.exchange. Verify symbol, contract settlement and type, tick size and contract multiplier; exclude a mismatched symbol and document if dated product specifications are unavailable. Require three contracts per leg of ETHUSD, SOLUSD, XRPUSD and DOGEUSD. Reuse identical demo modeling rules, $136.80 starting balance per block, max 5× leverage with 80% combined margin and $10 per-coin/$30 IST-day limits. Compute primary sequential account plus per-opportunity reset comparison. Use previous active trade bar for planning and use entry and exit opens only with at least three reported contracts each. Keep mark-driven stops at 1%, targets at 2%, and fixed ten-minute deadline and the original next-minute trigger conventions. Charge nominal cost per side of 5.9 bp in fees and 3 bp additional execution allowance at actual modeled turnover, then repeat costs at 1.5×. Same-clock always-long and reverse control conditional on matched observations. Keep open exits unknown, suspend chronological account after unresolved entry, and report observed close-to-close drawdown and any censoring. Keep direction controls conditional on the same candidate admissions, explicitly disclose that when assessing them. Report anchored demo/production overlaps with fully priced baskets, missing counts, receipts, and counts and win rate for each block.

On all original signal times, additionally report costed ten-minute mark returns with the same direction/controls and paired public trade-candle and demo observations where available. A different venue's production quotes or fills cannot be inferred from this public candle evidence. Entire-minute volume is an ex-post capacity screen; it cannot demonstrate displayed size at the opening price. There are no funding boundary clocks in these planned intervals. No parameter, direction or universe substitutions after scoring.

</details>

<details>
<summary>Round 5 · Four-contract-market baskets</summary>

Original file · [basket-protocol.md](crypto-trader-skills/research/new-strategies/basket-protocol.md)

The live experiment requires four distinct assets at once. Testing each symbol independently left the July round-2 sample with zero synchronized four-asset entries. This round tests the *same decision* on BTCUSD, ETHUSD, SOLUSD and XRPUSD. Each eligible proposal supplies four economically motivated directions at three contracts each. Evaluate profit per complete basket and per constituent leg as separate units. Four legs do not constitute four independent experiments.

The executable rules in basket_rules.py are frozen before reading their outcomes. May, June and July 1–15 (UTC inclusive) in the existing four-symbol trade and mark archive are development diagnostics. September, October and November 1–15 of 2026 are fixed repeatability checks, with one preceding day for warm-up. Other experiments have studied portions of these dates. Final evidence must include subsequently observed Delta demo outcomes with real account fills and cash flows.

Use the same 5m decisions, three contracts, independent $136.80 simulated starting equity per rule and period, max 5x leverage and 80% available-cash margin allocation. Retain per-leg planned loss <= $10 including costs and $30 aggregate daily loss budget. Test marketable next-open estimates, cover the costs of all eight transactions and report 1.5× cost sensitivity. No launch using later returns to select or omit a losing leg. No overlapping baskets for the same candidate. Ten-minute maximum requested hold, 1% stop, 2% target, adverse ordering and funding-boundary exclusions as earlier. Missing expected opens or exits are unresolved evidence. Historical prices cannot prove a simultaneous fill or combined available margin. For evidence count, use at least 30 *closed baskets* and 10 active dates per block plus positive base and stress and a positive lower day-block net expectancy at one-sided 0.05/15. Withhold grading when required trade paths cannot be priced. Candidate admission and profit evidence are separate from software unit tests.

The project runs each of these rounds under its existing account and quota controls. Failed candidates and their data stay in the archive. Additional rules require a distinct data-backed reason and an independent evaluation plan.

</details>

<details>
<summary>Early realization of positive basket P&amp;L</summary>

Original file · [basket_lock_protocol.md](crypto-trader-skills/research/new-strategies/basket_lock_protocol.md)

Hold the volume-reference strategy's incoming price veto and four three-contract entries fixed. Test a new exit on the two existing chronological historical windows of November 11–20 and November 22–December 1 UTC. Their baseline losses are already known. Freeze this amendment before computing its outcomes. If all four legs are open, check each completed minute's four mark closes. Estimate net liquidation P&L after full estimated fees and execution allowance on entry and exit. At the first check exceeding 8.9 bp of original basket notional, request closure of all four positions after one additional full minute. A check at the end of minute one can therefore execute at the opening of minute three. Only use an early exit strictly before the ten-minute deadline.

The original individual 1% mark stop and 2% mark target take precedence through the final minute of this delay. If any leg triggers first, retain its original bracket and ordinary exit rules for the entire basket. An unknown mark before the exit decision leaves that path unresolved. A missing or sub-three-volume trade minute at the required early exit also leaves the basket unresolved. For an early exit use four simultaneous minute opening proxies, costing both sides as in the original. Displayed depth, queue and fills are unknown. A price reversal while waiting can give a realized model loss after a positive trigger. Keep all failed and missing observations.

Evaluate the fixed proposals separately at common entry conditions and with each policy's own sequential cash, day loss, admission and suspension. Report same-clock wins, net P&L, stressed costs, unknown paths, maximum settled drawdown and how often the group trigger actually changes an exit. Promotion still requires two independent blocks with sufficient positive after-cost results and later demo evidence. No orders in this historical study.

</details>

<details>
<summary>Round 4 · Decisions at observable bid and ask prices</summary>

Original file · [book-protocol.md](crypto-trader-skills/research/new-strategies/book-protocol.md)

Round 3's 782 resolved limit-order simulations earned approximately zero before expenses. Some extreme observations in the public candle record were unrepresentative of prices that would necessarily have been available for three contracts. This diagnostic uses the displayed price and contract quantity on the side an order would actually take. The Delta mark is an input only. The three quote rules are frozen separately in executable_book_rules.py. Their names and thresholds are independent of the results of this replay.

Use historical public book and mark rows from the locally archived feed spanning November 19–20 UTC (November 20 IST) and a separately versioned December public feed. The dedicated file directory uses a UTC date. Actual observations overlap the first IST day of the registered four-READY prospective cohort. Treat these public rows as exploratory for this research and tag their overlap for any future independence audit. The archived four-READY rule and its scores are unchanged. Preserve the four existing contracts, three contracts each, per-trade and daily risk, and the ten-minute time exit. Score every fifth-minute decision that has 61 consecutive one-second, same-connection observations with no look-ahead. Use only updates already received and at most three seconds old at sample time (both exchange and receipt clocks). Forbid entry/exit intervals at funding hour boundaries. At one second after the decision use a fresh three-contract marketable side; at ten minutes after entry use the opposing fresh side. Model 5.9 bp per side and 3 bp per side additional execution allowance, stress both by 50%. Record path quality. Evaluate triggers on the one-second executable-side grid. A missing book, inadequate displayed exit size or a stream break leaves the exit unresolved. Even continuous sampled books can miss within-second excursions.

For each candidate keep one position per symbol and enforce a $30 daily loss budget including planned exposure and a $10 per-trade risk budget. Record simultaneous four-coin signals independently, so individual simulated fills cannot be presented as a funded batch. An exchange order would also require a fresh combined margin calculation from the demo account and reconciliation of every leg. Report gaps, insufficient depth, missed windows, rejected candidates, gross/stressed net P&L and genuinely closed account trades separately. Negative outcomes and low sample counts remain part of the research record. Forward capture must stay independent of candidate modification.

</details>

<details>
<summary>REST and native WebSocket quotes on identical decision clocks</summary>

Original file · [book_transport_protocol.md](crypto-trader-skills/research/new-strategies/book_transport_protocol.md)

Register every decision in each of the existing 18-clock R6 windows. Use the original REST observer's recorded decision receipt time for both transports. The first December 2 window is retrospective. In the December 3 replication the 00:45 and 00:50 UTC slots precede this diagnostic registration; 00:55 through 02:10 UTC are prospective. No account decisions use these measurements.

Use the already running native microtape through the 01:30 UTC decision. The extension starts at 01:31 UTC to cover 01:35–02:10, ending 02:12. Select exactly one scheduled archive per decision; gaps are missing. Use the latest book known at the REST decision, retaining locked, thin, stale, uncertain and incomplete cases. A sub-millisecond local WebSocket receipt is unavailable; exclude receipts from the same local millisecond as the decision rather than assume they preceded it. Both transports require positive, uncrossed quotes, at least three contracts on each side, exchange and receipt timestamps within three seconds. The native feed also requires a valid publication timestamp and an uninterrupted subscribed three-second evidence interval. Missing or invalid market input, ambiguous same-time quotes and uncovered clocks stay in the report. Compare paired per-symbol counts, local decision minus last exchange update age, and four-book eligibility. The 18 clocks in each window stay in the scheduled denominator even when evidence is missing.

A fresh set at the recorded decision measures access to displayed prices. No inference of strategy approval, order acceptance, fill, P&L or independence across these nearby decisions follows from this measurement.

</details>

<details>
<summary>Two-second delayed quote eligibility</summary>

Original file · [book_wait_protocol.md](crypto-trader-skills/research/new-strategies/book_wait_protocol.md)

The public December 3 positioning window contained one cross-coin divergence signal at 01:40 UTC. The original account and public rules required exchange publication time to be no later than local receipt. The recorder and exchange use different clocks. This retrospective comparison tests whether all timestamps have already passed by a possible decision, with a bounded tolerance for disagreement between the clocks. It cannot change the original enrollment or establish physical feed latency.

Use the two complete 18-slot positioning schedules in the transport comparison. Begin at the original REST decision time and check every 100 ms until two seconds have elapsed. Always use the latest native message actually received strictly before the evaluation millisecond. Disallow ties and incomplete subscription coverage, stale or flagged books, locked markets, or fewer than three displayed contracts on either side. Require three seconds or less for each of update, publication and receipt ages. The strict comparison requires update ≤ publication ≤ local receipt. The alternative permits publication to lead receipt by at most 100 ms, only after publication itself has passed by decision time. The 100 ms is a stated sensitivity based on the observed discrepancy in this window, not an independently calibrated clock correction.

Keep the first eligible decision for each comparison and record every original slot, including those without a signal. At a divergence signal check the latest books again 250 ms later. Verify initial modeled risk, maximum 5× leverage, margin and funding boundaries. Measure the signed four-leg basket at exactly ten minutes using executable sides only when prices are available. Charge each side 5.9 bp fee and 3 bp execution cost in addition to quoted spread and record a 1.5× stress. Missing evidence stays unknown. Two-point public returns do not simulate stops, demonstrate fills or establish strategy profitability. This analysis sends no orders.

</details>

<details>
<summary>When three coins move together against the largest leg</summary>

Original file · [breadth_gap_protocol.md](crypto-trader-skills/research/new-strategies/breadth_gap_protocol.md)

Register before computing the candidate's labels or outcomes. The original [workbook audit](crypto-trader-skills/research/workbook-analysis-2026-12-03.md) and [demo payoff frontier](crypto-trader-skills/research/new-strategies/payoff_frontier_readout.md) show the importance of direction and of paying for four legs of unequal USD size. Test whether three smaller-notional instruments signal a catch-up in the largest when it moves in the opposite direction. The prior cross-sectional recovery rule paired two longs with two shorts after a common shock. Here one observable cross-market disagreement forecasts a common move.

Use the two archived July and August 2026 Delta periods of the [volatility study](crypto-trader-skills/research/new-strategies/vol_budget_protocol.md), all :05, :20 and :35 UTC clocks. These periods have been used for other research. For the four production trade series read the three five-minute bars beginning at t−20, t−15 and t−10 minutes. Require at least three contracts in every bar of every coin. Measure each coin's simple ten-minute return from the first close to the last close. The last input bar ends five minutes before entry. Select the unique largest dollar leg at the last close using its known contract multiplier and three contracts. Abstain on a tie, a flat return, disagreement among the other three, or failure of the largest to move against them.

Take the median of the smaller legs' percentage returns. As a fixed forecast of catch-up, multiply the full difference between this median and the largest leg's return by the largest leg's current notional. Use its absolute value for the room estimate. Require it to **exceed** the estimated total round-trip cost of all four legs, 17.8 basis points of their combined latest notional. On a pass, buy all four if the three peers rose, otherwise sell all four. Also measure separately how often the largest leg actually moves with the peers and the four-leg net result at the fixed ten-minute endpoint. The gap is a hypothesis about the next move; its past magnitude is observable and future catch-up is uncertain.

Use the same public production signals on both venues. Score all registered proposals with the existing chronological and independent-offer bracket models, $136.80 per block, original 3 contracts, 1% stop, 2% target, 10-minute maximum, 5× cap, 80% margin, $10 per-leg and $30 daily budget. Charge 5.9 bp fee plus 3 bp execution allowance on both sides, then stress costs at 1.5×. The controls are the reverse direction (follow the largest), and always long. Use each venue's product tick. Additional traded-open endpoint calculations at t and t+10 require positive size of at least three in each of the eight endpoint candles, charge costs on the actual two endpoints, and are reported separately from risk-checked simulations. Entry-minute total volume is a retrospective availability check. Unknown outcomes, known losses and known abstentions remain distinct. Use the existing campaign qualification per block, never admit on an isolated profitable result, and send zero orders in this replay.

</details>

<details>
<summary>November transfer of the registered three-versus-one breadth rule</summary>

Original file · [breadth_transfer_protocol.md](crypto-trader-skills/research/new-strategies/breadth_transfer_protocol.md)

Freeze before fetching November production input features or calculating these labels. Apply the exact [breadth rule and economic rationale](crypto-trader-skills/research/new-strategies/breadth_gap_protocol.md) on all 720 UTC :05, :20 and :35 clocks in each of November 11–20 and November 22–December 1, 2026 inclusive. These blocks are new to this specific rule but previously inspected for other strategies. Do not select subperiods.

Use official Delta India production five-minute BTCUSD, ETHUSD, SOLUSD and XRPUSD traded candles. The three latest eligible bars start at t−20, t−15 and t−10 minutes. Each must carry at least three contracts. At t−5 minutes their most recent close is available. Apply the original unique maximum three-contract USD notional, three peers' matching nonzero signs, opposite largest sign, peer median simple return, strict 17.8 bp combined-notional cost hurdle and all-four common direction. Use the original production multipliers. No recalibration or signal from a testnet feed.

Take the exact same selected clocks to the original archived testnet one-minute trade and mark histories and independently sourced production one-minute trade and mark candles, restricted in the portable execution file to t−1 through t+10 minutes. Score the pre-existing four-coin portfolio model and independently replan always-long and reversed controls at the same signal clocks. Three contracts each, $136.80, 80% portfolio margin, maximum 5× leverage, $10 per leg, $30 daily risk, 1% stop/2% target, ten-minute deadline, 5.9 bp fee and 3 bp drag each side; 1.5× combined-cost stress. Missing admitted exits suspend that chronological account for the remainder of its block. Also retain the original traded-open four-leg endpoint and largest-leg catch-up diagnostics requiring sufficient entry and exit minute activity across all four. Distinguish modeled returns, unresolved outcomes, and zero admissions. No portfolio orders. Do not grade the rule using favorable dates, substitute reconstructed five-minute features, or extend the window after seeing results.

</details>

<details>
<summary>Opposing large and small BTC taker flows</summary>

Original file · [btc_print_protocol.md](crypto-trader-skills/research/new-strategies/btc_print_protocol.md)

Previous basket tests bought when broad buyer turnover grew. They could not distinguish a shift in demand by large prints from the activity of smaller prints. Estimate this from Binance USD-M BTCUSDT aggregate trades with the exchange-reported buyer-maker flag. Aggregate records may combine underlying trades. One BTC of aggregate quantity is a fixed, human-readable cut, not an investor identifier. No claim is made about which participants traded.

Freeze all :05, :20 and :35 hourly UTC decisions during November 11–20 and November 22–December 1, 2026 inclusive. These historical blocks are disjoint and have been used in previous studies. Each block has 720 slots. Use transactions in [t−300 seconds,t−60 seconds), split into two consecutive two-minute halves. For each half calculate aggressive buy minus aggressive sell quote turnover in records of quantity at least one BTC and separately in smaller records. Buyer is aggressive when is_buyer_maker is false. Require positive observed volume in each size group, every source minute represented, and a nonzero large-flow sign shared by both halves. Require both small-flow signs to oppose the large flow and the overall first-to-last BTC print move to agree with the large flow. Take the large-flow direction in all four Delta markets. Count missing rows, nonpersistent large flow, nonopposing small flow and price disagreement separately. Archive daily official checksums and a deterministic portable minute reduction with price endpoints, signed category turnover and counts. Files may contain supplementary fields. Use named columns and validate identifiers, dates and source content before scoring.

At these fixed signal clocks test BTCUSD, ETHUSD, SOLUSD and XRPUSD, three contracts each. Use the established Delta four-leg historical planner, latest active prior minute, volume at the entry and closing minute, 1% stop and 2% target, ten-minute deadline, maximum 5× leverage, 80% margin, $10 planned loss per leg, $30 daily budget and $136.80 model capital. A sequential account with a missing admitted exit suspends for that block. Charge 5.9 bp fees and 3 bp drag on each side, 1.5× combined cost stress. Provide original, reversed and all-long alternatives on identical clocks, plus the signs of all candidate mark endpoints independent of candle entry coverage. Score testnet candles and production public candles separately. No actual order or post-test parameter change. Results from two previously inspected periods cannot establish worldwide novelty or future win probability.

Binance publishes the archive schema and daily SHA-256 checksum convention in its [public data repository](https://github.com/binance/binance-public-data#usd-m-futures). The [official archive](https://data.binance.vision/?prefix=data/futures/um/daily/aggTrades/BTCUSDT/) supplies the public files.

</details>

<details>
<summary>Does the buyer filter beat other clocks on fully covered prices?</summary>

Original file · [buyer_support_coverage_protocol.md](crypto-trader-skills/research/new-strategies/buyer_support_coverage_protocol.md)

The later Delta candle replay priced only five standalone accepted baskets. To determine whether this small subset distorted the result, compare every registered accepted and declined clock in the same 720-slot grid. Measure ten-minute open-to-open moves on both Delta India testnet marks and Binance perpetual trades on unchanged four-coin unit exposures. Apply the same 5.9 bp fee and 3 bp execution allowance each side and 1.5 times cost stress. Calculate counts, after-cost win proportion, gross/net and mean net per clock, positive days and results at each clock minute. The populations are disjoint and the entry filter is unchanged. These additional reference-price outcomes omit protection, depth, actual fees and chronology of fills. This diagnostic was designed after the first five historical candle outcomes were known. It is a test for sensitivity to missing prices.

</details>

<details>
<summary>Can aggressive buyers support a paid ten-minute demo trade?</summary>

Original file · [buyer_support_protocol.md](crypto-trader-skills/research/new-strategies/buyer_support_protocol.md)

Freeze this rule before joining the market features to the 65 historical demo baskets. The workbook baseline entered long and paid both sides on 209 actual trades. A filter must identify *when* the directional move can plausibly pay for those charges. This hypothesis requires both a growing share of buyer-initiated trading and a supported price move. Use the fixed four Binance USD-M perpetual references BTC, ETH, SOL and XRP, irrespective of which instruments a historical basket actually filled.

The decision timestamp for each original basket is the nanosecond UTC timestamp embedded in its original batch ID; verify that it predates every first fill. For a prospective clock use its scheduled timestamp directly. Define the cutoff as its UTC minute floor minus one minute. Using complete one-minute bars, compare the last five minutes ending at the cutoff with the immediately preceding five. For each coin compute the pooled fraction of quote turnover initiated by buyers in each window. A coin supports a long when (1) the later fraction is above one half and higher than before and (2) its last five-minute open-to-close return is positive. Require support in at least three coins, including BTC, and a median return across all four above the existing modeled 17.8 bp all-in round-trip hurdle. No retuning. Reject missing or zero-turnover windows.

First compare actual completed baskets from trade1.xlsx for acceptance versus abstention and the unfiltered baseline. Report verified leg and basket counts, strict four-distinct-coin results separately, gross, fees, funding, actual net, number of wins, complete-close drawdown and split by original chronological order (first 32, last 33). No outcome from a later bar enters the entry filter. These are observational matched-fill estimates in one previously researched market day; skip decisions do not imply new fills. Removing trades could change later account state.

Independently simulate the same decision rule on every :05, :20 and :35 clock on November 22–December 1, after the ledger's final exit. Use four three-contract Delta India testnet legs with the earlier 1% stop, 2% target and ten-minute cap. Require the original prior-activity, exchange product, cost, margin and risk checks. Include reversed and all-long controls (all-long equals the proposed direction on signaled clocks). Report all scheduled windows, retained independent baskets, censoring and full chronological account status. A 1.5× cost stress multiplies commissions and modeled execution allowances. Missing outcomes stay unknown. Repeatable profitable evidence on actual demo fills across different days remains necessary.

</details>

<details>
<summary>Would additional simulated margin change the quarterly-premium result?</summary>

Original file · [calendar_cash_protocol.md](crypto-trader-skills/research/new-strategies/calendar_cash_protocol.md)

The primary calendar-premium rule's $136.80 historical research account could not admit any four-coin basket on the two 2025 production windows. Its 2026 outcomes were already available when this extension was proposed. Fix **$1,000** as the sole alternative starting and standalone research balance before calculating alternative returns. This round figure tests whether funding the three contracts on four coins changes the conclusion. It is a hypothetical balance, without a deposit, leverage change, or instruction to place an account order.

Reprice every original signal, on every original venue and block, with the original sides and original market receipts. Change starting cash only. Keep the same 80% cash limit, max 5× leverage, $10 per leg and $30 daily planned-loss budget, mark-trigger brackets, three contracts per coin, ten-minute deadline, costs and unknown-exit suspension. All-long and reversed alternatives receive their own standalone plan and opening-price risk check. Show the same fixed signals at both cash levels, report newly priceable cases from original planning vetoes, base and stressed P&L, sequential net and drawdown where measurable. Missing testnet data remain missing. An historical comparison cannot establish that additional money in an actual account earns a profit. No balance search or rule change follows scoring.

</details>

<details>
<summary>Quarterly futures premium impulse across two anchors</summary>

Original file · [calendar_impulse_protocol.md](crypto-trader-skills/research/new-strategies/calendar_impulse_protocol.md)

Frozen 3 December 2026 before retrieving this candidate’s historical inputs or inspecting its returns. Delta backtest conventions and partial venue coverage were known beforehand. Test fixed inclusive UTC dates September 1–15 and November 1–15, 2025 and November 11–20 and November 22–December 1, 2026. Use each date's :05, :20 and :35 UTC opportunities every hour. No new threshold, direction, market or date after observing results.

BTC and ETH are the independent signal anchors. Use official Binance USD-M daily five-minute trade klines for BTCUSDT and ETHUSDT perpetual and the same base quarterly contract expiring 250926, 251226 or 261225 for the corresponding block. For each clock t, end the current fifteen-minute interval at t−5m. Each of its three closed five-minute bars must exist with positive volume on all four instruments. For each anchor, take ln(quarterly last close / first open) minus ln(perpetual last close / first open). Repeat for the twelve preceding, disjoint fifteen-minute intervals with the same coverage requirement. Select only when both current innovations have the same strict sign and both absolute magnitudes strictly exceed that anchor's own median of the twelve absolute innovations. Ties and zero abstain. A missing or inactive bar leaves the clock unevaluable. Include prior day of Binance inputs for warm-up. Preserve activity selection and the three direction estimates for every block even where margin makes the basket too large.

Positive selects long and negative selects short on BTCUSD, ETHUSD, SOLUSD and XRPUSD together. Compare the exact same signal clocks with the opposite direction and with all-long. Use three Delta contracts per leg, $136.80 starting capital, the existing basket planner and reserves, 80% margin, $10 per leg, $30 loss per India day, 1% stop and 2% target, exit after ten minutes. Use the archived Delta one-minute traded and mark series on each venue. Apply exactly the shared lag_response.trial / crosslead_v2 outcomes model: positive prior trade, adequate executable candle volume, full mark path for stops and target, active exit support, same-time endpoint assumptions, 5.9 bp per-side fee and 3 bp per-side drag, both at 1.5× under stress. Report unfilled or unresolved model events separately. Keep risk-admitted, fixed-start-cash standalone observations separate from the chronological candidate path with running cash and realized losses, suspending after any unresolved admitted exit. Controls receive their own standalone feasibility checks and matched observations use only the priced intersection. Give mark-to-mark ten-minute movement as a distinct direction diagnostic if available.

2025 evaluates calendar transfer within previously archived public market data; 2026 uses markets from prior studies. Neither is a new prospective observation. Call the candidate promising only if net after standard costs is positive on all priced production blocks, clears matched reverse and buy-only controls, retains positive combined stress returns, and has repeatable positive testnet settlements on both 2026 blocks. Any unavailable block or minimum condition keeps it unqualified. All results are models, not exchange orders. Publish hashes and bounds for the source archives, full clock counts, compact replay evidence, and checks for time ordering, costs and valid risk. No live orders.

</details>

<details>
<summary>Four-perpetual funding snapshot with a ten-minute position</summary>

Original file · [carry_window_protocol.md](crypto-trader-skills/research/new-strategies/carry_window_protocol.md)

Fix three disjoint complete calendar periods in 2026 before scoring: February, July and October UTC. Use production Delta India public market data for BTCUSD, ETHUSD, SOLUSD and XRPUSD, three contracts each. This study examines receiving funding through an actual position snapshot. The earlier Binance study followed a funding release and did not model a Delta payment.

Consider a position from five minutes before a UTC hour through five minutes after. At a verified common settlement the expected receiver is short a positive rate and long a negative one. Require four causal pre-entry published rates, their actual as-of exchange availability, a scheduled event for each credit, and expected funding above modeled round-trip 17.8 bp before considering execution. The original $136.80 cash, 5x, 80% margin, $10 per-leg and $30 day risk, 1% stop, 2% target and 26.7 bp stressed cost remain. Do not treat a rate observed after decision as a forecast, or a chart bucket as an account settlement. A ten-minute holding does not establish survival to the event. Never change the existing no-funding execution gate.

First calculate a deliberately favorable economic bound at **every hourly boundary**, including unscheduled hours, to cover 1/2/4/8-hour schedules. Assume simultaneously receiving the favorable absolute rate on all four assets irrespective of sign or actual settlement. Use maximum absolute FUNDING-candle high/low per leg from either adjacent hour, maximum underlying USD index high in those hours, and the lower of the traded-price lows for a conservative lower bound on round-trip costs. Each payment is quantity times underlying index times rate in decimal; the exchange's 0.01 percentage point is 0.0001 in decimal. This generous construction is a bound on reported chart values, conditional on coverage and on charts containing the actual applied rates, not a bound on undocumented rates. Require all 24 source-hour pairs per boundary to calculate. Report missing observations explicitly. A synchronized chart snapshot estimate can be given separately, using the funding and underlying index opens at the boundary.

Compare maximum funding dollars, maximum funding/cost ratio and equivalent bp separately for all three periods. Report the documented BTC UTC grid 00:00, 08:00 and 16:00 as a subset; product-specific historical settlement changes must be independently evidenced. If the generous bound reaches costs for a clock, inspect the finer historical rate, index, trade and mark records around decision, payment and exit, including actual risk/margin feasibility as identifiable. If the bound fails everywhere with complete evidence, reject the carry-only financing premise for those observations, without simulating or booking P&L. Unknown pre-announcement, final payment, port­folio costs, price-path gains, fills or confirmation are never fabricated. All requests are public GETs without credentials.

</details>

<details>
<summary>Two independently shortlisted source strategies as a four-coin vote</summary>

Original file · [catalog_blend_protocol.md](crypto-trader-skills/research/new-strategies/catalog_blend_protocol.md)

Freeze before evaluating the combination. Use the two existing Binance 30-minute studies explicitly identified in the December 3 workbook audit: the 46-case companion set and the 338-rule main set. Select every strategy within each of those studies that was positive after all modeled costs in both selection windows separately on BTC and ETH. Count a source once across repeated assets and pooled rows. This fixed rule selects #3506 Bear Power and #3874 Multi-Layer Volatility Band. The selections have small later samples and unsettled original exposure; they are research hypotheses. The fully settled, stressed pooled shortlist (#1482, #4623) was already tested separately at fixed sizes. Do not add strategies after seeing transfer returns.

Reconstruct the two source direction states on contiguous 30-minute UTC bars for each Delta testnet market. Primary input: 30 observed one-minute **trade** OHLCV records per half hour, with positive total reported volume. Separate reference diagnostic: 30 observed one-minute **mark** candles per half hour. A material gap resets both state machines. Warm up on the available earlier archive, initialize unknown until the source has actually called a direction, and require 13 continuous bars for 12 prior-close true ranges and the band's activation rules. Bear Power uses its actual branching expression, the source's literal price-unit levels (>10 short, <=1 long, otherwise previous sign), and reverse=false. The band uses default SMA(12), mean true range(12), outer multiplier 8.64 and all five original layer factors 1, .236, .382, .5, .618; each layer acts while fresh and rearms only when price crosses back beyond the basis as specified by the original. The source's optional basis exit defaults off. A latest entry call updates that source's vote. Do not simulate either source's original position-sizing or its order fills.

At :05 and :35 UTC, read the most recently closed half hour, ending five minutes earlier. Sum the two source votes on each coin. For an equal vote, favor the coin furthest below its 12-bar basis in mean-true-range units, corresponding to the band's own mean-reversion direction. A tie at the dividing rank abstains. Take the two highest-ranked coins long, the other two short, three contracts each. This new cross-sectional allocation is the test object. It does not add a fitted signal-strength threshold. Compare the original all-long ledger baseline, the exact reverse basket, and a fixed short-BTC/ETH, long-SOL/XRP basket on the same clocks to identify effects from the absolute price-unit thresholds. Use identical causal prices and costs for controls.

Test November 11–20 and November 22–December 1 UTC separately. The dates were used by other project research; this comparison remains retrospective. Use all registered clocks, including missing source votes. Apply the original $136.80 cash, 80% margin share, 5× ceiling, $10 leg and $30 IST-day reserve, 1% stop, 2% target, ten-minute exit, 5.9 bp fees and 3 bp execution allowance per side, stressed 1.5×. Original planner uses the latest closed active trade minute. The actual entry minute and chosen causal exit minute each require at least three reported contracts; no fabricated or delayed fill. Unknown entered exposure suspends its historical account. Report separate account, standalone and all-signal mark endpoint comparisons. Exact simultaneous displayed bid/ask requires captured books; candles alone measure sensitivity. Also check pre-existing dated native book receipts on the registered :05/:35 clocks with full ten-minute recording spans. No account order.

</details>

<details>
<summary>Measuring improvement in after-cost win probability</summary>

Original file · [comparison-design.md](crypto-trader-skills/research/new-strategies/comparison-design.md)

On November 19 IST, **49 of 209 actual long legs won (23.44%)**, while **14 of 65 entered baskets won (21.54%)**. Five symbols, varying basket composition and shared market exposure contributed to the same trading day. Commission was $21.81 and net P&L was −$23.90. Treating the 209 legs as independent misses within-basket dependence. One day cannot estimate between-regime variation. [Verified ledger analysis](crypto-trader-skills/research/workbook-analysis-2026-12-03.md)

The closest existing comparison found **10/35 modeled R6 basket wins versus 7/35 always-long wins** at identical clocks, +8.57 percentage points. Both lost money (−$16.58 and −$27.64). The sample pools three rules and selects previously settled baskets. The four-READY scorer already tests modeled per-trade win-rate and mean-net differences over 84 days using paired weeks, stressed costs, risk and drawdown. R6's gates test basket expectancy and coverage. Neither establishes improvement in actual win probability over the November campaign. [Matched R6 audit](crypto-trader-skills/research/new-strategies/paired-direction-audit.json) · [Four-READY scorer](crypto-trader-skills/crypto_skills/delta_candidate_score.py) · [R6 gates](crypto-trader-skills/research/new-strategies/round6-protocol.md)

#### A paired shadow comparison

Before the first observation, choose one frozen long/short candidate, such as R6 large-trader divergence, lock both execution models and record the start. Use twelve complete UTC weeks beginning the first Monday after registration. Each scheduled candidate proposal creates one paired offer. Log all other scheduled clocks, including abstentions and missing signals. The comparison estimates the value of **direction at the candidate's chosen times**. It cannot identify the value of choosing those times.

Shadow A follows the candidate. Shadow B goes long the same four coins. At each offer save the decision ID, public tape and identical opening cash/exposure assumptions. Both shadows use three contracts per coin, the same order type, lifetime, ten-minute exit policy and risk limits, with side-specific executable prices and depth. Each pair starts from the same state. Actual candidate fills, if independently authorized, form a third record. Comparing actual A with shadow A reveals execution-model discrepancies. Comparing shadow A with shadow B keeps execution assumptions consistent.

Calculate net dollars per offer as signed fill P&L less commissions plus signed funding and rebates. Include all partial fills, exits and cleanup costs. Charge modeled drag once. Actual fill prices already include slippage. A resolved offer wins if net is strictly positive. A verified veto or no-fill with zero charges contributes zero. Uncertain exits, fill status, fees or funding remain unknown.

For `N` fully observed pairs, **win-rate difference = (A-only wins − B-only wins) / N**. Report both discordant counts, mean paired dollar difference, net totals, coverage and each arm's win rate among fully filled, settled baskets. A zero denominator yields an undefined rate. Across *all* offers, bound the difference by assigning unknown wins 0 in A and 1 in B for the lower bound, then reversing those assignments for the upper bound. Unresolved dollar P&L remains unknown.

At the fixed end, resample whole paired weeks for a 95% interval, recomputing the ratio and reporting active weeks and empty draws. Sparse coverage may leave the result inconclusive. Review operational safety as usual. Early performance, selection among additional versions and extensions after viewing outcomes cannot supply confirmatory evidence for this comparison.

**Later actual comparison, under separate authorization.** Pair consecutive non-overlapping public signal opportunities independently of private account outcomes. Randomly preassign AB or BA with equal probability within each pair. Execute only the assigned arm and shadow the other. Retain assignments, vetoes, no-fills and unresolved exits. Compare actual outcomes by assignment using the paired randomization, reporting opening balances, exposure carryover and any unmatched final offer. This estimates an actual policy difference in the new period. It cannot recreate the November regime.

</details>

<details>
<summary>External aggressive-order absorption</summary>

Original file · [crosslead_v2_protocol.md](crypto-trader-skills/research/new-strategies/crosslead_v2_protocol.md)

Registered on December 3, 2026 before retrieving any returns for this study. A taker buying heavily on Binance without lifting the futures price suggests passive sellers are absorbing demand. Test whether those sellers subsequently lead the short-horizon move on Delta. This differs from comparing the absolute prices of two venues. No prior claim of originality beyond this project's catalogue or of profitability is made.

Use BTC, ETH, SOL and XRP Binance USD-M perpetuals against the corresponding Delta India testnet USD perpetuals. At UTC minutes 05, 20 and 35, take 35 uninterrupted one-minute Binance bars ending one full minute before the decision. Divide into seven consecutive five-minute blocks. Compute quote-notional imbalance as twice taker-buy quote volume divided by total quote volume, minus one. A coin shows absorption when the last block's absolute imbalance is at least 0.10 and at least the median of the previous six absolute imbalances; its quote turnover is at least their median turnover; and its return from block open to close has zero or opposite sign to that imbalance. Require at least two coins showing absorption, including BTC or SOL, and a nonzero last imbalance on each coin. For all four legs assign the opposite side to each coin's own five-minute imbalance. The controls use identical clock and size with opposite pattern or always-long. No refit.

Use two chronological retrospective blocks, November 11–20 and November 22–December 1 inclusive, 2026 UTC. Report December 3 00:00–02:45 UTC separately as a later pre-registration diagnostic. Prior research used some Delta dates; external taker-imbalance labels for this candidate and this combination of clocks were not used for development. Separately register December 3 decisions at 03:20 and 03:35 UTC as future blind checks, whether they signal or not. Query complete external bars after their close and before the decision to verify prospective prediction timing. After the horizon, append one-minute Delta price checks. A missed prospective clock remains missed.

Use four distinct three-contract legs, ten-minute maximum hold, original 1% stop and 2% target, 5.9 bp fee and 3 bp execution allowance per side, and 1.5× cost stress. The approximate starting cash is $136.80 per historical block, with the established planner, 80% combined margin cap, $10 per-leg and $30 IST-day loss caps. Recheck reserve at the observed entry price. Use only an active trade bar at the exact entry minute. Use mark-trigger / next trade-minute open as the primary exit proxy as implemented in residual_minute. If a basket's exposure opens and settlement is unknown, stop further admissions in that block. Retain all later signal clocks for isolated comparisons on mark endpoints, independently of execution eligibility. Primary outcome comparisons must pair the same observations. Neither public bar prices nor aggregate taker imbalance establish private fills. Require repeat positive base and stressed basket performance, adequate multi-day evidence and prospective execution confirmation before any profit claim.

</details>

<details>
<summary>Independent-day analogues for a four-coin cost forecast</summary>

Original file · [day_analogue_protocol.md](crypto-trader-skills/research/new-strategies/day_analogue_protocol.md)

Freeze before scoring this candidate. Train only on March 16–31 and the first 15 UTC dates of May, June, July and August 2026. Test the first 15 UTC dates of October and November 2026 separately. Use sealed Delta four-market trade and mark archives. Other studies have used these dates. This is a chronological retrospective evaluation. The candidate is a workbook-informed alternative to a single all-long trade or a standalone momentum/band signal. Three contracts have different dollar exposures across symbols. The question is whether earlier days with similar pre-entry market conditions can select a basket that pays costs.

Use only :05, :20 and :35 UTC, with ten minutes until the endpoint. Require four positive-volume last trade bars and seven consecutive completed five-minute marks per coin. Represent each market by its last ten-minute log mark change, its preceding twenty-minute log mark change, and the average absolute five-minute log return over the six increments. Scale each feature separately by the training-sample interquartile range, replacing zero with one. Use unweighted squared Euclidean distance across the twelve dimensions. The training label per asset is its mark open at t+600 divided by its mark open at t minus one. The latest possible training endpoint precedes either test period. Make no substitutions for missing source data.

For each test opportunity find the single nearest eligible observation on each distinct training UTC date. Within-date distance ties favor the earlier timestamp. Rank dates by distance, then UTC date. On the closest eleven dates choose each coin's direction by its median label. Abstain on a zero. On the next eleven separate dates, compute the net mark return in dollars of these fixed sides using the test decision's preceding trade close for notional and each analogue's return for its projected exit. Charge 1.5 times (5.9 bp fees plus 3 bp drag) per side on entry and adjusted exit notionals. Enroll only when six or more of these eleven comparisons win and their mean stressed P&L is positive. The two sets of eleven days serve different purposes. Ports to the live market must use a training snapshot fixed in advance. Do not search a different neighbor count, cost or threshold after scoring these blocks.

Compare all qualifying ten-minute held-out markouts with always long and all signs reversed on the identical clocks. Report forecast availability, activation frequency and all eligible outcomes before the eleven-day check as a selection diagnostic. Independently score the proposal through the existing sequential four-market simulator with its original cash, daily risk, fee, slippage, ten-minute deadline, margin and suspension rules. Mark endpoints and simulated fills are distinct. Require both held-out blocks to meet the campaign's historical qualification, including at least 30 settled baskets on 10 days, positive net and stressed P&L and positive lower day-bootstrap mean, with no unresolved attempts. Inspect mark-trigger and marketability evidence before any demo enrollment. No order authority in this study.

</details>

<details>
<summary>Four-coin depth replenishment, prospective public test</summary>

Original file · [depth_replenishment_protocol.md](crypto-trader-skills/research/new-strategies/depth_replenishment_protocol.md)

Register three nonoverlapping decisions on December 3, 2026 at 03:15, 03:30 and 03:45 UTC. Record Delta india_testnet public ob_l2 snapshots of BTCUSD, ETHUSD, SOLUSD and XRPUSD on one connection. Record local receipt time, monotonic time, exchange book-update and publication timestamps. Keep all three clocks even if the connection ends or a coin has no suitable snapshot. This study has no private order authority.

The original demo workbook's 42 gross winners that lost after costs motivate testing displayed liquidity before assessing returns. Earlier depth ranks used top-of-book queues. Here the prediction depends on whether the near queue grows against the direction of the deeper book while the midpoint holds steady. The following rule is fixed before capture. At t−20s, t−10s and t take the last snapshot received strictly before that time. Require each local age <=2s, at least 8 valid sorted price levels on each side, an uncrossed book, at least three contracts at each top, and exchange publication minus last update between 0 and 3 seconds. Require three increasing book-update timestamps per coin. These relative clocks describe the public feed and cannot prove exact network delay.

For each symbol calculate (bid contracts minus ask contracts) divided by their sum, separately for levels 1–2 and levels 3–8. Buy if the near imbalance rose monotonically over the three snapshots by at least 0.20 in total, the last near imbalance is positive, the last deeper imbalance negative, and the midpoint moved at most one initial spread across the endpoints. Sell using symmetric conditions. At least two legs, including BTC or SOL, must exhibit the full pattern. For other legs use the sign of their near imbalance change from the first to the last sample. A zero sign on any leg prevents the four-coin proposal.

For each predeclared decision, independently keep first receipts per coin strictly after t and t+600s within two seconds of those boundaries. Use the same book validity conditions. Measure ten-minute directional public markout at the entry ask/exit bid for buys and entry bid/exit ask for sells, with three-contract units and 5.9 bp fee plus 3 bp execution allowance per side; include all-reversed and always-long controls at identical clocks. Report availability and signal opportunities separately. Also report outcomes if strict exchange publication <= local receipt is required, without assuming a clock correction. Insufficient evidence is missing. These are quote-based endpoint comparisons. They omit fill paths, margin admission, funding postings, bracket triggers and private orders, so cannot count toward the three qualified strategies. No parameter refit after observing these clocks. [Delta feed fields](https://docs.delta.exchange/#ob_l2)

</details>

<details>
<summary>EUR and tokenized gold priced in dollars</summary>

Original file · [dollar_anchor_protocol.md](crypto-trader-skills/research/new-strategies/dollar_anchor_protocol.md)

Freeze before examining returns. Use Binance spot EURUSDT and PAXGUSDT as secondary-market trading references. Multiply each by contemporaneous US dollars per USDT on Coinbase Exchange USDT-USD. Physical gold and institutional foreign-exchange quotes are outside this study.

Test November 11–20 and November 22–December 1, 2026 inclusive. Use Monday to Friday only, 13:00 inclusive through 16:00 exclusive UTC. Score each :05, :20 and :35. For decision t compare the closed prices of five-minute bars ending exactly at t−20 and t−5 minutes, with no forward filling. Binance five-minute opens are stamped at t−25 and t−10. Coinbase uses the closes of its five-minute bars at those same opening timestamps. Require positive observed volume and prices in all six source bars, including USDT-USD, else classify missing. Both USD-denominated percentage returns are simple ratios minus one. If either is zero or signs disagree, abstain. If both agree, take their common sign only if the smaller absolute move strictly exceeds 17.8 basis points. This is a fixed round-trip cost hurdle, independent of market volatility. Four identical directions across BTCUSD, ETHUSD, SOLUSD and XRPUSD. Separately show all nonzero sign consensus ignoring the size hurdle as a diagnostic, with the identical controls and independently reset accounts. No threshold selection or alternate market session.

Score the frozen dates on historical Delta demo and production public candles. Use three contracts per market, 1% stop, 2% target, ten-minute deadline, 5.9 basis points in fees and 3 basis points of drag on each side, 1.5× combined stress. Use previous active minute plus at least three contracts at execution and exit, 5× leverage ceiling, $136.80 starting cash, 80% portfolio margin and $10 per-leg and $30 daily planned loss limits. Use existing adverse-first ambiguous mark-bar policy, prior-minute close and next-minute-open conditional execution. Sequential accounts suspend on an unknown admitted exit. Compare the candidate, all-long and reversed directions on matched signal clocks. Report modeled entry/exit coverage and endpoint estimates separately. Two historical blocks were previously used in related studies. Market candles do not establish executable quotes at the open. No account orders.

</details>

<details>
<summary>Two independent dollar references for a delayed Delta trade print</summary>

Original file · [dual_usd_protocol.md](crypto-trader-skills/research/new-strategies/dual_usd_protocol.md)

The prior buyer-flow test lost money on the original demo fills. The March repricing filter depended strongly on the venue's absolute price level. This new rule asks whether two separate, currency-aligned markets corroborate the remaining price dislocation. Freeze the November 11–20 and November 22–December 1, 2026 UTC windows and all :05, :20 and :35 hourly decisions in each. Keep BTC, ETH, SOL and XRP, three contracts per symbol, with their registered Delta contract units. Previous studies used the same dates. This is a retrospective comparison.

Use Coinbase Exchange five-minute USD spot candles for all four coins and USDT-USD, and Binance USDT perpetual one-minute candles. End source features five minutes before decision. For six contiguous earlier five-minute closes and the latest seventh close, match each spot close to the final Binance minute close in its five-minute interval and convert that Binance price to USD at the corresponding USDT-USD close. Require every external source price, positive Coinbase volume and a positive Delta mark price in each matching final minute. For each of the two external markets and each coin, calculate the median of the six earlier Delta-mark-to-external-price ratios. Multiply the latest external price by that median. Both independent resulting dollar targets must be on the same side of the latest active Delta testnet trade close (same final feature minute). Choose the less distant target for each coin. Predict a move halfway to the selected target. Sum the signed projected gains at three contracts; require expected gross room strictly greater than 26.7 bp of basket notional.

At next observable entry repeat the same half-gap comparison at the four actual entry-minute opens. Abstain if any leg has crossed its target or the remaining basket room is insufficient. Use original prior-volume checks, margin/reserve, 1% stop, 2% target, ten-minute deadline and three-contract minimum minute volume at entry and exit. Commission 5.9 bp and execution drag 3 bp per side, stress 1.5x. Compare all-long and reversed at the same entry prices. Count failed, unpriceable and reprice-vetoed proposals separately. Chronological account starts from $136.80 in each test block, suspends when an admitted basket cannot be settled, and has $10 per-leg/$30 daily planned risk checks. External target agreement and candle opens cannot establish actual executable prices or actual net P&L. No account orders.

Reference feeds: [Coinbase public product candles](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-product-candles) and the [registered Binance and Delta minute archives](crypto-trader-skills/research/new-strategies/crosslead_v2_manifest.json).

</details>

<details>
<summary>Prospective cross-coin liquidation exhaustion</summary>

Original file · [event_clock-protocol.md](crypto-trader-skills/research/new-strategies/event_clock-protocol.md)

Freeze on December 2, 2026 before 21:16 UTC. Use only new Bybit and Delta receipts strictly after 21:16:00 UTC through the existing Bybit run's scheduled end at 22:27:43.592 UTC, or its earlier termination. Discard all earlier events and market observations, including the 27 design items. No replacements or refit. Observe only the registered Bybit mainnet and Delta India testnet runs.

**One rule.** After at least sixty seconds of uninterrupted acknowledged Bybit coverage since enrollment or reconnect, group fresh, unambiguous items by local receipt millisecond. At each group, look back sixty seconds inclusive. Require at least two distinct coins with liquidations of the same position side, including a current item, and no opposite-side liquidation in the window. A stale, ambiguous, pre-ack or otherwise unusable item invalidates that window. A long-liquidation cluster proposes buying all four Delta contracts, a short-liquidation cluster proposes selling all four. This tests a rebound after broad forced positioning, independent of bankruptcy-price extrema or future prices. Reserve ten minutes after every qualifying proposal, including a veto. Any unresolved exposure suspends additional entries.

**One basket.** BTCUSD, ETHUSD, SOLUSD, XRPUSD, three contracts each, no partial opening. Require four fresh two-sided, strictly uncrossed Delta books with displayed depth of at least three on the entry side at decision and 250 ms later. Both receipts and exchange/publication clocks must be no older than three seconds, without a same-millisecond cross-process tie or intervening feed break. The entry proxy crosses the ask to buy or bid to sell at the latter observation. Use the archived public product tick and contract values, $136.80 starting illustrative cash, fixed 5× maximum, 80% cash margin ceiling and the registered basket reserve helper with $10 per leg and $30 daily aggregate loss allowance. Recheck using the modeled entry prices. Reject UTC hourly funding boundaries including entry or the ten-minute hold.

All four modeled fills share the same entry clock. At one-second intervals through entry plus exactly 600 seconds require fresh, continuous executable liquidation books for every still-open leg. Sell longs into the bid or buy shorts at the ask. Use tick-rounded 1% stops, 2% targets, the executable quote for an adverse stop gap, and no favorable improvement beyond the target. Require enough displayed depth for the full three contracts on exit. At the exact deadline use the executable quote. Missing evidence or a stream break after modeled entry leaves complete basket P&L unknown. A live right edge remains pending until the required tape seals. Intrasecond bracket touches are unobservable. Model taker commission at 5.9 bp and extra drag at 3 bp per side plus actual modeled spread crossing, and report stress with commission and drag ×1.5. Post resolved net to cash and charge each losing leg's net to the daily loss allowance. Public book sizes do not verify exchange fills.

Report enrolled receipt count, coherent proposals, veto reasons, entries, pending/unresolved and complete modeled basket gross, fees, drag, net and stress. A win is a strictly positive net basket. Return unavailable win rate with zero closes. The fixed capture lasts about 72 minutes within one market regime. Results are descriptive and authorize no orders.

</details>

<details>
<summary>Demo execution measurement · prospective pilot</summary>

Original file · [execution-study.md](crypto-trader-skills/research/new-strategies/execution-study.md)

The purpose of the first on-account trial is to measure whether four independently justified passive bids can be submitted, canceled, filled and reconciled within the agreed test limits. The user authorized Delta India demo tests. Keep the old trade1 campaign paused. Its ledger is an input to this research.

The candidate for the first controlled trial is the frozen round-3 peer_dip_bid rule. It had mixed historical results and +$7.41 after modeled costs across 119 resolved extension trades. This choice is exploratory. The original strategy qualification remains failed. Report execution probability and net trade results independently, retain zero fills, and require separate prospective evidence for claims about profit. Other rule families cannot borrow this trial's results.

Register at most one four-symbol trial batch in the first operational checkpoint. Use three contracts per symbol, BTCUSD, ETHUSD, SOLUSD and XRPUSD. Require all four long proposals generated by the unchanged rule from 24 closed five-minute bars, fee-aware passive limits, viable marks strictly inside each bracket, and fresh placement-time books. Time eligibility is the subsequent one-minute placement opportunity defined in the existing protocol. Never replay an expired opportunity. The dedicated testnet-only adapter must verify identity and fresh private account state, complete same-day realized loss and fees/funding, per-leg planned risk incl. fees no more than $10, portfolio daily-loss headroom $30, and combined margin plus reserves within 80% of available USD. Historical or illustrative balances cannot sign off a batch. Use only verified leverage up to 5x. Any required leverage adjustment needs verified per-product settings with no pre-existing orders or exposure; older unrelated workers stay held.

Each order must use a deterministic ID, post-only GTC limit and attached protective mark-trigger stop and target. The broker cannot guarantee atomic execution across four products. Stage all four before sending, collect acknowledgements, revoke incomplete admission and retain ownership evidence for every accepted leg. Request cancellation of any remainder at expiry, record actual acknowledgment time including any lateness, and manage owned residual fills until flat. A ten-minute exit runs from the earliest confirmed fill, including a partial fill. Reconcile any timeout by ID before retrying. Never use a public print as evidence of a user's fill. Future order deployment requires a tested broker adapter, a running supervisor able to restore its durable journal, current experimental permission, and the hard account checks above; live trading funds are outside scope.

Preserve a testnet-private journal of signal/placement/accepted IDs, fills, cancellations, actual prices, commissions, funding and balance postings. Publish only the reviewed shareable ledger and summary. A declined or unfilled batch is execution-quality evidence and cannot be assigned a zero-return winning trade. Stop entries pending resolution of any ambiguous outstanding order or position.

#### Running and verifying the first trial

The public observer stores each decision and its later placement in distinct records. The default supervisor command checks the current pair and the authenticated testnet account. The armed command accepts one exact UTC decision slot and one frozen rule version. A read-only review records a decline when any market, time, inventory, margin or risk check fails. The optional margin adjustment uses a fresh, account-bound approval for that same slot, queries the new product setting and repeats the entire preflight.

The private journal admits at most one batch in this study checkpoint. On restart, recovery disables new entries and follows existing private receipts through cancellation or owned reduce-only closure. A shared deadline starts at the earliest owned fill. An elapsed timer requests action; the exchange acknowledgment and actual exit time determine whether it was on time. Settlement requires linked orders, fills and wallet postings. An unfilled terminal order retains an empty P&L. Pending deposits, journal records and order IDs are excluded from the public research summaries.

Run the following with the local Python environment that contains the pinned Delta Exchange MCP 0.7.2. The final two commands recover an existing cohort and independently check its settlement.

```powershell
python -B pilot_supervisor.py
python -B pilot_supervisor.py --recover
python -B pilot_settlement.py
```

The account supervisor has passed synthetic end-to-end tests covering all four accepted orders, partial fills, lost replies, scoped cancellations and time-based exits. Only a subsequent testnet order receipt establishes a real paper order. The locally saved settlement outcome can be rebuilt by the reconciliation command.

</details>

<details>
<summary>Cross-sectional volatility-band convergence</summary>

Original file · [family_transfer_protocol.md](crypto-trader-skills/research/new-strategies/family_transfer_protocol.md)

Freeze before scoring. Catalogue ID 3874, Multi-Layer Volatility Band, had positive after-cost results in both BTC and ETH in each of the two 30-minute Binance selection windows. Its default source used the SMA of 12 closes, mean true range over 12 bars, a 0.72 scale and a 0.236 first inner layer. Each asset also had an unsettled position in each window. This experiment transfers the band idea into relative-value signals across four Delta markets. It tests a new specification, not the original strategy or its equity curve. [Catalogue evidence](crypto-trader-skills/research/delta-pine-liquid-replay.json)

Calculate only from Delta India testnet mark bars. At five-minute decision clocks, retain complete 30-minute UTC blocks ending at least a full minute earlier. Use 13 complete blocks to make 12 true ranges with their prior block close. Let z be (latest embargoed one-minute mark close minus the mean of 12 completed half-hour closes) divided by the mean of those true ranges. Center each z on the median across BTC, ETH, SOL and XRP to remove a common normalized market move. Buy the two lowest z scores and sell the two highest. Reject a tie at the middle rank and require at least one centered score to exceed the source's first inner band, 12 × 0.72 × 0.236 = 2.03904 true ranges in absolute value. Expect one third of relative dislocation to converge by ten minutes, proportional to the ratio of the hold time to the 30-minute chart; require the resulting projected gross USD across original three-contract sizes to exceed 17.8 basis points of basket notional. This is an assumption to test. Fit no parameters and retain vetoes.

Historical diagnostics use November 11–20 and November 22–December 1, 2026. These dates were studied under other rules and do not establish independent confirmation. Inspect each five-minute grid except hour-crossing holds including entry or exact exit on an hourly funding boundary. A modeled four-coin portfolio may hold one basket at a time. Use the original $136.80 cash, 80% group-margin allocation, up to 5× leverage, $10 per leg and $30 IST-day loss controls; exact three-contract sides, active entry trade minutes, 1% stop/2% target at mark, next-minute active trade after the trigger, exact ten-minute exit, 5.9 bp fee and 3 bp execution allowance per side, with 1.5× cost stress. Suspend the block after unknown entered exposure. Compare always long and reversed sides on identical clocks. Calculate mark endpoint diagnostics before admission.

Additionally inspect four previously collected public native bid/ask archives (two December 2 microtapes, the December 3 microstructure tape and the December 3 transport extension). Use only fully bounded decision clocks with 10 minutes of source duration and publish all eligibility failure counts. At entry and at a mark-trigger exit or deadline require the original strict observed fresh, adequately sized executable side on Delta. Mark bars determine the trigger at minute close; capped target proceeds, actual adverse quote, margin and fees apply. Include each clock once only. The archives were used to investigate liquidity earlier, so this is an execution diagnostic.

Blind check on the December 3 03:20 and 03:35 UTC clocks. Before each clock, independently fetch the embargoed mark bars and seal the direction or veto. Use the already registered paired public Delta entry/deadline book receipts of the external-flow observer. The two hypotheses share clocks, not a directional feature. Do not backfill a late decision. Report public endpoints separately from protected simulated outcomes and account executions. Require repeat positive stress/base net across independent market days, paired controls, observable execution and sufficient forward evidence to qualify. No private orders.

</details>

<details>
<summary>What did the market do while the 209 demo longs were open?</summary>

Original file · [fill_reference_protocol.md](crypto-trader-skills/research/new-strategies/fill_reference_protocol.md)

Use the recorded mark and spot references attached to the exchange's actual opening and closing taker fills for every verified position in the canonical trade1.xlsx Trades sheet. There were 209 positions in 65 baskets. Match both fills, quantity, prices, fee, funding and time to the ledger. Aggregate by coin and basket. Keep private fill records, account identifiers and order identifiers local.

For quantity q and the two fills, calculate spot-reference movement q × (spot exit − spot entry), the change in the mark-minus-spot basis, entry contribution q × (mark entry − paid price), and exit contribution q × (received price − mark exit). Sum the four to recover gross, then subtract actual fees and add signed funding to recover net. Report how often the reference move pays the observed fees, how frequently actual and reference-only outcomes disagree, and the signed and absolute gross contributions. Mark and spot are exchange-provided reference values at fills. Neither is an executable bid/ask. A difference can contain basis, spread and timing. The identity alone cannot separate those causes.

Freeze one diagnostic for the next decision. For each coin of each historical basket, retrieve its most recently exited original trade whose exit was strictly before the current batch's recorded creation time. Only use earlier published market/reference observations as a research assumption. Require an observation on every proposed coin, younger than one hour. On each prior trade compute its signed spot return and the sum of its observed fees plus adverse execution versus the mark, floored at fees, per entry spot notional. For the proposed basket weight each prior return and cost rate by three contracts at that prior exit's spot price. Select the original all-long basket only when total projected movement exceeds total projected cost. An unchanged or negative projected move cannot cover that cost. Compare accepted, rejected and missing-history baskets on the actual unchanged fills. Run the prior-trade filter retrospectively on all 65 and the fixed BTC/ETH/SOL/XRP subset. Report first 32 versus last 33 and positive, negative and unresolved cases. In this replay the original sampling portfolio traded even when the hypothetical filter declined, so continued availability of past observations is conditional. No alternative age, weights or sign will be selected on this sample. A single trading day cannot qualify a signal or establish out-of-sample win probability.

</details>

<details>
<summary>Can earlier fee-cover rates identify the next basket with room to pay costs?</summary>

Original file · [frontier_predict_protocol.md](crypto-trader-skills/research/new-strategies/frontier_predict_protocol.md)

Freeze before computing joined features and labels. This study uses archived versions of trade1.xlsx in the project commit history. A prior trade may enter the estimator only if a prior workbook snapshot already marked it verified, the recorded last exit preceded snapshot creation, and the snapshot commit timestamp is strictly earlier than the current basket decision. Use the latest eligible snapshot, never fill creation time alone. Ignore any provisional rows. All predictor values come from that historical copy. Concurrent basket members cannot enter one another's predictors. Resolve exact equal last-exit times at the three-row lookback boundary by excluding that basket from scoring. Exclude ambiguous latest simultaneous snapshots. Specify the verified population from the original recorded baskets, which assumes the observed coin composition is known at admission and cannot simulate unsubmitted/rejected coins.

The side-blind historical leg outcome is whether the absolute price P&L plus signed long funding taken inside the absolute value exceeds recorded fees. This gives the prior best-of-two-direction ceiling with opposite funding. For each proposed coin compute its last three verified leg success rates minus its expanding all-prior verified same-coin success rate. Require at least four observations per coin. Average these rate differences with equal weights across the recorded basket. A strictly positive score means high expected fee-cover room; zero ties and negatives mean low. No learning from future baskets, threshold search, strategy direction inference or change of candidate during evaluation.

The primary next-basket label uses the already published common-direction ceiling: absolute value of total gross plus total signed long funding, less all fees; positive means cost-coverable. Primary economic result is that ceiling in dollars. Report actual long P&L alongside the ceiling to show whether any selection improvement carried to cash. Also record the unconstrained independent-coin ceiling as descriptive, without using it to choose the predictor.

Unit is a decision basket. Show scored vs missing, chronological first 32/last 33, high/low predicted vs observed 2×2, AUC with half credit for tied scores, difference in observed positive proportions, and 95% percentile uncertainty for this difference using 4-basket contiguous circular block resampling over original chronology (4,000 draws, fixed seed 20261203). Missing scores retain their chronological slots. Repeat the same summaries by chronological half without selecting a winner. With one IST day, intervals do not measure across-day generalization.

For each chronological half and exact coin composition, compare selection with all eligible baskets in that stratum at equal aggregate recorded planned-risk dollars. Weight the all-scored cash and ceiling totals by selected risk divided by all eligible risk. Fractional weighting is a retrospective comparison, not a realizable order. Report full-exposure baseline, selected results, matched expected baseline, and selected-minus-matched dollars, plus the number of mixed-selection strata supporting discrimination. Check the aggregate labels for all 65 baskets against the frozen [payoff frontier](crypto-trader-skills/research/new-strategies/payoff_frontier_results.json). Do not place orders or publish IDs.

</details>

<details>
<summary>Four-market positioning after an external funding payment</summary>

Original file · [funding_release_protocol.md](crypto-trader-skills/research/new-strategies/funding_release_protocol.md)

Use settled Binance USD-M funding rates as public information for a subsequent Delta India testnet trade. The hypothesis is that hedges built to receive unusually rich funding can unwind after payment. Predict an upward relative move in the two markets with the largest funding surprises, and a downward relative move in the other two. The archived Binance payment timestamps establish the historical observation label. They do not establish precisely when the rate was first returned over the network. No Binance cash flow is credited to a Delta trade. The earlier 209-trade ledger motivates measuring both costs and a long-only control. [Funding-rate history](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History)

Freeze the rule and two evaluation blocks before fetching funding outcomes. Use October 1–15 and November 1–15, 2026 UTC. Enroll 00:05, 08:05 and 16:05 UTC each day, giving 45 scheduled decisions per period and avoiding a Delta hour boundary for the ten-minute hold. Require a Binance funding event on all four perpetuals in the first 60 seconds of the applicable UTC hour. For each coin, normalize the latest and the six preceding rates to eight hours using their respective measured inter-event time, rounded to the nearest whole hour (accept 1–24 hours, within 60 seconds of the rounded interval). Missing history means abstain. Calculate the latest normalized rate minus the median of the previous six. Require the largest to exceed the smallest by at least 0.0001 and the second and third ranked values to differ. Take three contracts on each of BTCUSD, ETHUSD, SOLUSD and XRPUSD, long the two highest and short the two lowest. The one-basis-point threshold describes cross-market funding dispersion. It is no estimate of the subsequent price change.

For every signal retain ten-minute Delta mark-open comparisons for candidate, reversed and always-long directions. Also measure the same signed basket one hour later as a timing control. Charge 5.9 bp commission and 3 bp execution allowance on each side of each position. Replay candidate signals chronologically on the four Delta markets with the established $136.80 starting cash per block, 80% allocation, 5× leverage cap, $10 planned risk per leg and $30 daily loss cap. Require an active preceding traded minute, active entry minute, a fresh opening reserve calculation, 1% mark-triggered stop, 2% target and ten-minute deadline. Use the existing minute-trigger model, including adverse-first ambiguity and next-minute execution evidence. Suspend new modeled admissions for that block after an unresolved exit. Keep incomplete entries and exits in the report. Controls at mark endpoints are independent of account admission. No exchange orders. Require 30 closed baskets on ten days in each block, positive base and stressed net, positive day-cluster lower expectation and zero unresolved attempts before considering promotion. These historical market days have appeared in other studies.

</details>

<details>
<summary>Fixed coverage-only calendar for later candidate tests</summary>

Original file · [holdout_calendar_protocol.md](crypto-trader-skills/research/new-strategies/holdout_calendar_protocol.md)

Before inspecting archives for overlap or checking exchange coverage, register September 1–15 and November 1–15, 2025 inclusive (UTC). Both are fixed contiguous 15-day blocks. Use every calendar date, even if a venue serves no history. The choice is the two dates specified in the assignment; do not replace missing days, search for a better period, or select by volatility, direction or profitability. Future candidate rules must be fixed before any price outcome on these blocks is evaluated. Record any historical overlap discovered later and do not promise untouched data beyond the scope inspected.

For Delta India testnet and public production separately, request one UTC day at a time, one-minute trade and MARK: candles on BTCUSD, ETHUSD, SOLUSD and XRPUSD. Keep the unmodified response in private scratch and a public URL and SHA-256 per response. Check only whether timestamps are unique, aligned and within bounds; OHLC fields are present, finite and positive with low ≤ open/close ≤ high; trade volume is present, nonnegative and integral. A mark series need not contain volume. Never derive price changes, directions, volatility, signal outcomes, model scores or profit. Publish only counts and timestamp eligibility masks, independent of direction, together with source hashes. Repeated or malformed data are excluded. A successful empty response is distinct from a failed request.

Schedule UTC minutes 05, 20 and 35 of each hour, or 72 clocks per day. Ten-minute endpoints remain within the UTC funding hour. Count three nested four-coin conditions. (1) Each coin has a valid trade candle with at least three contracts at the entry minute and the minute exactly ten minutes later. (2) Every minute from entry through exit inclusive has a complete trade bar of at least three contracts and a valid mark on every coin. (3) The preceding 65 consecutive minutes also have valid trade and mark bars with at least three contracts in each trade minute on all coins. Only history inside the registered block can satisfy the warm-up. Compute the same conditions at identical clocks on both venues jointly. A trade candle's volume cannot establish executable size at its opening price. Do not use this feasibility check to admit a strategy. Record the age of the selected dates and the limitations of venue regimes, data reuse and prior archive searches.

</details>

<details>
<summary>Trade direction from the first reported monthly CPI figures</summary>

Original file · [inflation_execution_protocol.md](crypto-trader-skills/research/new-strategies/inflation_execution_protocol.md)

Freeze before querying event-window market returns. Use all actual US BLS CPI releases published January 1, 2025 through December 2, 2026 as reconstructed by the vintage-source audit. Compare the current reported seasonally adjusted month-over-month changes for both all items and all items less food and energy with each series' **first published** change for the immediately preceding data month. Both strictly accelerating proposes selling the four perpetuals; both strictly decelerating proposes buying them; ties, disagreement or unavailable adjacent vintage abstain. No economist forecast enters the rule. The earlier release-price continuation experiment inferred direction from five minutes of crypto returns. Here only released economic figures determine direction. Archive publication dates are not measured push-news receipt times.

Keep 2025 and 2026 separate. Model entry one full minute after the announced BLS embargo as primary, five minutes after as a registered delayed comparison. Both assume the release was read in time. At the same Eastern local release time seven calendar days earlier, test the primary direction with the same one-minute decision delay. If the earlier instant is itself an enrolled CPI release, step back another seven days until clear. Other macro news can occur on placebo dates. Examine four-coin trade and mark candles for each venue, BTCUSD, ETHUSD, SOLUSD and XRPUSD, with contract multipliers and tick convention from the previously archived public specs for the corresponding venue. Current specs cannot establish all historical terms. Exact release times use the date's US Eastern offset.

Use the same three contracts per coin, original standalone risk/volume/ten-minute bracket model and chronologically carried $136.80 account as the quarterly-basis replay. Charge 5.9 bp commission and 3 bp execution allowance each side, stress at 1.5×, 5× leverage cap, 80% margin, $10 per leg and $30 daily risk cap. Same-clock always-long and opposite controls have their own standalone planner. Compare actual-event and placebo outcomes on matching release dates when both are observable. As a separately predeclared margin sensitivity, price only the primary release scenario again with $1,000 simulated cash. Keep missing entries, exits, and unknown terminal wealth distinct from true zero positions. Market opens and historical candle volume can model prices but cannot prove four simultaneous fills or the speed of the news. An absent demo history remains unpriced, with production public candles labeled separately. No order, no live balance change, no delay or parameter search after results.

Sources: [BLS archived CPI releases](https://www.bls.gov/bls/news-release/cpi.htm) · [BLS seasonal adjustment](https://www.bls.gov/cpi/seasonal-adjustment/home.htm) · [Original post-release experiment](crypto-trader-skills/research/new-strategies/round9-protocol.md)

</details>

<details>
<summary>CPI timing at the native five-second market resolution</summary>

Original file · [inflation_latency_protocol.md](crypto-trader-skills/research/new-strategies/inflation_latency_protocol.md)

Freeze before retrieving any fine-price response for this diagnostic. Use exactly the 11 released BLS CPI directions in inflation_vintage_events.json (seven 2025 and four 2026), with each event's recorded embargo second and sign. These are the original signed announcements from the one-minute news-content study; its negative primary results and earlier exchange resolution restrictions are already known. The question is whether prices available soon after release give a different ten-minute result.

For primary comparisons enter at release +5, +30 or +60 seconds, exit exactly ten minutes after each respective entry. All three delays remain in all denominators. Use Delta India testnet and production public /v2/history/candles with resolution=5s, separately for BTCUSD, ETHUSD, SOLUSD, XRPUSD and their MARK: series. Query the same symbol universe on each venue once on a prespecified control at November 23, 2026 14:05 UTC (a previously established testnet BTC/ETH active time). An HTTP 400 explicitly naming a resolution/symbol restriction can be carried as an unsupported category across events for that exact venue and instrument. Re-probe a restricted identifier at the first event in each year. If the server accepts it, query it at all 11. Empty successful replies count as empty history rather than unsupported. Record other request errors. Include the full clock until the final exit. Do not replace missing seconds with one-minute bars or external prices.

Use each official five-second traded candle’s opening price only if its own full five-second interval reports at least three contracts. Check unique, aligned timestamps, OHLC integrity, nonnegative integer volume, venue product identity/contract multiplier/tick and response SHA-256. Trades are fixed at three contracts, or 0.003 BTC, 0.03 ETH, 3 SOL and 3 XRP per leg. Record differences between historical opens and the saved venue tick convention; these invalidate any claim of historical tick alignment but do not erase genuine traded observations. Matched mark estimates use index-mark opening prices only if both exist; never substitute them for a traded endpoint. Compare the original sign, opposite and always-long on identical available endpoints. Compute net as signed traded price differences minus turnover × (0.00059 fee + 0.00030 modeled execution drag); stress charges 1.5× both. Complete-basket results require observations for all four on the same clock/venue. Additionally report per-symbol endpoint evidence and matched all-three-delay event counts, including per-symbol matched diagnostics if available. Keep aggregation within venue and year. No substitutes for unavailable symbols and no best-delay selection.

This is a fixed-endpoint price diagnostic independent of the account planner, brackets and unknown news reception latency. It tests neither historical execution nor simultaneous fills. Zero coverage implies undefined win rates and economic comparisons. Do not model time-zero entry. A known recent control verifies that an empty historical return is distinguishable from an unusable endpoint. These outcomes cannot enable new orders or alter any trading policy.

</details>

<details>
<summary>Majority rejection of a high-volume spot-market jump</summary>

Original file · [jump_recovery_protocol.md](crypto-trader-skills/research/new-strategies/jump_recovery_protocol.md)

Freeze before retrieving spot features or reading matched Delta returns. Legacy strategy and demo workbook results suggest paying for four entries is expensive, while the uniform long direction failed. Test a contingent fade of an exceptional one-bar, multi-asset spot jump when most of the same coins have already given back at least half that jump. The earlier shock-recovery test ranked two longs against two shorts by their five-minute candle close locations after a 15-minute common shock. The earlier positioning-pullback test retained existing divergence directions after a basket-level pullback. Here a new standalone directional signal is generated without positioning data, candle close location, cross-sectional ranking or any inherited trade list. [Workbook audit](crypto-trader-skills/research/workbook-analysis-2026-12-03.md) · [Ledger fee frontier](crypto-trader-skills/research/new-strategies/payoff_frontier_readout.md)

- Fix two seven-day UTC periods: Sep 14–20 and Oct 12–18, 2026 inclusive. Each calendar week has 168 clocks, exactly :35 each hour. Do not change the dates, bar boundaries or markets if the tests fail. These exact date ranges were absent from the research protocol date-string search. This is retrospective data; historical dates cannot be certified untouched across every prior catalogue study.
- Use Binance production spot BTCUSDT, ETHUSDT, SOLUSDT, XRPUSDT public five-minute candle archives, coin-specific prices and quote (USDT) volumes. At decision time t, the jump candle occupies [t−25m,t−20m). As a strictly past reference take the 12 complete five-minute bars immediately before that jump. Define jump as log(close/open). Require absolute jump strictly greater than both 0.00178 (the legacy approximate round-trip cost in return units) and the median absolute bar return of the 12, plus jump-candle quote volume strictly above its prior 12-bar median. All 16 consecutive five-minute bars (12 baseline, jump and 3 recovery) must exist with positive active volume and sensible timestamps. The third recovery bar ends t−5m, leaving a five-minute embargo.
- Count qualifying jump signs. At least three coins must have the same qualifying nonzero jump sign. On at least three of these same coins, the signed log movement from the jump close to the final recovery close must reverse at least half of the initial absolute log move. Trade *opposite* the original jump on all four coins. If the breadth or recovery requirements fail, abstain. A high-volume jump without the required recovery is a descriptive comparison at a different time; the primary comparisons are all-long and exact reversal at matched signals. No fitting or post hoc variants.
- Use the existing four-leg calendar_impulse.evaluate one-minute model separately on public Delta India testnet and production. BTCUSD/ETHUSD/SOLUSD/XRPUSD each get three contracts. Prior active minute, original market metadata, actual modeled entry minute with at least three contracts, $136.80 cash per period, 5× maximum leverage, margin up to 80%, per-leg $10 risk and $30 daily limit. Use registered 1%/2% stops/targets and 10-minute deadline, 5.9 bp fees and 3 bp additional price allowance per side and 1.5× stress. Retain incomplete and unavailable results; suspend a chronological account after an admitted unknown close. Signals are hourly and end before the funding hour. Stand-alone same-clock candidate/reverse/long comparisons are separately reported. Distinguish mark-only diagnostics from matched four-leg model prices and account orders.
- An actual candidate for forward research requires at least 10 priced four-leg baskets on at least three dates per block and venue, positive net and stressed totals in both blocks, and after-cost net above both matched baselines. A zero or underpowered sample supplies no win-rate estimate for missing cases. Use official checksummed spot archives and raw-response hashes for relevant Delta trade/mark minutes. No orders or changes to existing live rules.

</details>

<details>
<summary>Four affordable high-turnover products after a common spot jump</summary>

Original file · [jump_roster_protocol.md](crypto-trader-skills/research/new-strategies/jump_roster_protocol.md)

Freeze before retrieving DOGE historical observations or scoring alternative rosters. The September 14–20 and October 12–18 spot jump signals and original four-coin feasibility vetoes are already known. They are development cases. Apply the identical published jump and half-recovery rule, including its five-minute embargo and four original spot anchors, to all hourly :35 slots on November 11–20 and November 22–December 1, 2026, inclusive. These 20 dates were used for other research. They are held out from this roster design only. Split the two blocks and retain every abstention. Reuse checksummed official spot archives. No adjustment after seeing which product would have performed better.

Available execution universe is BTCUSD, ETHUSD, SOLUSD, XRPUSD and DOGEUSD. The original ledger contains all five and the earlier four-of-five study measured only quote eligibility. On a directional signal, rank coins by the sum of reported contract volume times contract multiplier times close over 24 concluded five-minute bars (ending by the decision). Require all 24 timestamps, nonnegative reported sizes, positive trailing total and positive traded volume in the immediately preceding one-minute bar. Feed the resulting universe to the existing three-contract batch planner; select its highest-ranked feasible combination of exactly four. Recheck signed risk on the padded pre-entry price and at the actual modeled opening, including fees. If prices, risk or a later volume test fail, skip; never backfill a replacement at entry. Compare with the same selection logic restricted to the original four, and with the reversed/always-long directions on the same opportunity. Keep reported active native testnet results distinct from reference production price simulations. Do not change an existing account pilot.

Use the original $136.80 research balance, 80% combined margin, at most 5x, $10 planned loss per leg and $30 daily risk, with three contracts each and exactly 10 minutes maximum holding time. Use the shared one-minute mark-triggered 1% stop/2% take profit, adverse-first convention, executable-volume tests, 5.9 bp per-side fees, 3 bp per-side drag and 1.5x stress. Explicitly distinguish independent standalone observations from chronological running accounts (reset each date block and venue, suspend after an unresolved admitted exit). Record market-data identities, sizes, signal counts, selected rosters, vetoes, controls and uncertainty. Conditional candle fills cannot verify execution or account profit. Require at least ten priced four-leg baskets over three dates in each later block on both venues with positive base/stress net and better matched candidate returns than both controls to nominate for future research. No actual orders.

Archived public snapshot product metadata are proxies for historical terms. Distinguish missing historical terms, an inactive instrument, an incomplete data response and a true zero-volume returned candle. Keep all five products in the coverage table even on a veto.

</details>

<details>
<summary>Pooled cross-coin lag response</summary>

Original file · [lag_response_protocol.md](crypto-trader-skills/research/new-strategies/lag_response_protocol.md)

Fix this specification before scoring its outcomes. The hypothesis is that the market's recent propagation speed determines whether a coin's relative move tends to carry over or reverse. Use one locally estimated response shared by all four liquid Binance USD-M BTC, ETH, SOL and XRP perpetuals, then evaluate four corresponding Delta India testnet legs. The earlier BTC/ETH peer-shock catch-up used a fixed continuation pattern. The new rule estimates the sign of the next relative return from lagged relative returns across all four external instruments. It uses neither taker imbalance, Delta trade/mark residuals nor a prespecified long-only common direction.

At UTC minutes 05, 20 and 35, form 12 adjacent five-minute blocks from Binance one-minute open/close and quote volume. The final bar opens at decision time minus 120 seconds and closes one minute before decision. All 60 minutes per symbol must be present, consecutive, positive turnover and positive prices. Each block return is the logarithm of its final close divided by its first open. Subtract that block's arithmetic four-coin average from each coin's return. Pool the first ten transitions (blocks 1→2 through 10→11) across all four coins. Estimate one slope through the origin by dividing the sum of lagged residual times next residual by the sum of squared lagged residuals. It uses no observations from block 12. Multiply the slope by each block-12 residual. Buy the two largest forecasts and short the two smallest. Abstain on zero fitted variance, zero slope or a tied middle ranking. Require the current four-coin residual RMS dispersion to exceed the median of the preceding eleven block dispersions. This is a fixed activity condition. Confidence and cost estimates are never optimized on results.

Use chronological November 11–20 and November 22–December 1, 2026 UTC cohorts, covering previously captured market days also used by other studies. No pooling of cash across periods. Compare with always long and the reversed cross-section on identical clocks. Also compute the counterfactual 10-minute mark endpoint on all signals and compare paired wins/net by block. Individual future outcomes never participate in fitting. No new cutoff is selected from these periods.

Four distinct legs of three contracts with the existing product sizing, $136.80 cash per block, combined 80% margin ceiling, maximum 5×, $10 single-leg and $30 IST-day risk limits. Use independent market data only. Check prior Delta minute trade activity and reproduce the shared planning and observed entry price reserve. Require at least three observed contracts in the exact trade entry and selected exit minutes on every constituent leg. A minute's total quantity does not establish liquidity at its open. Model 1% stop and 2% target with completed mark-minute triggers, the next trade open on a trigger and the ten-minute deadline as in the registered common engine. Use 5.9 bp fees plus 3 bp execution drag on each side and a 1.5× cost stress. Scheduled clocks avoid hourly funding transfers. A sequential cohort suspends on the first open with unresolved exit. Separately report independent standalone plans with starting cash restored at every clock and mark-only estimates. Controls share the candidate's priced decision clocks and serve as directional alternatives. Only the candidate's admission is represented by that account simulation.

Before scoring, record the SHA-256 of the protocol, share it with the manager, and keep the common source manifest for both chronological blocks. Verify forecasts against independent reconstruction on trading histories strictly prior to entry. Recalculate matched strategy and control after-cost outcomes with separate arithmetic and verify unknowns. No public replay supplies an account fill, and these sampled historical dates do not establish future profitability.

</details>

<details>
<summary>Ledger directions with a recent basket-cost test</summary>

Original file · [ledger_hypothesis_protocol.md](crypto-trader-skills/research/new-strategies/ledger_hypothesis_protocol.md)

The 209 verified Trade 1 closes were all long on one IST trading date. Before fees, BTC and ETH made money in aggregate while SOL and XRP lost. DOGE had only five observations; this study uses the four-symbol universe already established for the residual and positioning work. Assign each of those four symbols the direction of its aggregate gross dollar P&L over the entire closed training ledger, long if positive and short if negative; a zero invalidates the rule. Gross P&L sets direction because fees reduce either side. The test assumes neither that reversing a historical long reverses its fees nor that one day determines future direction.

At UTC minutes 05, 20 and 35, check the last three disjoint ten-minute movements of the four-market direction vector using the most recent *closed* five-minute mark candles. Require complete series on all four coins and positive volume in each coin's most recent completed traded candle. Each ten-minute interval must end before or at decision time. Three contracts per coin. Enter the candidate sample only if at least two of the three prior portfolio moves, including the most recent move, paid 1.5× modeled fees and execution costs. This is one fixed direction rule coupled to its own cost history. No alternative lag, sign assignment, threshold or coin selection will be searched.

Register two chronological post-ledger blocks in UTC, November 20–25 and November 26–December 2, 2026 inclusive. Use a fixed illustrative $136.80 account at each clock and the frozen decision-time four-asset margin/risk planner with zero prior daily loss. Report standalone plan vetoes. Evaluate *direction information* with the mark open at the scheduled clock and exactly ten minutes later. Price no mock fills or brackets. Pin the archived public product terms, both-side 5.9 bp fees and 3 bp additional drag, and 1.5× costs under stress. The counterfactual signed mark movement is a quote-independent diagnostic. It omits spreads, actual funding, queue, exchange fills and dynamic daily loss accounting. Every registered 10-minute interval avoids the funding-hour boundary and the intervals do not overlap.

On the identical eligible, pass-plan test clocks compare the candidate with always long and the opposite vector. Report the original fixed vector across all other pass-plan clocks as a filter diagnostic, using the same ledger-vector admission basis. Record sample size, positive net markouts, gross, costs, net, stress and results by day separately in each block. Bootstrap UTC days including days with zero signals, preserving within-day dependence. Require positive stressed results and superior win fraction and mean over always long on both blocks to warrant further study. These short dates cannot independently satisfy the campaign's 10-active-day-per-block qualification; prior studies may have examined parts of these market periods. A markout does not enroll a demo trade. Worldwide novelty cannot be verified.

</details>

<details>
<summary>Can relative distance from the original breakout level identify one leg to reverse?</summary>

Original file · [ledger_polarity_protocol.md](crypto-trader-skills/research/new-strategies/ledger_polarity_protocol.md)

Freeze this specification before joining currency ranks to subsequent payoffs. The original executor staged four three-contract demo intents before its first submission. Use all staged intents, including abandoned and unfilled ones. Use the entry journal's four recorded closes and their previous 20 completed five-minute highs. Compute close / previous high as an exact rational number per coin. The coin furthest below its own breakout has the smallest ratio. Short that one coin and keep the other three long. This tests cross-sectional weakness, even when every original idea was marked waiting. It does not select a basket by previous realized profitability or fee-cover rates. The strongest-leg inversion and observed all-long are controls. Submit no orders.

Require four distinct staged coins, a common five-minute close no more than 300 seconds old and completed before batch creation, matching stored signal copies, positive inputs, and unique minimum and maximum. Analyze complete originally filled rosters only for joined four-coin payoffs. Count partial execution and missing signals separately across every attempted basket. Do not value surviving legs as a complete basket. Preserve original fill clocks, quantities and long gross/fees/funding. For each possible single-coin inversion keep fees fixed, reverse long funding, and first reverse its gross at the same fill prices. Repeat by reversing its same-fill mark movement while retaining its original dollar execution difference versus the mark for both directions. Neither supplies a short fill, short fee, or short bracket path. None of these cases proves simultaneous execution. Also show the fixed cohort's three-dollar-per-$10,000 slippage per side on the switched leg's realized turnover as a further sensitivity, with both long and short fees already charged in the endpoint calculation.

Apply the existing rounded signed basket reserve to all original planned limit prices and all four possible one-short rosters plus all long using the actual planned leverages, fixed $136.80 standalone cash, empty daily loss budget, three contracts, existing $10 per leg, $30 basket capacity and 80% margin cap. Never infer a sequential account's realized daily losses, available cash or actual short order admission. Distinguish fully priced four-long baskets from the common reserve-passing subset, and retain unknown denominators. Rank inputs are known by original intent staging, independently of subsequently filled membership. Holdings may close at different measured times.

Split all attempted baskets strictly by chronological order at floor(total/2). Keep both halves, the complete matched sample, and its weaker versus stronger arm choices by coin. No training or calibration on the first half. Both are historical subsets of a previously examined day, so no unseen-market or prospective claim. In each half and exact intended coin roster, estimate the payoff from assigning the same number of inversions per symbol to random eligible basket times. Compare actual weakest-symbol assignment with this exposure-matched expectation, preserving realized cost and turnover differences across baskets. Enumerate possible assignments via the exact sample mean; also give a deterministic 4,000-shuffle two-sided randomization diagnostic within these strata (centered on the exposure-matched mean). The assumption of exchangeable within-day outcomes is unverified. Compare gross/net, wins, fees and position-vs-basket counts against original and strongest-inverted arms. No parameter search or empirical qualification. Keep receipts and identifiers private.

</details>

<details>
<summary>Post-ledger transfer of the frozen weakest-coin inversion</summary>

Original file · [ledger_polarity_transfer_protocol.md](crypto-trader-skills/research/new-strategies/ledger_polarity_transfer_protocol.md)

Freeze before evaluating any market clock below. The accounting-day inversion has been scored. Carry its exact ranking to the portfolio of BTCUSD, ETHUSD, SOLUSD and XRPUSD, on the previously archived Delta India demo tape. Use two nonoverlapping five-day blocks after the last original ledger fill. First is 22–26 November 2026 UTC inclusive and second is 27 November–1 December 2026 UTC inclusive. These archives were used for unrelated studies, so this is a later-in-calendar historical simulation with no training or choice of parameters here, not a future or globally blind test. Use each hour at :05, :20 and :35 for 360 nonoverlapping clocks per block. Skip the hour boundary for funding. No substitutes or better-looking dates.

Use all 21 native Delta five-minute trade candles ending no later than decision time. At each clock take the most recent completed candle's close divided by the previous twenty highs' maximum for each coin. Require four complete histories, positive prices, positive volume in all four last completed candles and unique minimum and maximum. Start each block with prior bars where available in the two existing ledger-hypothesis archives; missing evidence becomes an abstention. Short the weakest and hold the other three long. Specify matched controls in advance: short only the strongest; all long. Use the original side-aware, stand-alone $136.80, 5× maximum, 80% margin, $10 per-leg, $30 risk budget; 3 contracts each. Use one-minute Delta perpetual/mark data through ten minutes, marked 1% stop or 2% target with registered next-minute-trade handling, otherwise ten-minute deadline. At least three trade contracts in each observed entry/exit minute. Charge 5.9 bp fees plus 3 bp execution allowance per side and measure 1.5× cost stress. Count missing, vetoed and unresolved independently. Report only jointly priced protected baskets for the main direction comparison. Also evaluate one independent sequential candidate per block starting at $136.80 and using accumulated loss per India day, with suspension and terminal unknown after the first unknown exit.

Also measure a complete-case directional diagnostic at identical ten-minute official mark opens independently of tradability or actual order admission. Report samples, wins, gross, summed fee/drag, net and stress separately for matched protected paths and, independently, matched marks. Do not equate marks, in-minute volume and executable fills. Existing archives were retrieved after market events and actual decision-time publication latency is unknown. Verify each archived input checksum and repeat ranks and aggregated payoffs. No trading or parameters selected after observing this replay.

</details>

<details>
<summary>Liquidation signals at the next UTC second</summary>

Original file · [liquidation_second_protocol.md](crypto-trader-skills/research/new-strategies/liquidation_second_protocol.md)

This retrospective sensitivity uses the completed two-venue window of December 2. The original study accepted one timing-valid item out of 290. This comparison asks whether waiting until the next whole second would make a cross-coin signal actionable. The period was used to discover the timing problem and cannot establish prospective profitability.

For each liquidation received after enrollment, evaluate it once at the first whole UTC second strictly after receipt. At that clock both the publication and event timestamps must have arrived, be at most three seconds old, and the event must follow the subscription acknowledgment. Require an unambiguous identity, a live subscription, a recent heartbeat and an uninterrupted warmup of 60 seconds. A new disconnect or gap clears the warmup. Read only receipts strictly earlier than the decision, including control messages. At least one new item must trigger each decision. The current 60-second receipt window must contain two different assets with only one liquidation side. Any invalid item in the window vetoes it. Use the same public Delta basket, fees, spread, funding, margin, cooldown and ten-minute exit rules as the registered event study. No exchange orders are submitted by this replay.

Record every qualifying decision, rejection reason, number of modeled closes and net after costs where known. Keep the originally registered result intact, and evaluate this single delay without sweeping alternative delays or selecting the best one. [Original registration](crypto-trader-skills/research/new-strategies/event_clock-protocol.md)

</details>

<details>
<summary>Simultaneous native mark publications and executable books</summary>

Original file · [mark_book_window_protocol.md](crypto-trader-skills/research/new-strategies/mark_book_window_protocol.md)

The existing IOC reader failed to collect four fresh markets in three convenience samples; a separate read-only crossover can compare request schedules. Its wall-clock snapshots and the recordings below are not market-time matched. Before reconstructing mark eligibility, freeze a feed comparison on the same three 680/690-second recordings and exactly the same 16 adjacent decisions per recording as quote_opportunity_protocol.md. Historical development book results were known; the 06:05 decision books were already seen when this extension was proposed, its exit and the entire 06:20 window were still future. This analysis is observational only.

At each decision, delayed attempt and 600-second exit independently test both data types on one subscribed, continuous native Delta testnet feed. Reuse the independently verified calibrated four-coin book result. Use the original recorder's mark_price messages and a causal two-provider clock interval for each timestamp. Select every mark possibly last at the instant, including a definitely prior observation and all ambiguous replacements. Require positive finite marks, valid chronological ordering, publication before every possible receipt, publication and receipt age no greater than three seconds, and the exact MARK-prefixed four-symbol subscription acknowledgment. Include interruptions, invalid mark frames, unavailable prior clocks and invalid time estimates as failures. Delta reports a mark publication timestamp; the age of its underlying index inputs is unknown. The same recorder uses that timestamp in both normalized mark fields.

Report the counts of four-book and mark-publication bundles at decision, attempt and exit, along with paths having all three. No candidate direction, margin eligibility, price cap or order changes follow from this timing diagnostic. Count nearby observations as overlapping, not independent attempts or actual orders. Use original compressed chunk hashes; publish only market data and source hashes.

</details>

<details>
<summary>Four-coin depth-rank replication on Delta India testnet</summary>

Original file · [microrep_protocol.md](crypto-trader-skills/research/new-strategies/microrep_protocol.md)

Register before starting the sole fresh private-scratch tape under `F:/Trade-research-scratch/triad-forward/microrep_20261203`. Observe public L1 quotes in BTCUSD, ETHUSD, SOLUSD and XRPUSD. Start the existing public recorder once, for 3,000 seconds with a 64 MiB raw-data ceiling. Keep a terminal error or early cutoff in results. No reruns, replaced decisions, timing adjustments or exchange orders.

**Two decision clocks.** Let the first tentative decision be the first UTC minute boundary at least 60 seconds after capture starts. Use it unless either 10-minute holding interval, including 250 ms entry latency, touches an hourly funding boundary. In that case start one minute after the intervening hour boundary. The second decision is 601 seconds after the first. Both clocks are fixed by the run start and durations. Look only at the last book for each coin strictly before each one-second sample. Receipt, exchange update and publication must each be 0–3 seconds old, with no same-ms ordering ties, no later stream invalidation, a strictly positive spread and at least three contracts displayed on each side. All times use UTC.

**Direction before entry.** At each decision take three snapshots at the decision clock minus 2, 1 and 0 seconds. Form each coin's median signed top-of-book imbalance, (bid size minus ask size) divided by the sum. Long the two highest scores and short the two lowest. A tie at the second/third boundary or any invalid quote vetoes that basket. Cross the displayed entry side 250 ms later after rechecking all four books. Test an endpoint fixed ten minutes after entry. At the endpoint exit on the opposite side. Charge 5.9 bp commission plus 3 bp additional drag on both sides, with spread already crossed. Repeat the same calculation at 1.5 times those costs. Size each leg at three contracts with the archived Delta product contract values. The fixed capital example uses $136.80, 5× leverage, 80% margin ceiling and the campaign's common $10-per-leg/$30 aggregate risk planner. Show initial reserve eligibility per interval on the same fixed starting account, separately from direction and endpoint economics. Funding is excluded by the preregistered clocks.

**What can be measured.** Show signed signals, cost-inclusive endpoint net and loss/win classification only when the corresponding observations exist. A failed or missing direction leaves endpoint net unknown. Report separately whether all four books pass every one-second check between entry and exit and whether the stream shows a break. Endpoint-only price changes can be measured across a gap but do not establish a realizable protected trade. A fully observed price path remains a hypothetical fixed-horizon measurement with no simulated brackets, account trade, realized account P&L or ledger entry. Decide whether both disjoint windows paid their modeled costs only when both endpoints are evaluable. A single market-day tape cannot support repeatable profitability. Report missing, pending and terminal states explicitly. Never replace a vetoed clock or direction with an ex-post selection.

</details>

<details>
<summary>Four-market UTC clock recurrence</summary>

Original file · [next_regime_protocol.md](crypto-trader-skills/research/new-strategies/next_regime_protocol.md)

The workbook audit found 49 after-fee winners in 209 actual long legs on one day and zero repeat after-fee winners among the comparable thirteen directional strategies. Shared basket exposure and fees motivate testing whether a recurring clock-specific component of mark returns can pay both sides' costs. This is a project hypothesis, with no claim of worldwide originality. [Workbook evidence](crypto-trader-skills/research/workbook-analysis-2026-12-03.md)

#### Frozen historical diagnostic

At minutes 05, 20 and 35 of each UTC hour, estimate each asset's ten-minute return from the same minute-of-day on the preceding four calendar dates. On each date subtract the mean of the control returns at 20 minutes earlier and 20 minutes later. All six mark prices used for a historical date predate the decision. Use open-to-open log returns, avoiding noisy historical trade closes as forecast labels. Select each sign from the median adjusted return over four dates. Require three of four adjusted returns to agree with that sign for **each** asset. Require the sum of these signed median adjusted returns weighted by contract notional to exceed 26.7 basis points of gross notional, the stressed round-trip cost estimate. These are deliberately untrained fixed settings. No date selection or retuning follows results.

Model marketable next-open orders on the four Delta testnet contracts BTCUSD, ETHUSD, SOLUSD and XRPUSD. Use the prior completed, positive-volume trade candle for price and planning. One basket at a time, three contracts per leg, 1% stop, 2% target, ten-minute deadline, base round-trip fees and drag of 17.8 bp, and 1.5× costs under stress. Reuse the established $136.80 simulated equity, 80% margin share, max 5× leverage, $10 per-leg and $30 daily-loss controls. Account resets per independent block. Skip funding-hour crossings. An unknown exit suspends that block. Candle opening and exit prices are proxies; depth, exact latency, fee tiers and actual fills remain unobserved.

The early diagnostic blocks are May, June and July 1–15, 2026. Later chronological comparisons are September, October and November 1–15, 2026. These archives were previously examined for other rules. They cannot establish prospective confirmation. For settled baskets, counterfactually measure always-long at identical decision times and candidate cash, recording missing comparator outcomes. Require each later period independently to have at least 30 settled baskets, ten active UTC dates, strictly positive base/stress net and a positive lower day-block mean, with no unresolved entries or exits. Count the new hypothesis conservatively as attempt 23. A positive diagnostic result still requires a test on new dates.

</details>

<details>
<summary>Can an independently measured clock discrepancy explain apparently future book updates?</summary>

Original file · [observer_clock_protocol.md](crypto-trader-skills/research/new-strategies/observer_clock_protocol.md)

The previous [native book study](crypto-trader-skills/research/new-strategies/book_transport_report.md) observed exchange publications 40.769 to 88.697 ms ahead of the local receipt clock on its second window. Audit the research host without changing its clock. At the current time, obtain three standard client-mode NTP samples from each of time.cloudflare.com, time.google.com and time.windows.com. Require an echoed originate timestamp, server mode, stratum 1–15, synchronized leap indicator, nonzero receive/transmit stamps and monotone local and remote times. For each accepted sample record local send/receive and server receive/transmit times and round-trip delay. Report the estimated offset (server minus local) and a path-asymmetry interval [server transmit minus local receive, server receive minus local send], widened by advertised root delay/2 and root dispersion. Treat these as conditional engineering bounds assuming honest providers and correctly timestamped packets. Three short queries cannot certify historical UTC or venue clock accuracy. Keep missing services in the denominator.

Compare independent provider intervals with zero and the magnitude of the earlier observation. Record Windows' reported clock synchronization status if available. No automatic time correction, alteration to old orders, relaxation of freshness checks or use of this calibration to create a demo fill. Follow-up requires a contemporaneous paired exchange-clock measurement to evaluate a specific future receipt. [NTPv4 clock equations](https://www.rfc-editor.org/rfc/rfc5905#section-8)

</details>

<details>
<summary>Fixed January–October DVOL census</summary>

Original file · [option_census_protocol.md](crypto-trader-skills/research/new-strategies/option_census_protocol.md)

Freeze the entire January 1 to November 1, 2026 UTC half-open interval before fetching market data. Evaluate all hourly decisions at five past. Reuse the original option impulse rule and its 26.7 bp threshold, with no calendar selection or parameter changes. The parent protocol SHA-256 is 141592fd21c7f670781480aeb6b65f0b7e20f95bee8b76bf5c57b1d426755d18.

Include the two preceding hourly DVOL opening labels when querying each UTC month. Use the previous two completed Deribit BTC and ETH hourly closes, strict increases for each and both ten-minute RMS estimates strictly above the threshold. Every qualifying clock gets a Binance USD-M 30-minute check for BTC, ETH, SOL and XRP ending one minute before the decision. Direction, stops, 10-minute exit, comparison arms, fees and risk rules come unchanged from the parent protocol. Audit missing data as such and retain every candidate and its UTC decision timestamp. Marks and modeled trades stay separate from actual account trades. No orders.

Publish one record per dated monthly decision in the evidence, one per eligible volatility regime in the public candidate interface, and one directed event per surviving candidate. For matched execution use calendar months as the separately funded blocks; carry cash, gross daily losses and unresolved-exit suspension chronologically inside each month for each model. Use identical candidate timestamps for reverse and always-long comparisons. No additional strategy family, optional threshold search, or test restricted to profitable periods.

</details>

<details>
<summary>Delta execution companion to the January–October options census</summary>

Original file · [option_delta_protocol.md](crypto-trader-skills/research/new-strategies/option_delta_protocol.md)

Enroll every timestamp and signed direction from the frozen external census. The options data determine the signal. The modeled instruments are four Delta India testnet USD perpetuals, exactly three contracts per market. This check consumes the full chronological `option_census_signals.json` list and never changes the signal based on Delta market coverage. Dates with no proposal remain in the census. [External enrollment](crypto-trader-skills/research/new-strategies/option_census_protocol.md) · [Original execution rules](crypto-trader-skills/research/new-strategies/option_impulse_protocol.md)

Request public one-minute traded and MARK candles for BTCUSD, ETHUSD, SOLUSD and XRPUSD in date-level batches. Archive HTTP payloads on scratch storage and publish source hashes, counts and the exact decision windows. Distinguish an empty successful public response from a network or API failure. Retain every signal time including those with no bars. Before using an archive, verify response success, symbol-query identity, series timestamps, uniqueness, OHLC and volume bounds. A report on an empty older interval requires a separate known-positive control from the same endpoint.

Primary comparison preserves the original executable-minute proxy: positive-volume prior and entry bars, pre-entry planner, observed entry reserve, conservative 1% stop, 2% target, mark trigger then the next minute's trade open, and an exact ten-minute deadline. A missing or inactive required exit is unresolved. The original proxy requires positive volume, which may be below three at an entry or exit. Report a second independent account replay requiring at least three reported contracts in both of those traded minutes. If its opening volume is below three, veto before admission. If admitted but its exit has insufficient size, suspend. Aggregate minute volume does not establish the exact quantity available at the open.

Each month and model (candidate, reversed and always long) starts flat at $136.80. Retain the 80% joint margin limit, maximum 5× leverage, $10 leg risk, $30 IST daily loss limit, 5.9 bp per-side fee, 3 bp per-side execution allowance, and 1.5× stress. Accumulate actual modeled per-leg realized losses on their IST settlement dates and suspend the affected monthly model following an unresolved exposure. Clocks are hourly at UTC :05 and exit by :15, avoiding standard hourly funding boundaries. Report settled-prefix drawdown, matched outcomes of independent controls and ten-minute stand-alone mark endpoints, with unknown full-account P&L after any unresolved exposure. This is a retrospective public-price comparison. No private fills or live orders.

</details>

<details>
<summary>External price response at the ten frozen options signals</summary>

Original file · [option_external_protocol.md](crypto-trader-skills/research/new-strategies/option_external_protocol.md)

Use the exact ten decision timestamps and market directions from the January–October census. Preserve its four symbols, formation window ending one full minute before the decision and all ten opportunities. Measure Binance USD-M BTCUSDT, ETHUSDT, SOLUSDT and XRPUSDT open prices at the decision second and exactly 600 seconds later from the published monthly one-minute archive. Use each archive's source checksum and verify its row timestamps. These future endpoint prices serve only as outcomes. There are no additional trading rules, entry thresholds, take profits or intraminute stops in this fixed-horizon directional check. [Existing census](crypto-trader-skills/research/new-strategies/option_census_protocol.md)

Apply the frozen signal, its opposite, and always long to identical 0.003 BTC, 0.03 ETH, 3 SOL and 3 XRP hypothetical exposures. Gross USDT equals the signed price difference times quantity; turnover is quantity times the sum of endpoint prices. Report total fee at 5.9 bp and execution drag at 3 bp per side, plus net and 1.5× cost stress. These are unchanged campaign model costs applied to external traded prices. Report gross positive, base-net positive and stress-net positive basket counts, and individual directional hits, flats and misses before costs. Supply all ten rows, dates and a same-clock control comparison. An individual coin contributes one hit when its signed change is positive. A basket scores according to total monetary change at the stated quantities. Individual observations at one timestamp share market conditions. USDT amounts are not booked USD account P&L.

Keep affordability separate as an isolated counterfactual assuming approximate USD/USDT parity. Use the campaign's existing Delta product specs, three contracts, $136.80 cash, zero prior daily loss, up to 5× leverage, 80% margin, $10 planned single-leg and $30 daily loss limits. For this check only, use the preceding completed Binance minute close and underlying volume expressed in equivalent Delta contract units to run the ordinary planner. Recheck the combined reserve at the actual Binance minute opening prices used in this analysis. Do this independently for all three directions, report the eligible stand-alone observations and never carry balances across times. Actual historic Delta testnet entry, exit, fees, account admission and book liquidity remain unobservable on these dates. No private account data or orders.

</details>

<details>
<summary>Signed near-money option premium flow</summary>

Original file · [option_flow_protocol.md](crypto-trader-skills/research/new-strategies/option_flow_protocol.md)

Frozen before any option flow or matched returns were retrieved for this study. The dates have been used previously for other research and serve as two retrospective transport blocks. Earlier options research used DVOL. This study measures signed premium traded in individual BTC and ETH options.

- Examine 08:20 and 14:35 UTC daily in November 11–20 and November 22–December 1, 2026, inclusive. At each decision t, use the two disjoint intervals [t−25m,t−15m) and [t−15m,t−5m). The five-minute embargo allows publication time, without proving actual arrival at a historical host. The 10-minute hypothetical position crosses no funding hour.
- Take Deribit BTC and ETH inverse, single-leg options trades from its official public currency-and-time trade history, kind option. Exclude nonempty block-trade, block-RFQ, combination identifiers, combination legs, or delayed block publication. Require explicit taker buy/sell, finite positive price, amount and transaction-time index price. The index is the underlying price in USD and the option premium is denominated in the underlying coin. Decode single-leg contract identifier and expiration at 08:00 UTC. Include trades with 1 to 30 days to expiry inclusive as measured at the trade timestamp and |log(strike/index)| ≤ 0.05. Count each currency/trade ID once. Duplicates with inconsistent economic fields invalidate the affected window.
- In each currency and interval require at least three qualifying prints from at least two distinct option instruments. A call buy or put sell adds premium in USD, a call sell or put buy subtracts it. Premium USD equals amount × option price × transaction index price. Each of the four windows must have the same strictly positive or strictly negative net premium. The rule then takes that sign for BTCUSD, ETHUSD, SOLUSD and XRPUSD. Otherwise abstain. No threshold, weighting or dates can be changed in response to results. This does not identify a counterparty's hedge or isolated trade intent.
- Exhaust public history with ascending order, historical archive enabled when supported, and 1,000 rows per query. Split saturated intervals into disjoint inclusive millisecond ranges until all leaf responses have has_more=false. Mark an unavailable/incomplete range, conflict or same-millisecond saturation as unknown, not a zero-flow observation. Check response timestamps and unique IDs. Use a recent positive control for both currencies and at least one two-direction pagination consistency check for coverage. A complete empty page means the endpoint returned zero records and requires a historical positive control before assuming genuine historical inactivity.
- Replay signals on the unmodified four-leg calendar_impulse.evaluate minute engine on both Delta India venues. Three contracts per symbol, legacy sizing, margin, stops, ten-minute timeout, per-side 5.9 bp fees + 3 bp drag, paired long and reverse, stressed costs, running account with initial campaign cash and existing daily/portfolio gates. Include all missing observations and unpriced results. Report blocks separately. Require a positive after-cost record with usable coverage and stronger matched performance than both controls in each block before suggesting forward research. Missing evidence or a negative block leaves this candidate unqualified. No trades.

</details>

<details>
<summary>Dual-anchor implied volatility and momentum</summary>

Original file · [option_impulse_protocol.md](crypto-trader-skills/research/new-strategies/option_impulse_protocol.md)

Registered on 2026-12-03 UTC before downloading or scoring the two study periods for this rule. The historical periods have been used by other rule families. They cannot provide an untouched prospective test.

1. Evaluate one basket each hour at five minutes past UTC. Analyze November 11–20 and November 22–December 1, 2026, inclusive, separately. At each decision, the most recent admissible Deribit DVOL candle started one hour before the current whole hour. Compare its close to the previous completed hour's close. For both BTC and ETH the close must rise strictly and each annualized index percentage must imply a ten-minute RMS move strictly greater than 26.7 basis points. Divide the index percentage by 100 and by the square root of 365 times 144. This is a volatility scale, not a forecast of directional profit.
2. Use the 30 consecutive completed Binance USD-M one-minute perpetual candles between decision minus 31 minutes, inclusive, and decision minus one minute, exclusive. Per-asset return is last close divided by first open minus one. Direction is the sign of the arithmetic mean of the four asset returns. Both BTC and ETH must individually have this sign. Missing bars, zero returns at either anchor, a flat basket, or a missing DVOL pair veto the setup. Use the same direction for three contracts each of BTCUSD, ETHUSD, SOLUSD and XRPUSD.
3. Evaluate each block and each of candidate, reversed and always-long independently from USD 136.80, with controls entering only on the candidate's signal clocks. Retain the project's fixed position plan, portfolio margin and daily risk gates, active prior and entry trades, 1% stop and 2% target with conservative tick rounding, mark-triggered exits at next active trade-minute open and mandatory active ten-minute exit. Use the existing 5.9 bp one-way fee plus 3 bp drag, and 1.5 times costs for stress sensitivity. After an unresolvable admitted exit halt that model's capital history within the block; count all further signals and their conditional mark-to-mark 10-minute endpoint sensitivity separately. No fill, account return or risk-checked trade can be inferred from mark endpoints. Hourly clocks avoid overlap and funding boundaries.
4. Report every clock, observed signal, veto, costs, known net, drawdown of settled prefix, stress, and matched controls. For promotion require positive, fully observed settled net and stress, and positive outperformance over both controls for each block, followed by prospective admission. No parameter changes after scoring.

The source is Deribit's public production volatility-index endpoint with one-hour resolution. Archive raw public responses, validate timestamps and OHLC, and report coverage. Use the project's hash-verified Binance and Delta minute evidence. [Deribit endpoint specification](https://docs.deribit.com/api-reference/market-data/public-get_volatility_index_data)

</details>

<details>
<summary>Does the visible spread offer enough room for two passive fills?</summary>

Original file · [passive_room_protocol.md](crypto-trader-skills/research/new-strategies/passive_room_protocol.md)

The demo workbook had 42 gross winners that became losses after charges. Earlier passive research had limited simultaneous four-coin execution evidence. Before scheduling another passive pilot, measure an optimistic upper bound on the spread a three-contract basket could earn. On BTC, ETH, SOL and XRP use the displayed best bid and ask, then move the bid up and the offer down by one tick. A joint quote requires at least one tick between the improved bid and offer on every coin, tick-aligned prices and at least three contracts displayed on both sides. The gross width times the four fixed quantities is the maximum stationary two-sided spread conditional on eventually filling both sides at those levels. Deduct the earlier R8 cost budget of 2.36 bp modeled maker fee and 1 bp execution allowance per side. Check 1.5 times those costs and also an explicitly optimistic diagnostic at the unmodified touch, with no one-tick improvement. Entry direction does not affect the hypothetical width. Report full-clock equity and depth coverage separately; untested fills, inventory, margin, stop outcomes, queue priority and realized P&L stay unknown.

Use the existing December 2 strict native L1 archive's whole UTC seconds with uninterrupted ten-minute coverage, funding-clear horizon and four valid books at entry. Retain every such entry, irrespective of prices at the deadline. Use the December 3 archived first book per coin within each of the 601 one-second buckets of the 03:15, 03:30 and 03:45 windows. Require all four in a bucket, as previously defined, and distinguish strict from relative clock validation. Do not treat 601 overlapping snapshots as 601 trades, add the two clock models, or infer profitability from this economic screen. Report sample size, spread-pass seconds, both gross and after-cost best room, and the largest possible count of opportunities spaced at least ten minutes apart. If no improved spread pays its costs under the optimistic stationary assumption, do not open a new account pilot for this construction.

</details>

<details>
<summary>Public venue sensitivity for the original peer-dip bid</summary>

Original file · [peer_public_protocol.md](crypto-trader-skills/research/new-strategies/peer_public_protocol.md)

Fix the retrospective sample to the 119 settled peer_dip_bid leg records in passive_extension.json and the seven unresolved legs attributed to this rule by rerunning the original frozen screen in isolation. Use the same April, May and June 2026 blocks, exact UTC times, instruments, sides and three-contract multipliers. All other declines lie outside this conditional question. Do not use this result for a four-coin account.

Freeze this comparison before loading production prices. At the original decision time t, use the original demo last closed feature candle, identical to the prior one-minute candle close at t−60, and original tick-rounded limit L. Transfer the dimensionless passive offset L/reference onto the production one-minute mark close at t−60, round down to the verified production tick, and keep the original activation minute t+60. Where the production reference or aligned contract is absent, report unknown. Record whether the demo reference had zero activity. Require a production traded minute opening above the bid, at least three reported contracts and a low at least one full tick below the bid. Report opening crossings and failures separately. Trade-through is only a necessary candle proxy: intra-minute trade sequencing, depth at the proposed price, fills and queue are unknown. Where available for BTC and ETH, inspect finer five-second trade volume and prices within the original activation minute, flag low prices with local reported volume and active subsequent prints. Never infer a real fill. Do not change the proposed bid based on these observations.

For the conditional subset with penetration, compute an illustrative trade at the transferred bid using original stop-first 1%, take-profit 2%, ten-minute cap and archived trade-candle bracket rules; use fixed 5.9 bp per side and 3 bp exit drag, stress all expenses by 1.5×. Split periods by original resolved/unresolved status. Decompose ten-minute unit-price economics into (a) per-leg entry discount at the assumed fill versus active production activation-minute open and (b) subsequent ten-minute open-to-open traded move, same entry/exit endpoints and original units. Report the forward move and a costed ten-minute production mark proxy at all enrolled times even when the bid never penetrates. Missing or inactive trade endpoints stay unknown, and no favorable passive entry credit applies outside penetration. The original costs and stops are sensitivities; different public markets do not establish actual demo outcomes.

</details>

<details>
<summary>Does a lagged price pullback improve an existing positioning signal?</summary>

Original file · [position_pullback_protocol.md](crypto-trader-skills/research/new-strategies/position_pullback_protocol.md)

Register the selection rule before looking at its chosen trades. The original divergence strategy uses Binance positioning to propose all four directions, while the demo ledger shows the cost of entering after a price move. Test a single fixed interaction: did the signed four-coin basket first gain over twenty minutes and then give back more than the estimated cost of entering and exiting? Keep the original four directions if so. A decline can continue after entry. No parameter fitting or change to the already registered live pilot.

Consider all originally registered divergence offers in the July and August blocks of the public-venue comparison, followed by all 62 reconstructed London/New York proposals on Nov 19–Dec 2. The outcomes of the original unfiltered rules are already known and some days were used in other experiments. In each original seven-observation Binance feature window ending at t−10 minutes, take the closing prices at the first, fifth and seventh observations. They span 20 and 10 minutes; the final candle closes five minutes before the decision. Use each fixed three-contract base quantity and original sign to compute the two basket dollar changes. Require the first signed change to be strictly positive and the second to be strictly below minus the basket's round-trip cost (8.9 bp each side applied to the last two interval endpoint notionals, all four coins). Binance USDT is a pricing feature and these nominal dollar values assume parity. The study places no Binance order.

Publish acceptance, rejection and unavailable signal features for each original clock. On both venues report the selected and rejected standalone baskets, resolved wins, gross, fees, execution drag, net, 1.5× stressed costs and unknown entries/exits. Keep the earlier five-minute and later one-minute bracket/volume models identifiable. Earlier blocks use the existing standalone account risk model per offer; the same-clock candidate, all-long and reverse models are independently planned. For November, reuse the archived independent candidate pricing for both venues; report matched controls only when prospectively defined and repriced on the same clock. Never use settlement status to select an offer. Show chronological signaled days and direction counts as concentration checks; use no inferred P&L for missing legs. A favorable selected subset cannot by itself qualify for a live trial.

</details>

<details>
<summary>R6 divergence transfer to Delta India production prices</summary>

Original file · [positioning_public_protocol.md](crypto-trader-skills/research/new-strategies/positioning_public_protocol.md)

Before fetching production outcomes, recover every original July 16–30 and August 16–30, 2026 R6 large-trader divergence proposal. Recompute from the hash-verified original Binance inputs and testnet closed bars with their original activity and funding filters. Freeze the UTC clock, four independent signs, and whether that exact clock settled in the published testnet replay. Include all 29 July and 237 August proposals regardless of original trade outcome. Preserve separate blocks. The choice of these two periods follows their known small testnet gains and does not provide independent strategy selection.

Use only the public production Delta India historical five-minute traded candles for BTCUSD, ETHUSD, SOLUSD, XRPUSD. Market data comes from GET /v2/history/candles at api.india.delta.exchange. Verify current public product multiplier and tick alignment against the frozen stored specifications; current metadata cannot establish historical fee schedules. Reuse the original three-contract sizes, cash $136.80 each block, 80% margin cap, 5x leverage cap, $10 per-leg and $30 daily loss limits, original preceding 24-bar planning history, side-aware entry and risk checks. Skip overlapping exposure. Missing exit evidence suspends the model until the next block. Use the original five-minute traded-price conditional 1% stop and 2% target model with adverse-first sequencing and exact ten-minute deadline; quote sizes, fills and intra-bar chronology are unobserved. Per-side 5.9 bp fee and 3 bp drag, and stressed 1.5× costs. Funding boundary clocks remain ineligible.

Apply the same separately capitalized account simulation to frozen divergence, reversed divergence and all-long at the same signal times. Report gross, fees, drag, after-cost and stressed net, wins, drawdown, eligible dates, unresolved entries/exits and original promotion gates. Provide a second view of originally settled testnet clocks and their gross-to-net production outcomes where both settle under their own gates. These controls and paired samples are diagnostic. No new signals, parameter optimization, credentials or orders. [Delta India historical candle API](https://docs.delta.exchange/)

</details>

<details>
<summary>Prospective positioning tests in two additional trading sessions</summary>

Original file · [positioning_session_protocol.md](crypto-trader-skills/research/new-strategies/positioning_session_protocol.md)

The fixed December 3 London schedule runs from 07:55 to 09:20 UTC. The New York schedule runs from 14:25 to 15:50 UTC. Each contains 18 five-minute decision times. Both start five minutes before a major cash-equity session opens, so their observations cover different hours from the earlier overnight test. The schedules were pinned before collection. Eligible decision minutes retain the original Binance lag and frozen Delta contract, funding, book and account checks. Hour-boundary and incomplete-data observations count in the denominator. [London schedule](crypto-trader-skills/research/new-strategies/positioning_session_london.json) · [New York schedule](crypto-trader-skills/research/new-strategies/positioning_session_newyork.json)

One finite public observer waits for and records both sessions. If restarted it validates the saved schedules, reuses original receipts and records elapsed missing decision times. All earlier and new windows together retain a single account experiment for large-trader divergence. An actual enrollment requires timely verified public data and a separate authenticated check while the signal is current. A new schedule cannot reopen a settled or active cohort. The observer itself only collects public data. [Account terms](crypto-trader-skills/research/new-strategies/round6-execution-study.md) · [Observer](crypto-trader-skills/research/new-strategies/positioning_session_observer.py) · [Schedule reader](crypto-trader-skills/research/new-strategies/round6_enrollment.py)

</details>

<details>
<summary>Historical R6 positioning with an external volatility gate</summary>

Original file · [positioning_vol_protocol.md](crypto-trader-skills/research/new-strategies/positioning_vol_protocol.md)

Freeze before combining the two known historical results. Use every registered R6 large-trader divergence clock and original four signs in positioning_public_registration.json, all 29 July and 237 August proposals. Keep the entire registered period and its original UTC, funding-boundary exclusion and price convention. This retrospective research does not alter existing R6 demo admission.

Apply the previously frozen vol_budget gate to the production traded OHLC recovered by vol_budget.load_prices. Each of four symbols requires all 13 five-minute bars opening at t−65m through t−5m and at least three traded contracts in each bar. Use openings of every other bar to form six nonoverlapping ten-minute moves. Select exactly when the sum of absolute dollar changes across all six moves and all legs exceeds 0.00089 times the summed two-endpoint notionals of those same moves. Reject equality. The quantities are 0.003 BTC, 0.03 ETH, 3 SOL and 3 XRP. Record selected, declined and unavailable at every original proposal, including original clocks outside :05/:20/:35. Do not access t or t+600 during feature construction; the exposure is known by t, assuming public completed-bar availability without independently measured publication latency.

Per venue and block, run the unchanged original R6 five-minute bracket simulation twice with separate $136.80 portfolios: all original signals, and only selected signals. Always apply the same original directions, 24 prior bars, 80% margin cap, 5× maximum leverage, maximum $10 planned per leg and $30 daily loss. The 1% stop, 2% target and ten-minute deadline share the original active traded-candle and adverse-first sequencing rules. Fees 5.9 bp plus drag 3 bp per side; report stressed 1.5× totals. Each account independently reserves, skips overlapping positions and suspends upon an admitted unknown exit. Preserve known completed cash movement separately from unknown terminal P&L. Retain the original testnet tick model on both venues to isolate the filter and match the published primary production baseline. Report filtered vs all-trades paths and all-long and reversed direction controls in independent portfolios restricted to the selected signals; use matched clocks for attribution. Compare all proposals and selected signals separately from settled baskets. A testnet result cannot replace missing production coverage.

Do not adopt the combination if either venue/block loses money after standard costs, fails the original R6 minimum qualification including 30 closed baskets on 10 trading dates, or has unresolved admitted outcomes. A favorable result at selected times cannot demonstrate a new independent edge because the inputs, overlay and original R6 historical outcome were known earlier. No change to trading, enrollment, goal, account or risk policy.

</details>

<details>
<summary>BTC and ETH candidate research protocol · round 1</summary>

Original file · [protocol.md](crypto-trader-skills/research/new-strategies/protocol.md)

The evidence motivating these rules is recorded in [the paired workbook audit](crypto-trader-skills/research/workbook-analysis-2026-12-03.md). The earlier campaign lost $23.90 across 209 three-contract trades in one day. The 13 directional rules yielded no repeat after-cost winners in the comparable BTC and ETH screens. Each new rule can stay flat, act in either direction and applies a pre-entry hurdle for trading costs. Their units of observation are individual entries and calendar days. The three candidates test different mechanisms.

- Crosscoin tests a delayed response to a move in the other asset.
- Reversal tests a failed hourly breakout on one asset while its peer holds the corresponding boundary.
- Compression tests a breakout from a quiet range that survives its first retest.

#### Frozen before the common Delta replay

Use closed five-minute BTCUSD and ETHUSD trade candles with aligned, uninterrupted warm-up. Three contracts at 0.001 BTC or 0.01 ETH per contract. Entry and the ten-minute deadline use the next bar's first traded price as an approximation. Stop at 1% and target at 2% of entry. Use adverse gap prices at the stop and stop first on ambiguous bars. Model 5.9 bp commission and 3 bp adverse execution per side. Also score identical fills with both costs raised by 50%. Skip hour crossings including an exit on the hour to avoid scheduled funding ambiguity. Intrabar timing, book depth, actual fees, margin, unscheduled funding and exchange fills require separate demo evidence. No balance or four-coin basket simulation is implied. For each candidate use one concurrent simulated position per symbol, a $10 estimated per-trade loss ceiling with $0.50 contingency and conservative fee allowance, and pause new entries at $30 realized daily loss (IST). Cap results with unresolved entry/exit coverage as inconclusive.

Use August 1–15 and August 16–31, 2026 UTC as two historical design diagnostics. Use November 4–18, 2026 UTC as a locked cross-check. Exclude November 19 and preserve the earlier registered prospective four-READY cohort. These periods have not been used to select these three rules in this round. Prior use elsewhere in the project is possible. Freeze all three before reading any common test outcome. Altering a rule creates a new version and consumes a new test period. Retain failed versions and avoid repeatedly optimizing on the same validation days.

#### Decision and loop

Score trades, wins, net win rate, gross and after-cost P&L, stressed net, mean, settled-equity drawdown and independent trading days. To graduate to a separate execution experiment, require each of the three blocks to have positive base and stressed net, at least 30 resolved trades across 10 separate UTC entry dates in each, and no unresolved triggered exits. These are minimum screens. Estimate uncertainty by resampling whole calendar days. An economic claim also needs positive lower day-block confidence bounds for net expectancy adjusted for the three candidates, plus prospective account fills with fees, funding and daily reconciliation. A forward capture on public candles and an exchange account fill are distinct evidence. The existing demo account uses four-coin batches, three contracts, $10 planned risk per trade, $30 daily loss and ten-minute exits. An eligible batch must also meet actual available margin and existing portfolio rules. A historical green result alone cannot submit an order.

After each round archive data hashes, lagged rules, exact metrics and rejection reasons. Diagnose gross edge, costs, coverage and concentration independently. A replacement needs a distinct economic rationale and new evidence. Preserve previous signatures and outcomes. Worldwide novelty and the maximum possible probability among unknown designs cannot be certified. Local originality, measured win rates and held-out net results can be audited.

</details>

<details>
<summary>How much ten-minute opportunity existed around each recorded decision?</summary>

Original file · [quote_opportunity_protocol.md](crypto-trader-skills/research/new-strategies/quote_opportunity_protocol.md)

Freeze this separate diagnostic before reconstructing the neighborhood. At the development, first forward and second forward slots already specified by quote_queue_protocol.md, use every integer UTC decision second from slot +26 through +41 inclusive. All 16 are retained irrespective of the strategy and outcomes. The clock at +32 in the development tape is already known. These nearby horizons share almost all price changes and cannot be interpreted as 16 independent trades. Keep each recording separate and preserve unavailable rows.

At each second use the unchanged before-only calibration and same conservative queue checks. A four-book snapshot must be usable at decision and again at attempt one second later. Exit is exactly 600 seconds after the attempted entry. Every plausible displayed choice must meet the fixed three-contract amount on either side. The recording must extend through all requested snapshots and registration must precede its slot; incomplete coverage is missing. Use the existing standalone four-coin risk, fees, execution drag and stress rules. For each joint opportunity, enumerate all 16 permissible coin directions, including basket fees and crossing the spread. How many distinct clocks allowed any positive basket even on the most favorable prices? At how many is even the optimistic bound nonpositive? How does a pre-decision direction from the frozen two-snapshot queue pattern compare with the all-long and mirrored controls? Document separately which stages are unavailable. Do not replace any unpriced attempted exit with a neighboring second. Diagnostic quotes are conditional estimates and no account orders or withdrawals are involved.

</details>

<details>
<summary>How much profit was reachable inside the ten-minute holding period?</summary>

Original file · [quote_path_protocol.md](crypto-trader-skills/research/new-strategies/quote_path_protocol.md)

The 209 completed demo trades included 42 gross winners that lost after charges. Compare all 16 fixed four-coin direction combinations and every whole-second joint exit on the already enrolled 03:15, 03:30 and 03:45 UTC December 3 L2 observation clocks. Keep those three non-overlapping clocks regardless of original entry signal. This separate diagnostic asks whether earlier synchronized exits could have paid for a three-contract market order on each coin. The first two outcome horizons had elapsed at registration. The last clock's signal and entry had already been seen. This retrospective opportunity bound does not select directions for trading.

Use the first received book strictly after each entry and each second 1 through 600, tracked independently for each coin, within one second of the boundary. Require all four in that window, uncrossed books and displayed quantities sufficient for three per coin. Reuse the eight-level validity and exchange publication-to-update age at most three seconds from the original study. Report the relative-clock and strict local-clock interpretations. No future quote enters a prior exit decision. Every exit is an independent counterfactual on the entry, not a separate trade. Model buying at ask and selling at bid with 5.9 bp fees and 3 bp drag on both sides. Measure base and 1.5 times stressed costs. Deny admission when the existing four-coin side-aware risk and margin reserve at entry fails at 5x and illustrative $136.80 capital. Slippage beyond the model, protection paths and actual orders remain unobserved.

For each clock report how many complete exit seconds exist, net at 600 seconds if observable, number of side combinations ever positive, the hindsight best and worst, and cost stress. If a basket is ever positive on an observed second, record whether the same direction could still exit in profit on the following second with a complete book. Missing seconds remain unknown. A hindsight winning exit is an opportunity ceiling on observed quotes, not an executable decision rule. Cross-check against an independent per-leg maximization wherever all 16 directions fit. Preserve compact source quotes and compare them to the native tape by digest.

</details>

<details>
<summary>First simultaneously fresh basket after an eligible clock</summary>

Original file · [quote_queue_protocol.md](crypto-trader-skills/research/new-strategies/quote_queue_protocol.md)

Registered 3 December 2026 before scoring the queue or the new forward observations. The 05:35 fixed endpoints were already known to fail on ETH. Treat that market capture as development data. Freeze two further independent-of-design, nonoverlapping decision slots on December 3 at 06:05 and 06:20 UTC. They are from the same market day. Use only public Delta india_testnet quotes, pre-decision time calibration and the four original contracts. No private calls, orders or changes to other workers.

The 209 actual ledger trades and the 62 historical R6 baskets motivate measuring how much direction and execution together can pay spread and expenses. Start checking at slot +30 seconds, once per whole second through +40 inclusive. Choose the first clock at which all four marketable quotes pass the existing conservative three-second book, depth, continuity and pre-only calibrated-clock checks. Disregard future price, exit availability and the presence of a signal when choosing that clock. Recheck at +1 second to model an order attempt. That one attempt uses its own spread, sizes and contemporaneous information. No retry. Evaluate exactly 600 seconds after that attempt. No entry or exit crosses a funding-hour boundary. A late or short recording, missing calibration, or incomplete market leaves the corresponding status or prices unknown. Any interrupted research feed remains a missing observation. Stop at the owner's quota reserve.

The experimental direction for each coin follows persistent order-book imbalance at decision minus 2 seconds and at decision. At both clocks require usable four-coin books. Each feasible quote must show strictly more bid contracts than ask contracts for long, or strictly more ask than bid for short, with the same sign across both snapshots. A tie, sign change, missing book or ambiguity for any leg means no four-leg signal. Calculate the candidate and its inverse and unconditional all-long control including the observed spread, 5.9 basis points each side plus 3 bp per side and 1.5x expense stress. Also record the optimistic hindsight envelope across 16 possible directions only as an execution diagnostic. Each outcome uses 3 contracts per coin, the original product quantities, 5x maximum, 80% combined margin on $136.80, $10 per-leg and $30 daily planned risk, assuming a flat standalone account. All feasible prices across clock uncertainty must pass. An interval is a modeled endpoint estimate. It cannot confirm order priority, fills, protective path, net funding, private cash or repeatable profitability. Preserve each missing denominator and the original fixed-clock comparison.

</details>

<details>
<summary>R6 opportunities by London and New York clock</summary>

Original file · [r6_clock_history_protocol.md](crypto-trader-skills/research/new-strategies/r6_clock_history_protocol.md)

Freeze before downloading or scoring data for this calibration. Enroll all 14 consecutive UTC dates from November 19 through December 2, 2026 inclusive, including Saturdays and Sundays. On each date put the original London 18 five-minute clocks at 07:55 through 09:20 UTC and the original New York 18 at 14:25 through 15:50 UTC. The sampled period and the December 3 registrations share winter UTC offsets. Do not retrospectively change either session or select better hours.

At each of the 504 registered clocks preserve the archived R6 lag. Use seven Binance USD-M five-minute pricing and positioning observations per BTC/ETH/SOL/XRP at timestamps t−40m through t−10m, with latest kline closed at t−5m. Use daily official SHA-256 verified kline and metrics ZIPs. If a date’s archive is unavailable, retain its missingness; a separately labeled official REST reconstruction may be used if all required rows of the original public streams exist with the same data definition. Read all 24 preceding five-minute testnet traded candles including t−5m, require positive final volume per coin, and apply the original excluded top-of-hour/cross-hour funding condition. From otherwise measurable inputs use the original large_trader_divergence implementation without changes to thresholds, quantities or prefixes. Retain all registered slots, with gate priority funding, missing Binance feature, incomplete Delta history, inactive latest Delta, rule abstention, or signal. Distinguish other missing public live checks (receipt latency/revisions, product status and order book) from a valid reconstructed direction. These calendar estimates are not live approvals.

For each date/session show number of gate outcomes, occurrence of at least one qualifying R6 signal, first and subsequent signals. Across all dates count observed sessions and days with at least one signal and whether the first observed signal on a given day belongs to London or New York. Also split business-day/weekend; exchange holidays are not removed. Missing observations can hide signals, so report observed occurrence lower bounds and all-measurable eligibility or upper bounds as appropriate. Do not call this a fill probability. No tuning or causal claim from these previously used dates.

As a secondary diagnostic, for all actual signal clocks obtain public native testnet traded and mark one-minute windows. To preserve comparable access, use only the original lag_response.trial fixed $136.80, three-contract-per-leg planner, active prior minute, at least three contracts in entry and exit candles, 1% stop and 2% target before ten-minute deadline; use the original mark-trigger/next traded-minute opening convention, including adverse first if ambiguous. Keep unresolved legs and no risk approval distinct from a completed model basket. Report fixed-start standalone base economics and 1.5× stress uses 5.9 bp commission and 3 bp execution allowance per side. Do not infer private portfolio load, timely quote availability, news latency or actual fills. No account or live-schedule changes.

</details>

<details>
<summary>Can a causal portfolio profit exit improve R6&#x27;s return?</summary>

Original file · [r6_exit_lock_protocol.md](crypto-trader-skills/research/new-strategies/r6_exit_lock_protocol.md)

Freeze this transfer before scoring intermediate marks. The 62 entry directions, original standalone/chronological outcomes and cost hurdles are already known. Keep every original R6 signal and the original entry model. The earlier [basket lock](crypto-trader-skills/research/new-strategies/basket_lock_protocol.md) was studied on a different entry strategy. Apply its existing code and numerical settings unchanged to these 62 offers on both Delta venues.

While all legs remain open, once a completed minute's four mark closes imply a positive liquidation net greater than one side's fee and execution allowance on entry notional, wait one full additional minute and try exiting the four legs at the next opening. Preserve ordinary 1% stops and 2% targets throughout the delay. A touched bracket takes precedence; cap the hold at ten minutes. Keep missing mark paths and volume below three at the required exit uncertain. The trigger is knowable after the minute closes and the fill-price proxy is later. No instantaneous profit-taking or assumed fill at the trigger.

Apply the distinct-hypothesis exit and the original exit to (1) each independently funded signal, and (2) each model's own $136.80 account with no concurrent baskets, $30 daily and $10 per-leg planned risk, up to 5× leverage and 80% margin. Recompute the next allowed entry and daily losses from each policy's actual modeled closes. In each venue report activations, completed early exits, P&L and wins with base and stressed costs, drawdown and overlap; report changed and unchanged outcomes on the same standalone entries and all unresolved outcomes. Split the standalone production sample into the fixed two seven-calendar-day halves to examine chronological consistency. A change in realized win rate alone cannot establish repeatable profitability. No orders or changes to the original prospective R6 pilot.

</details>

<details>
<summary>Can the original nine unpriced R6 exits be recovered?</summary>

Original file · [r6_exit_trace_protocol.md](crypto-trader-skills/research/new-strategies/r6_exit_trace_protocol.md)

Freeze before searching any alternative price tape. Source roster r6_clock_history_results.json SHA-256 3f515698c90de7f11c451a87c7c903e7d44f70988230f9c4aec5cf7ef28da3bf. Enroll the nine standalone candidate baskets with original status unknown_exit and all ten non-modeled legs. Respect their specific symbols, sides and prescribed minute, without changing entry, duration, stop, target or sizing. All ten unknown legs belong to SOLUSD or XRPUSD and the original clock is the exact ten-minute deadline. Protect the original replay and count known components as partial estimates only.

Use official publicly accessible Delta India testnet, never production or another exchange. For every unresolved leg audit the original minute OHLCV and the first five seconds of that exact minute where supported. A narrowly queried repeat of the minute endpoint is a reproducibility check, not a second independent source. Examine official public trade prints and documented historical archive access, with explicit symbol, event time and size; if the endpoint only returns a recent tail, verify the actual timestamp range (and a bounded old-date filter probe) rather than treating omitted historical prints as zero trades. Check venue identity and contract quantity. Use a bounded contemporary positive control on the same instrument, as well as a known historical BTC five-second positive control where SOL/XRP are unsupported. Archive raw query identity, body and integrity hashes. Report rate/HTTP errors separately from genuine empty or unsupported results.

An alternative source could support the existing OHLCV model only if the exact minute's first trade price and total eligible contracts ≥3 can be substantiated with consistent testnet records (or finer complete-price/volume series). An exact traded print outside that minute or a coarser enclosing candle does not qualify. If sources conflict, report the contradiction and retain the original unresolved value. Absence of public market activity cannot establish whether a private position closed. An authentic bid/ask, isolated low-volume print, mark price, stale candle or higher-timeframe proxy does not resolve a three-contract modeled close.

Report new fully supported baskets / 9, traceable legs / 10, original known-leg sums, supported gaps and their cause. Preserve null unknown net, interval and win rate wherever cash bounds are not justified; do not assume stops, fees budget, later prices or aggregates bound execution. Report only conditional algebraic one-sided bounds from strictly nonnegative price and the actual contract payout/cost formula if genuinely informative, explicitly as such. No continuation of the holding period, new candidate, workers, orders or changes to the account.

</details>

<details>
<summary>What would a one-opportunity-per-day R6 experiment have observed?</summary>

Original file · [r6_first_offer_protocol.md](crypto-trader-skills/research/new-strategies/r6_first_offer_protocol.md)

The live pilot has one shared cohort allowance across London and New York. The [session history](crypto-trader-skills/research/new-strategies/r6_clock_history_readout.md) reports 62 independent hypothetical offers on 14 days. The four wins among its 14 priced baskets and the nine unknown exits are already known. Freeze the following selection rules before joining time-of-day ranks to payoffs. Use all 14 dates with no tuning. Share the original BTC, ETH, SOL and XRP signs, three contracts, fee, execution allowance, ten-minute bracket model and historical $136.80 cash.

1. Each UTC date is a distinct counterfactual experiment. Select the earliest **public signal** across both sessions solely by publisher timestamp. Consume that day's opportunity even when the minute model later labels prior activity, entry or exit inadequate. Report no-signal dates, selection timestamp, session and every status. As diagnostics, run the same first-public rule independently in London and New York. Those alternatives share dates and cannot be added together.
2. In a second daily policy, skip a public signal only if the original **pre-entry** minute history, prior activity or pre-entry planner rejected it. At the first remaining signal, commit the day to that offer before consulting entry-minute volume, actual open, at-open risk or any exit. A failed or partially observable attempt still consumes the day. This is a research policy; the live controller has its own account evidence and rules.
3. Keep the first observation under each policy over the complete 14-day period as a separate counterfactual for one allowance across all dates. Report priced, unknown admitted exit, other veto, no signal and net outcomes separately. For all 62 original offers and again for the selected subsets, calculate sharp binary bounds among the admitted fully entered modeled baskets: minimum = known winners / (settled + unknown exits), maximum counts every unknown exit as a winner. For zero admitted baskets leave the interval undefined. Include hypothetical average gain the unknowns must earn to offset a known net loss. A bound on the fraction of past winners is not a future probability. No account action, backfilled fill, candidate promotion or new live restriction.

</details>

<details>
<summary>Two read schedules for four India testnet market snapshots</summary>

Original file · [r6_quote_schedule_protocol.md](crypto-trader-skills/research/new-strategies/r6_quote_schedule_protocol.md)

Freeze before sampling. Run once, in one authenticated India testnet MCP session. Register eight consecutive four-symbol snapshots as four crossover pairs in this order: AB, BA, BA, AB. Wait at least seven seconds after a snapshot finishes before starting the next. To avoid the existing registered observer, defer a start in the 20 seconds preceding or 75 seconds after any :05, :20 or :35 UTC slot. Log individual actual times. There is no retry for a missing or incomplete read. Public market observations and private-leverage-read success/eligibility flags only may enter the output. No wallet or order tools, writes, leverage changes, signal, risk-budget check or account eligibility claim.

Each observation reads the same four symbols and call count per symbol. In A, run the unchanged IOCReceiptEvidence.market_snapshot implementation for all four symbols concurrently. In B, request all products together, then the existing leverage setting for every successfully identified product concurrently. Once that preparation finishes, request the four tickers and four depth-one books concurrently. Use the unchanged IOC normalizer with the returned data and actual book receipt times. No caching across samples. Stage preparation failure makes that symbol ineligible but retain partial public evidence. Allow only get_connection_status, get_product, get_product_leverage, get_ticker and get_orderbook, with exact symbols/product IDs.

Evaluate both arms at the final snapshot timestamp with unchanged host-clock rules. Require book exchange time, actual book-receipt time and ticker exchange time each to be no more than three seconds old and not future, book publication not after receipt, uncrossed positive bid/ask and at least three contracts displayed on both sides. Also report the original IOC product/spread/leverage eligibility flags separately. Record receipt ages of the book and mark to distinguish observations already stale when delivered from fresh observations that aged while the remaining basket was collected. Record round durations, total symbol pass counts, four-symbol passes, and matched pair changes. Actual quotes at different times cannot show a counterfactual effect at a single instant. Never loosen original risk or execution requirements on the strength of this small timing comparison.

</details>

<details>
<summary>Production execution comparison at the 62 registered historical R6 signal clocks</summary>

Original file · [r6_session_transport_protocol.md](crypto-trader-skills/research/new-strategies/r6_session_transport_protocol.md)

Freeze before scoring or retrieving production prices for these clocks. Use the complete signal list and signed sides from the fixed 504-clock, November 19–December 2, 2026 testnet signal-calendar reconstruction. Inputs SHA-256 `85bd0c9c824c80bc32a96f6e797de049382e29875ec0fc97a288d448531cba6e`. Signal selection used the original lagged Binance features and prior testnet activity. Test all 62 signals including those the native testnet model could not enter or resolve. Production is a public execution comparison using the original selection, not a substitute prospective signal, quote or fill.

At each signal capture only the official Delta India production trade and mark one-minute windows at t−1 through t+10 minutes inclusive for BTCUSD, ETHUSD, SOLUSD, XRPUSD. Use the original 3 contracts per coin, each venue's contract metadata and tick size, $136.80 fixed standalone or initial account equity, maximum 5× leverage, 80% margin, $10 per leg and $30 daily loss budget. Entry and exit minute each need evidence of at least three contracts. Use registered mark-triggered 1% stops and 2% targets, conservative ambiguous and gap rules, independent 5.9 bp fee plus 3 bp drag per side and 1.5× cost stress. Report original signed rule and independently risk-checked reversed and always-long controls, and compare them only at jointly measurable clocks. Report known matched candidate returns against native testnet, all-offer statuses and independent mark endpoints separately.

Continuous standalone and chronological evaluations span the full 14 UTC dates without session or daily equity reset. The chronological model may own just one basket at a time. After a settled basket skip later clocks strictly before the latest leg's exit-evidence timestamp. A signal exactly at that timestamp can reuse capital as an optimistic minute-boundary convention; state it explicitly. Increment realized losses in their actual IST dates; reset daily budget by IST date while carrying equity. A new signal after an admitted but unmeasurable exit is suspended for the rest of the window. Standalone signals use fresh $136.80 and no prior loss or position. Show which clocks were available under each venue's independent chronological path. Protect against hindsight selection of venues or independent tails. No new orders and no rule adjustment.

</details>

<details>
<summary>R8 fixed dual-passive basket research</summary>

Original file · [r8-protocol.md](crypto-trader-skills/research/new-strategies/r8-protocol.md)

Frozen 2026-12-02 20:09 UTC before evaluation. Only the following public quote-and-print test may be scored here. The active recorder already covers the prospective period.

At each 15-minute UTC boundary with flat inventory, compare Delta top-of-book midpoints at the boundary and 60 seconds earlier. Require all four USD perpetuals, tick-aligned strictly uncrossed quotes, at least three contracts on both sides, and local receipt plus venue timestamps no older than three seconds. Rank the four percentage midpoint returns, breaking ties by symbol. If the strongest minus weakest is under 5 basis points, stay flat. Otherwise bid for three contracts in each of the bottom two and offer three in each of the top two. This is a cross-sectional reversal hypothesis. Fixed contract counts allow unequal notionals.

Post all four at the observed best bid or ask, after 250 ms modeled latency, provided that each price still rests on its own side and all four remain eligible. Maximum entry lifetime is 60 seconds from the decision. A trade-through requires a later correctly opposing taker, strictly beyond the original limit, in the same connection, with eligible exchange, publication and receipt time and unambiguous positive contract quantity. Count up to its observed quantity. Touches get zero. A continuous local path still does not prove an exchange fill, queue rank or complete account-level history.

Evaluate every second with fresh two-sided books to guard position exposure. Eligible individual prints inside a second are processed before that second's book evaluation. Missing book/stream continuity for submitted legs renders the batch unresolved and blocks later overlapping exposure; report earlier observed activity separately. Cancel remaining entries at 60 seconds. Unless all twelve contracts have entered, flatten residual inventory on the first eligible taker book at the 60-second deadline with sufficient size. Full baskets use a 1% protective stop on the executable liquidation side of each leg. A leg can place a passive take-profit on its first fresh book once it has an open quantity and the opposite top price achieves at least 15 bp gross versus its anchored entry. Post that top price with 250 ms latency and validate that it remains passive when active. Take profit only via strict trade-through; partial exits reduce exposure. Exit at ten minutes from the first fill of that leg using the executable quote and depth. Stop and timeout take precedence over posting new targets. Entries may still be arriving when a take-profit executes; unfilled entry contracts expire on the original schedule. No funding crossing is allowed (conservatively exclude crossing any UTC hour). Ignore stale, duplicate or ambiguous prints as fill evidence.

Reserve three contracts per leg using archived contract value and tick. Assume illustrative cash of $136.80, at most 5x leverage, margin plus fee reserve at most 80% of cash, per-leg planned loss at most $10 including fees and a $0.50 contingency, and a conservative $30 daily cumulative realized-loss budget. For planning, reserve greater of 10 bp or 5.9 bp plus 1 bp on each side, plus 3 bp drag per side, and 1% stop. Maker cost assumption 2.36 bp commission and 1 bp drag per fill. Taker cost assumption 5.9 bp commission and 3 bp drag. Record gross, fees, drag and net separately. Plans use modeled settings and historical public product terms. No private account interaction.

Historical universe is finalized public archive before 20:09 UTC and prospective decisions start at 20:15 UTC, using the same frozen rules on subsequent finalized chunks of the existing run. A missing ten-minute future or observation failure is reported explicitly. Record denominators and avoid profitable-skill claims from hypothetical or incomplete evidence.

**Pre-evaluation amendment, 20:10 UTC.** The ten-minute limit is basket-wide and begins at the earliest observed entry fill. All residual legs exit at that same exact deadline, including contracts acquired later. This amendment supersedes the per-leg timer in the original paragraph. No historical or prospective outcomes had been evaluated when the amendment was recorded.

**Protective-stop clarification, 20:13 UTC.** A protective stop also cancels the outstanding entry quantity for that leg. A take-profit cannot sell contracts received after its original posted quantity was fixed. The three earlier historical slots had no accepted basket. The first prospective clock is still 20:15 UTC.

</details>

<details>
<summary>Repeated-day after-cost test for the ETH pattern in catalogue 1829</summary>

Original file · [renewal_pattern_protocol.md](crypto-trader-skills/research/new-strategies/renewal_pattern_protocol.md)

Freeze before calculating joined price outcomes. Catalogue #1829 had positive pooled BTC/ETH net results in its two Binance 30-minute windows; BTC lost and ETH supplied the pooled gain. The pinned FMZ source hash is `359e97db71a525da8cd51165923cdc65df8e241fd09228e75924befd2795d2b6`. Its long requires the ETH close below the 20-bar SMA minus two population standard deviations with 3-bar smoothed 14-bar stochastic K below 20. Its short requires close above the **basis** and smoothed K above 80. The source calls its first Bollinger return upperBB, but Pine places the basis first. The code does not use the D input to decide direction. Verify these facts in the original source and [Pine tuple documentation](https://www.tradingview.com/pine-script-docs/language/variable-declarations/).

Use every :05 and :35 UTC. Twenty contiguous completed 30-minute Binance ETHUSDT perpetual candles end five minutes before decision; construct each from six consecutive positive-volume five-minute candles with complete OHLC, without using the decision candle. A zero or absent stochastic range is unscored. Evaluate entry conditions every scheduled close. Transfer the ETH direction to three contracts each on BTCUSD, ETHUSD, SOLUSD, XRPUSD. The original automated trade state, sizing, ATR trailing exit and profit model are not reproduced. The purpose is testing whether repeated, pre-observed net price movement improves a four-coin ten-minute decision.

Train on September 1–15, 2025 UTC, the earliest full archived block of four-coin production minutes in the calendar study. Assess chronologically November 11–20, 2026 and November 22–December 1, 2026 as two separate disjoint blocks. Within each date freeze the training book before 00:00 UTC. Include prior sampled dates only and never carry any unexamined intervening dates as synthetic evidence; second test block can learn from the first. For each original sign, every preceding date with an observed pattern return gets equal weight. Require at least two distinct winning dates, strictly more than half of observed dates winning, and strictly positive unweighted mean daily after-cost return in dollars. Each daily return is the arithmetic mean of that day's valid production fixed ten-minute four-coin endpoints for that sign. An endpoint is valid only if every four-coin entry and exit trade candle reports at least three contracts. Use the historical open at entry and ten minutes later, contract multipliers, 5.9 bp fees and 3 bp execution allowance each side. Missing endpoints are unknown and excluded from the estimator with coverage counted. A no-signal date is not a losing date. If a sign fails admission abstain, never flip it after observing subsequent returns. Training labels can be observed simulated outcomes even on dates the policy would have abstained. No future close may enter any training book.

For both holdout blocks simulate the already registered planner (three contracts each, $136.80, up to 5x, 80% margin, $10 per leg, $30 IST daily remaining risk, 1% stop, 2% target, ten-minute deadline, 1.5x cost stress). Apply it independently to captured native testnet and public production trade/mark candles. Score filtered and unfiltered opportunities at original clocks, opposite and always-long controls, independent starting cash and chronological model accounts. Keep incomplete prices, vetoes, suspended account wealth and zero exposure explicit. Calendar dates were previously used for other studies. Frozen cutoff and grouped evidence are historical research only. No orders.

</details>

<details>
<summary>Prospective executable-entry repricing on the original residual observer</summary>

Original file · [repricing_forward_protocol.md](crypto-trader-skills/research/new-strategies/repricing_forward_protocol.md)

Enroll every remaining original residual clock from December 3, 2026 04:05 UTC through December 4 23:35 UTC (inclusive), :05, :20 and :35 each hour. Keep every enrolled clock, including missed or interrupted phases, without replacement. The original observer already records public Delta India testnet pre-decision trade/mark history, then on-time same-clock books and marks after a valid signal, followed by a ten-minute endpoint after a valid entry observation. Use only those existing pre-scheduled receipts. Register explicitly before the first included clock; no new observer, historical backfill or orders.

Reproduce the source rule's signal using the original 13 complete five-minute bars and pinned product metadata. On an on-time decision, derive each terminal price as its last closed trade price multiplied by exp(the original forecast log return), exactly as in the March transfer. Classify a signal only when the original entry receipt meets its full timing, freshness and displayed-size checks on all four markets. Take three contracts per coin on the original direction: buy at the ask, sell at the bid. Retain when total signed forecast-terminal-minus-entry USD across the four legs exceeds 0.00267 times actual entry notional, else veto. Use fixed directions; do not replace the incoming quote with the mark, last trade or a candle. Distinguish no signal, missing evidence, an invalid quote, a rejected forecast and a retained forecast.

For valid entry and exit books measure comparative ten-minute endpoint returns for source directions, all-long and reversed directions at identical clocks, crossing the appropriate book side in both directions for each alternative. Deduct 5.9 bp fees plus 3 bp drag each side; report 1.5× cost stress. Keep retained/rejected aggregates and a separate fresh-entry population with stand-alone original planner and directional risk/margin eligibility ($136.80 illustrative cash, max 5×, 80% margin, $10 leg and $30 day starting-risk allowance). The endpoint-only observer has no continuous protective-price path or real fills; consequently report no account balance progression, realized win rate, actual P&L or closed trades. Mark a vetoed endpoint as counterfactual. A stale or absent exit remains unknown; a missed decision remains missed. Store numbers of retained/rejected, missing and eligible clocks separately. This is an additional prospectively specified subset of the original schedule. Registered before evaluating enrolled clocks, with no parameter changes and no qualification from endpoint-only data.

</details>

<details>
<summary>Price recheck on the public India perpetual market</summary>

Original file · [repricing_public_protocol.md](crypto-trader-skills/research/new-strategies/repricing_public_protocol.md)

Before querying market prices, freeze the existing 140 March residual signals and their four signed directions, the 14 selected UTC dates, and March 16–23 versus March 24–31 partitions. The dates and testnet results are already known. Keep every signal and compare two separately labeled transfers on the same Delta India public **production** perpetual candles. The original USD targets and multiplicative fractional forecasts are already fixed by the testnet capture. No signal will be refitted using production outcomes.

For each original target P and the last completed original five-minute testnet trade close A, evaluate two prospective-in-information-time rules: (1) literal target P evaluated against the public production entry price, with potentially different venue levels; (2) the same ratio P/A multiplied by the last completed production five-minute trade close for the same coin. Use four production opening prices, each supported by at least three traded contracts in its minute. For each arm retain exactly when the sum of signed remaining target differences multiplied by fixed three-contract quantities exceeds 0.00267 times combined entry notional. Compare both with a no-veto baseline and separately record count where the literal and fractional decisions agree. For consensus diagnostics partition into both retain, both veto, disagree or missing. Do not introduce a consensus trading arm.

Pool the original production minute bars into each of the 13 preceding consecutive five-minute history points for margin planning. No look-ahead, and no fill inference from aggregate minute volume. Require complete prior production history and positive volume in the last completed five-minute bar; no independent refit of the directional signal. Evaluate four fixed equivalent three-contract positions at public production opens and completed production mark stop/target triggers with next-minute trade-open exit and an exact ten-minute deadline, stop 1%, target 2%, conservative tick rounding and minimum three traded contracts in the exit minute. Evaluate always-long and reversed sides on the same observation as directional controls. Also keep all-signal ten-minute production mark endpoints separately.

Keep the original campaign instrument quantities, ticks, modeled transaction fees of 5.9 bp per side plus 3 bp execution cost per side and 1.5× cost stress. Compare static original product unit and tick fields with publicly reported production product metadata. Evaluate three independently managed synthetic accounts (no veto, literal, fractional), starting at $136.80 with a maximum 5× and 80% combined margin, $10 per-leg and $30 IST-day limits. Carry cash and daily loss across the two March partitions as in the original transfer and suspend on unresolved open exposure. There is no reset when the second half begins and no account activity for controls. Separately report all priceable baskets, whether risk-admissible or not, and fixed-cash standalone admissions. Match directional controls at identical clocks. Missing production minute history or quote evidence remains missing. This research does not access any private production account. [Original testnet protocol](crypto-trader-skills/research/new-strategies/repricing_transfer_protocol.md) · [Fixed targets and signals](crypto-trader-skills/research/new-strategies/repricing_transfer_results.json) · [Public venue API](https://docs.delta.exchange/)

</details>

<details>
<summary>Transfer test of entry-price repricing on the frozen March residual signals</summary>

Original file · [repricing_transfer_protocol.md](crypto-trader-skills/research/new-strategies/repricing_transfer_protocol.md)

Before inspecting the retained/rejected outcomes, fix exactly one transfer. Use the 140 prespecified March clocks in the existing residual strategy and preserve its four directions, 14 observed signal dates and chronological partitions (March 16–23 and 24–31). Those source dates were studied before; this is retrospective. The previously studied transaction-price strategy rejected six losing counterfactuals, which motivated this transfer and cannot independently validate it.

For each source forecast f = common BTC/ETH pressure minus local residual (an expected ten-minute log return), fix the predicted terminal trade price as the last closed five-minute trade close multiplied by exp(f). There is no extra half-gap assumption for this source forecast. On the originally proposed three-contract side d, at new entry price x, compute signed residual expected USD = sum(quantity × d × (forecast terminal price − x)). Compare it with the source strategy's existing stressed hurdle 0.00267 × sum(quantity × x). Retain only strictly positive excess. Freeze directions. Compare against a baseline that omits only this new repricing test, with identical capital, market data, admission and costs. Compare retained and vetoed opportunities, including their mirrored and always-long controls. Do not adjust the formula with knowledge of the results.

At every original signal, obtain public 1-minute BTC, ETH, SOL and XRP trade/mark candles from the minute of entry to its ten-minute deadline inclusive. Only positive-volume trade-open bins with volume of at least three support the changed price comparison. A candle is a price sensitivity and does not establish a simultaneous displayed bid or ask, depth on a particular side, or fill. A separate group records missing or too-small entry volume. For each group report all-signal mark-to-mark returns after nominal 5.9 bp fees and 3 bp drag per side. For directly observed active trade-to-deadline outcomes apply the original 1%/2% mark-triggered stop/target, next causal minute's traded open or exact deadline, at least three contracts total in that chosen exit minute. Both cost and 1.5× stressed cost P&L use actual modeled entry and exit notional. No reclassification based on subsequent market movements. Missing exits remain unknown. Mark endpoints do not settle cash.

For source-planner-admitted clocks produce standalone repriced and baseline outcomes under exact three contracts, $136.80 starting cash, 5× leverage cap, 80% capital limit and the recorded $10 single-leg/$30 IST-day reserve. For separate chronological accounts use cash from prior modeled settlements to administer the original planner and directional reserve each time, limiting planned loss by the day's accumulated realized losses conservatively charged per losing leg. The two versions stay independent. An unavailable entry cannot open a modeled basket. An admitted but unresolved exposure suspends its account. The registered 05,20,35 clocks avoid funding and overlapping holds. Report known partial results separately, with unavailable full P&L expressed as unknown. No account order.

</details>

<details>
<summary>Prospective observation of frozen residual transmission</summary>

Original file · [residual_forward_protocol.md](crypto-trader-skills/research/new-strategies/residual_forward_protocol.md)

Register all 141 consecutive :05, :20 and :35 UTC decision clocks from December 3, 2026 01:05 through December 4, 2026 23:35. Keep missed clocks in the denominator, without replacement. Use only Delta India testnet public GETs for BTCUSD, ETHUSD, SOLUSD and XRPUSD. No private endpoint, account, orders or exchange fills are involved.

At each clock t begin after the prior five-minute candle closes, using the first observation at or after t+1 second. Collect all thirteen completed trade and mark candles preceding t, with requests restricted to t−3,900 through t−1. Save exact received rows and data hashes with request and receipt times. The deadline is t+30 seconds. Missing candles, invalid rows, partial responses or late completion prevent a signal. Apply the original residual_newdays.propose function and pinned product definitions, with no refit or substitute rule.

For every on-time signal, issue a second independent batch of public requests *after* the direction is recorded. Save entry L1 depth and reported mark price. The book and ticker requests must finish by t+55s. Use the latest completion of this batch as the entry observation anchor. At that anchor plus 600 seconds, request the endpoint batch and allow five seconds for completion. Record the actual intervals, including the local receipt times for each leg. Only same-symbol, uncrossed positive books with at least three contracts on both sides, valid prices, and book/ticker and local receipts no more than three seconds old at batch completion qualify. The ticker timestamp dates the ticker snapshot and does not independently establish the last exchange revision of its mark. Preserve missing and stale endpoint evidence; a later request cannot replace it.

For each on-time signal also collect the three completed five-minute trade and mark candles stamped t, t+300 and t+600 at t+905 through t+935. These are delayed closed-bar evidence for the original fill model, separate from live receipts. The entry at the earlier candle open is retrospective and cannot be described as tradable at that price after the signal was calculated. The fixed source simulation and costs (5.9 bp fees, 3 bp drag per side, original risk/margin, 1% stop, 2% target, ten-minute deadline) remain the reference for a separate completed-study replay. The public observer does not settle or book account P&L. Keep every attempt explicit, including interrupted attempts. Never issue a historical request to backfill a missed live phase. The final collection window ends December 4, 2026 at 23:50:35 UTC.

The local, finite collector uses a process lock and durable per-slot phase rows on F:. A restart skips recorded results and records interrupted or elapsed phases explicitly. Once the capture has ended, verify source chronology, admitted exposure, complete exits, costs and independent-day coverage before interpreting performance.

</details>

<details>
<summary>Anchor pressure minus local dislocation</summary>

Original file · [residual_newdays_protocol.md](crypto-trader-skills/research/new-strategies/residual_newdays_protocol.md)

Frozen for the second halves of February and March 2026 UTC, before requesting new candle outcomes. The workbook evidence shows that the recent long-only demo had 49/209 after-fee winning legs and 42 gross winners lost to costs. A four-market hypothesis distinguishes temporary local trade-price distortions from a pressure shared by the two principal markets. [Source workbook audit](crypto-trader-skills/research/workbook-analysis-2026-12-03.md)

At minutes 05, 20 and 35 UTC every hour, read only the thirteen five-minute trade and mark closes ending before the decision. For each asset subtract the median of the twelve earlier positive-volume trade/mark log ratios from its most recent such ratio. Require at least eight active reference observations, an active latest candle on every asset, and complete timestamp grids. When the BTC and ETH residuals share their sign, define common pressure as their arithmetic mean. Forecast each leg's next ten-minute log trade-price move as common pressure minus its own residual. This tests transmission of a shared impulse and removal of a venue-specific distortion, assigning one simultaneous direction per asset. Require all four nonzero forecasts and an absolute-forecast average, weighted by current three-contract notionals, strictly greater than the stressed 26.7 bp round-trip costs. No exposure scaling, threshold tuning or training from these dates.

Test February 16–28 and March 16–31. Exclude whole UTC dates with observations previously present in any of nine named new-strategies Delta archives, including historical warmup and BLS event or placebo windows. Dates may have been seen by other archival catalogue research. Classify two fixed halves of March (16–23 and 24–31) as chronological descriptive partitions of the same block. If no new day in either block supplies all four trade and mark series, run one separate previously archived August 1–15 replication, labelled reused. Compare the proposed basket with always long using the same ex-ante cash and decision at settled clocks. A secondary all-signal check measures the subsequent mark direction with budget and brackets omitted; it cannot estimate executable account profit.

Reuse three contracts per leg, four assets at once, 5× leverage ceiling, 80% margin share, $136.80 starting cash per block, $10 per-leg and $30 daily risk limits, 1% stop and 2% target with ten-minute deadline. Use 5.9 bp fees and 3 bp drag each side. Skip crossing the funding hour. No overlapping baskets. Suspend the affected block at an unknown entered exit. Preserve observation counts, including periods without data. A candidate needs at least thirty settled baskets across ten dates on **each** primary block, positive net base and stressed P&L, a positive UTC day-bootstrap lower bound at one-sided 0.05/24, income above the same-clock long benchmark, and complete exit coverage. Exclude gaps from inferred performance. No private-account order follows this diagnostic.

</details>

<details>
<summary>Prospective account admission for the second eligible R6 window</summary>

Original file · [resumed_forward_admission.md](crypto-trader-skills/research/new-strategies/resumed_forward_admission.md)

The additional eligible schedule runs December 3, 2026 from 02:15 through 03:40 UTC (07:45–09:10 IST). It contains 18 consecutive five-minute clocks. The schedule was sealed before any of its decisions. The public observer only measures the three original signals. Private admission applies only to the original large-trader divergence rule, at a decision with all required observations and the full private risk plan. UTC hour-boundary restrictions, the 60-second enrollment lifetime and the ten-minute position deadline still apply. [Exact schedule](crypto-trader-skills/research/new-strategies/resumed_forward_admission_schedule.json) · [Private execution terms](crypto-trader-skills/research/new-strategies/round6-execution-study.md)

The account reader identifies a unique eligible window from the decision timestamp and verifies its pinned manifest and every originally registered observer, signal and calibration hash. The first eligible window retains its original hash. The intervening 00:45–02:10 UTC public study has zero account-eligible clocks. A missing manifest, changed byte, unsupported clock or overlapping register entries prevent new admission. All windows share the existing single-cohort journal and account lock; adding an observation window does not grant another cohort once the study has enrolled one. Previously recorded private exposure continues through the existing recovery operation. [Schedule reader](crypto-trader-skills/research/new-strategies/round6_enrollment.py) · [Account controller](crypto-trader-skills/research/new-strategies/ioc_live_study.py)

Four local fixtures checked public-only exclusion across all 18 clocks, receipt freshness and slot substitution, schedule tampering and ambiguity, and reuse of the original settled cohort at a later eligible clock without a second order. The 33 existing IOC, margin and recovery fixtures also passed. The fixture with four settled legs exercises a synthetic venue. Run both checks using the project's Python environment:

```powershell
python -B resumed_forward_enrollment_checks.py
python -B -m unittest ioc_pilot_checks ioc_live_checks ioc_margin_checks ioc_margin_execute_checks
```

A separate authenticated account-only preflight at 00:44:57 UTC verified the India testnet environment, no open positions or pending orders, configured leverage within the cap, and day costs below the approved limit. Four fresh, adequately sized books were unavailable and this check had no current R6 enrollment receipt. Its outcome was do_not_submit, with zero orders. The new schedule starts later and requires its own current measurements. Verified demo P&L requires exchange fills and fees.

</details>

<details>
<summary>Fixed cross-coin ridge forecast for ten-minute dollar movements</summary>

Original file · [ridge_forecast_protocol.md](crypto-trader-skills/research/new-strategies/ridge_forecast_protocol.md)

Register before any outcome or coefficient is computed for this model. Train only on August 1–15, 2026 UTC. Use October 1–15 and November 1–15, 2026 UTC as two later fixed evaluations. Each period contains 1,080 scheduled opportunities: each hour at :05, :20, :35. No funding-boundary intervals. All inputs are from the existing native Delta India demo candle archive. The October and November prices were previously used by other studies; they are untouched by this model fit and specification, not future observations. Fixed three-contract BTC, ETH, SOL and XRP quantities, respectively 0.003, 0.03, 3 and 3. No intercept, feature or signal-threshold selection from the validation periods. No orders.

At decision t, latest permissible predictor is the close at t−5 minutes (bar starting t−10 minutes). Use four consecutive five-minute mark closes at t−20, −15, −10 and −5 minutes for all four coins, plus a positive-volume completed trade candle ending t−5 on each coin. Missing observations abstain. Across the three chronologically ascending five-minute intervals, calculate the four coin log returns, their equally weighted market mean and cross-sectional population standard deviation, all in basis points. This gives 18 features. Redundancy between the market average and coin returns is intentional, the quadratic penalty identifies the fit. Training targets are the four future dollar moves q × (mark open at t+10 minutes minus mark open at t). Include a training row only when all four targets and every pre-entry feature exist. Last training label must be strictly earlier than the earliest validation input. A training day with no eligible rows contributes zero weight and is reported.

Define one multi-output linear ridge fit on the complete training samples. Each UTC training date with samples has total weight exactly one; individual rows each weight 1 divided by that date’s eligible count. Use weighted training means and population standard deviations to scale predictors; replace a zero deviation with one. Center dollar outcomes on their weighted training means. Fit the 18×4 slopes by weighted least squares plus one times the sum of squared slopes on standardized features, equivalent to one unit-weight training day in the penalty. Unpenalized intercept is the weighted outcome mean in centered coordinates. Fixed regularization of 1; no tuning, rolling validation refits, external series or changes to weights. Retain both predictions and training constants for reproducibility.

Signed positions are the four forecast signs. A zero forecast or nonpositive implied exit price abstains. Use the latest permitted mark close as projected entry and add the forecast dollars divided by q for projected exit. Enter only if summed absolute predicted dollars strictly exceed 1.5 × (5.9 bp commission plus 3 bp allowance per side) × aggregate estimated entry-plus-exit notional. Report forecasts before this filter to distinguish lack of modeled edge from an inactive filter. Compare signed candidate, opposite signs and all long at identical clocks; keep all scheduled no-signals and per-day counts. Report gross, charges, net, stress, wins and matched denominators. For every admitted signal provide separate mark diagnostics without conditioning on actual bar tradability, and all-forecast mark diagnostics. No post-outcome shrinkage or side flipping.

For each registered signal use the original four-leg, side-aware three-contract risk planner at the latest four completed trade closes preceding entry (a separate execution check), and the basket reserve again at actual traded opening-price proxies. Fixed five-times maximum leverage, 80% margin, $136.80 per standalone test, $10 leg planned loss and $30 daily/basket cap. Previous trade bar must have positive volume on all four markets and each entry bar at least three contracts. Model each signed 1% stop and 2% target on the two subsequent native five-minute mark candles. At the detecting candle's next open use a positive, at-least-three-contract trade candle, cap favorable target execution at target, use adverse-first when mark ranges are ambiguous, otherwise exit at exactly ten minutes on a similarly qualified trade candle. Entry volume and bracket fills are ex-post bar proxies. Outcomes lacking an exit are unknown. No protective or sequential claim without a complete path. Compare all three independently risk-checked policies only where all settled. Run each sequentially per evaluation block, using cash, prior absolute loss from losing legs within each India day, and suspend that policy following its first unknown exit. No overlapping scheduled horizons. Separately report known sample, drawdown of known closes and terminal unknown when suspended. Replicate the weighted fit via a different solver and independently check prices/costs, chronology and counts.

</details>

<details>
<summary>Four-of-five Delta liquidity study</summary>

Original file · [rotation_five_protocol.md](crypto-trader-skills/research/new-strategies/rotation_five_protocol.md)

Freeze the universe as BTCUSD, ETHUSD, SOLUSD, XRPUSD and DOGEUSD. Compare the fixed first four with one rotation and all five named four-product combinations on identical public India testnet decision times. This is an execution-eligibility study. No account orders or strategy P&L are produced.

At each clock use 24 preceding completed five-minute trade candles per coin, all consecutive with positive volume for ranking eligibility. Approximate comparable trailing USD turnover by summing close × reported contract volume × product contract value for linear USD contracts. Rank eligible symbols by descending turnover and ascending symbol as a tie-breaker. Freeze the top four before any book is consulted. If fewer than four qualify there is no rotated basket. Do not substitute an alternate coin after observing a veto.

Evaluate each of the five combinations against its own history validity, original three-contract public planner and fee-inclusive reserve, assuming a long-side execution probe for all five, $136.80 illustrative cash, $0 prior day loss, 80% cash allocation, leverage up to 5×, $10 per leg and $30 combined. Lagged stage uses modeled 3 bp per side, actual-clock stage uses contemporaneous price, three-contract displayed depth both ways, original contract terms, 3 s book freshness and a ten-minute funding-clear window. Combinations are diagnostic counterfactuals, not five independent opportunities. A history-only result never counts as a book or account pass. The first window has four native REST receipts but no historical DOGE book. Use public five-minute DOGE bars if available, mark this retrospectively retrieved input explicitly and leave DOGE executable results unknown. Report the next available public snapshot as a separately timestamped case.

</details>

<details>
<summary>Preregistration of a Binance liquidation-snapshot exhaustion proxy</summary>

Original file · [round10proxy-protocol.md](crypto-trader-skills/research/new-strategies/round10proxy-protocol.md)

Freeze one four-coin rule before downloading or examining returns for the evaluation periods. Evaluate April 1–15, May 1–15 and June 1–15, 2024, inclusive UTC, separately and in that order. The only execution-price source is official Binance USD-M USDT perpetual five-minute klines. The feature source is the corresponding official Binance COIN-M inverse perpetual forced-order snapshot file on each of BTC, ETH, SOL and XRP. The two venues within Binance have different contracts. This proxy cannot establish performance on Delta.

At each UTC five-minute boundary (t), use only events in the 30-minute interval ending **one minute before** (t), with the upper bound excluded. Skip when any calendar date touched by this interval lacks a published, checksum-verified daily file for any of the four assets. Limit intervals and exits to the specified block; start evaluations only after that block's first full 31 minutes. File availability proves only that a snapshot series exists. Actual publication latency was not archived and the one-minute delay is an assumption.

Keep fully filled BUY or SELL snapshots with positive cumulative filled quantity, excluding invalid timestamps/quantities and inconsistent fields. Deduplicate identical rows; if distinct rows for a symbol have the same millisecond, discard that millisecond for that symbol. In the older 25 minutes of the interval, compare the **largest single cumulative filled contract quantity** for each side. Require one side to have at least twice the greater of one native contract and the opposite-side maximum. In the last five minutes require no retained snapshot on the dominant side. Buy the corresponding USD-M contract after a dominant forced SELL; sell after a dominant forced BUY. All four assets must independently qualify on the same clock. This compares quantities only within the same COIN-M instrument; no sum of contract counts across instruments and no estimate of total market liquidation volume is used.

Use three Delta-equivalent contracts for each leg, equivalent to 0.003 BTC, 0.03 ETH, 3 SOL and 3 XRP. USD-M prices/P&L are in USDT; the inherited illustrative USD budget is used at an assumed 1:1 parity. Use inherited synthetic product ticks for bracket rounding. This models base quantities and does not claim a historical Binance tick schedule or an order satisfying Binance native lot/minimum-notional limits.

For each block start with 136.80 USDT, a maximum allocation of 80% including fee reserves, at most 5× modeled leverage, $10 equivalent planned loss per leg and the $30 equivalent aggregate risk and daily loss gate. No overlapping baskets. Apply the shared signed reserve formula at the preceding closed price and again at the next available scheduled execution bar's open (the bar starting at (t)); a missing/nontraded entry bar is unresolved rather than shifted. Use fixed 5× to give the inherited budget its most permissive authorized leverage. Skip funding-hour boundaries exactly as in the earlier replay; observe the IST day boundary for realized daily loss. Use the inherited 1% stop / 2% target, conservative adverse-first ordering when a candle touches both, and ten-minute maximum exit using the scheduled candle open at the deadline. A missing material exit suspends that rule in its block. A bar supplies a price proxy, not a fill.

Apply 5.9 basis points modeled fee plus 3 basis points drag per side; additionally report 1.5× total modeled costs on the same settled trades. Report complete inputs, raw synchronized proposals, planning/entry vetoes, unresolved entries/exits, resolved roundtrips, gross/net results and drawdown where observed. A run with no affordable, settled basket has no measured win rate or return per trade. Retain all three outcomes, with no replacement dates, thresholds, candidate directions, or relaxed budget.

</details>

<details>
<summary>Round 2 · Local trades and the Delta mark</summary>

Original file · [round2-protocol.md](crypto-trader-skills/research/new-strategies/round2-protocol.md)

The previous rules used only BTC and ETH trade candles. In round 1 each lost after costs on the November cross-check. This round adds a contemporaneous public price reference. The mark can itself incorporate a contract price and is never treated as executable. All entries and exits use only the traded series. The three rule files freeze their thresholds without seeing outcomes for this round. The original workbook evidence, risk sizing and demo trading costs are described in [round 1](crypto-trader-skills/research/new-strategies/protocol.md).

Test May 1–15, June 1–15 and July 1–15, 2026 inclusive in UTC, with one preceding day of warm-up. May and June diagnose behavior and July is the locked check. Exclude the funding hour boundary at entry, within the hold and at its deadline. Use peers BTC ↔ ETH and SOL ↔ XRP, fixed before replay. The four selected coins appeared in the original campaign. Three contracts correspond to 0.003 BTC, 0.03 ETH, 3 SOL or 3 XRP. Use the same stop, target, 10-minute maximum hold proxy, modeled round-trip fees and stress, $10 planned loss ceiling and $30 daily loss limit as in round 1. Missing or zero-volume entries and missing triggered exits remain visible. Report per-coin and pooled results without counting them twice. Results for separate signals measure signal economics. A four-coin demo batch requires a distinct executable opportunity with combined margin, risk checks and correct order sides.

Keep the existing 30-trade/10-trading-day minimum, positive net and stressed net in every block and a positive lower day-bootstrap bound. For this round use a tail probability of 0.05/6 across all six attempted candidates to date. Repeated testing requires a locked and subsequently prospective evaluation; this small-sample interval is diagnostic. Record price-source hashes, missing timestamps, observed trade count and non-winning variants. Account order placement requires the demo environment and enough simultaneous eligible signals. Zero observable triggers are inconclusive. An absence of evidence for an edge is not a positive result.

</details>

<details>
<summary>Round 3 · Passive entry experiment</summary>

Original file · [round3-protocol.md](crypto-trader-skills/research/new-strategies/round3-protocol.md)

Rounds 1 and 2 selected a side and immediately paid to enter. This round fixes the price at which the strategy is willing to enter and lets the order expire. The three proposed prices use preceding five-minute market activity. Each formula is frozen in passive_quotes.py before reading the outcome tape. No parameter search. A candidate that cannot quote or fill at sufficient frequency can fail for that reason.

Use February 1–15, March 1–15 and April 1–15, 2026 UTC. Reserve April for the held-out cross-check. All four original instruments and paired references follow round 2, with three contracts each. Three separate hypothetical accounts evaluate the rules. Decisions occur at five-minute boundaries, based on 24 fully completed five-minute bars reconstructed from consecutive one-minute candles. Record genuine four-coin quoting opportunities separately from single-coin research. The experiment does not assume four simultaneous fills. A missing order book makes all historical fills hypothetical.

A quote must be on the passive side of the last trade, rounded away from it to the instrument tick. It is eligible to rest only after the first minute of the new five-minute interval. First minute latency and the subsequent one-minute order life are fixed in advance. The minute of placement must open strictly on the passive side of the order (trade price above a buy or below a sell). A fill proxy requires at least one tick of penetration plus at least three contracts of total minute volume. A touch alone expires unfilled. Total volume cannot determine queue priority. Crossed opening quotes have unknown maker eligibility and are counted separately. Research assumes the fill occurs at the limit in that minute. The ten-minute deadline uses the opening trade ten minutes after the fill-minute start. Actual holding time can consequently differ by up to one minute. Use 1% stop and 2% target. An adverse stop hit during the fill minute is charged; favorable targets in the entry minute are ignored because event ordering is unknown. Scan subsequent full minutes with adverse gap prices and stop priority. If there is no timely entry, use no trade. Missing exit prices after presumed entry suspend the symbol for the block and disqualify the affected result.

Use 5.9 bp commission on each leg even for modeled passive entries; the workbook provides this conservative taker fee proxy. Apply 3 bp execution drag on the exit, then stress all these costs by an additional 50%. Historical funding is excluded by forbidding a boundary anywhere from submission through the deadline, including entry on the hour. Maintain the $10 planned-loss ceiling and $30 daily realized loss stop, conservatively reserve the per-order risk on open exposures against the daily budget, and use the same per-rule sample, date count and base/stressed profitability gates as round 2 with a one-sided day-bootstrap tail of 0.05/9. Accounting uses raw USD. Diagnose single-symbol contributions, missing prices, quote opportunities, modeled fills and uncertainty before any prospective decision.

A positive candle simulation only supports a subsequent test with actual demo queue, protective stops, timed cancellations, margin and fees. A stale proposed quote must never be reused as a fresh order. No historical results are inserted into the real demo ledger.

</details>

<details>
<summary>R6 large-trader divergence, fixed early-2026 replication</summary>

Original file · [round6-early-registration.md](crypto-trader-skills/research/new-strategies/round6-early-registration.md)

Registered 2 December 2026 20:52 UTC, before querying or inspecting these blocks for the present experiment. Evaluate the first 15 UTC calendar days inclusive of January, February and March 2026. The exclusive end dates are January 16, February 16 and March 16. The earliest three months of the year determine the dates. The selected candidate is the previously frozen `large_trader_divergence` alone. No optimization or ordering by realized outcomes enters this replication.

Use the original R6 engine, third-party data definitions, seven-bar Binance feature sequence and lag, Delta 24-bar history, order/risk/funding rules, $136.80 fresh illustrative capital per block, four simultaneous three-contract legs, ten-minute deadline, and baseline/50% extra modeled costs. Use the original November 18 static contract metadata and disclose its historical limitation. Verify runtime source hashes against the original R6 results and publisher sidecar checksums for the Binance inputs. Keep pre-period warm-up, including the preceding month's last day. Archive withdrawals and missing Delta prints stay in coverage denominators. Report no estimate of profitability for blocks with zero settled baskets. Missing public candles cannot demonstrate unobserved tradability or its absence. Prior reuse of related dates is possible. This is a retrospective replication, with no order authority or promotion.

</details>

<details>
<summary>Prospective Delta demo test of the positioning-divergence rule</summary>

Original file · [round6-execution-study.md](crypto-trader-skills/research/new-strategies/round6-execution-study.md)

The registered round-6 large-trader divergence rule earned a modeled $0.04 on 13 July baskets and $5.35 on seven August baskets. September had no affordable entries. July lost $5.54 under the stressed cost assumptions. The purpose of this limited test is to measure signal availability, order acceptance, actual execution costs and net P&L on the demo venue. Its outcome will be reported alongside the failed historical qualification. [Historical selection evidence](crypto-trader-skills/research/new-strategies/round6-report.md)

#### Observation and enrollment

The first operational window belongs to peer_dip_bid through the December 2 20:35 UTC decision, including its original placement lifetime and any positions still open. Starting with the 20:40 UTC decision, enroll at most one new four-coin demo batch for large_trader_divergence. The original Binance data contract, ten-minute publication lag for the last metric timestamp, rule thresholds, synchrony across symbols and four signed directions are frozen in round6-protocol.md. Record every missing/stale/vetoed opportunity. The live observer must establish that all inputs were available before the decision or record their actual later receipt. An archive value of uncertain publication age cannot authorize an order.

At entry all four symbols must support their original three-contract sizes, distinct verified products, a fresh executable price with sufficient displayed size and an actual mark inside the protective bracket. Use one authenticated India testnet account, no foreign inventory or orders, original private ledger evidence for any earlier pilot, and a single cross-study account lock. Query cash, configured leverage, day loss including fees/funding, and both legacy campaign holds. Combined margin plus fee reserves must fit 80% of available USD, maximum leverage 5x, worst planned loss including buffers no more than $10 per leg, cumulative day budget $30. An unobserved or ambiguous setting, account mutation, existing exposure or receipt suspends fresh entries.

#### Execution and outcomes

Measure whether each of the four planned legs can trade within a price-protected immediate-or-cancel limit. Buy limits may exceed the observed ask by at most three basis points, and sell limits may fall below the bid by at most three basis points, rounded toward the stricter bound at the product tick. The local decision must stay fresh throughout submission. Each accepted entry must carry a verified server-side mark-trigger bracket derived from its conservative planned entry, with a 1% stop and 2% target. Record submission and fill times, actual signed instrument sizes, actual protective levels and fill prices. A venue refusal, immediate cancellation or a partial batch is an execution outcome. Reconcile and unwind only owned residual contracts via reduce-only orders. Start the portfolio's ten-minute deadline at the first confirmed fill, including partial fills. Never count a public price as a private fill.

The controller must first pass tests for partial execution, lost responses, cross-study exclusivity, order ownership, fee settlement, stop protection and deadline recovery. Resolve evidence of venue support for the attached bracket and IOC combination before an actual entry. Any ambiguity retains the bounded test in research. Scheduled execution stays disabled until these checks pass. No trading worker may reuse old paper-account state as a new strategy result.

Report accepted, partially filled, fully filled, refused, canceled, late and unresolved outcomes separately. Calculate net P&L only on verified exchange fills matched with the private fee and funding postings. One measured batch can diagnose execution. Repeated future observations are required to estimate the probability of an after-cost gain.

</details>

<details>
<summary>Round 6 registration — futures positioning and aggressor flow</summary>

Original file · [round6-protocol.md](crypto-trader-skills/research/new-strategies/round6-protocol.md)

The catalogue's Binance USD-M 30-minute pooled momentum rule #1829 retained +109.41 and +56.66 USDT after costs on 339 and 163 closes. Volatility-band rule #3874 posted larger totals with only 32 and 14 closes, two unsettled in each period and unusually large source positions. Moving-average and band rule #4885 earned just +1.48 USDT in its first window. The Delta demo ledger contained 209 long closes, $21.81 of commissions and −$23.90 net. Forty-two gross winners crossed into losses after costs. These observations motivate testing whether a 30-minute position change plus actual aggressor flow improves the economics of four-coin, ten-minute trades. They do not establish that any of the three mechanisms below works on Delta.

The input added in this round is public Binance USD-M open interest in base units, top-trader position and all-account long/short ratios, and reported taker-buy volume. Futures volume minus twice the sell volume identifies signed flow. Open-interest contractions can reflect voluntary exits as well as liquidations. A top-trader position ratio and a marketwide account-count ratio describe different populations and weighting conventions. Their difference is a hypothesis about positioning. Binance prices are USD stablecoin prices and serve as features only. [Binance public archive](https://github.com/binance/binance-public-data) · [Binance futures market data definitions](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data)

#### Frozen before inspecting these windows

July 16–30, August 16–30 and September 16–30, 2026 inclusive, UTC. Treat July as the first chronological evaluation, August as repeat one and September as the final historical check. Every candidate, threshold and cost was chosen before inspecting these dates for this experiment. Earlier project results used some August and September dates. The workbooks also contain other studies on overlapping markets. These periods provide repeated historical tests and cannot substitute for prospective observations. Retain all three outcomes and make no replacements or parameter changes after reading them.

At each eligible five-minute decision, take seven consecutive Binance bars and metric stamps whose labels run from 40 to 10 minutes before the decision. Thus the last five-minute kline closed at least five minutes before decision time. Require finite positive prices, positive open interest and ratios, valid traded volume and matching symbol/timestamps. Archive publication-time history is unavailable. The lag is an availability assumption. For each coin compute the 30-minute log change of price, open interest, top-trader position ratio and marketwide account ratio. Sum signed taker volume (twice taker-buy base volume minus total base volume) over the last six bars and divide by summed base volume. Use a shared cost filter. For each coin take the median absolute ten-minute log return over the three disjoint intervals and weight those four values by the preceding Delta close times three-contract quantity. Require this estimate of movement to exceed 26.7 bp. It measures past activity and does not estimate the future payout.

1. **Position build.** For each coin take the sign of its 30-minute price return. Require open interest to have risen on at least three coins, and price direction and signed taker flow to agree on at least three. All four price directions must be nonzero.
2. **Large-trader divergence.** Take the sign of the change in the top-trader position ratio minus the change in the all-account count ratio, both measured as log changes. Require an absolute difference of at least 0.001 on each coin and opposite movements of the two ratios on at least two coins. No close-to-mark, moving-average or market-order imbalance threshold defines the direction.
3. **Deleveraging reversal.** Take the opposite of each asset's 30-minute signed taker flow. Require open interest to have fallen on at least three coins, price and flow directions to agree on at least three, and absolute signed flow share to reach 0.05 for each coin. This tests pressure relaxing after positions are closed.

Use the existing fixed four-coin basket risk, margin and execution rules. Each rule starts each period with $136.80. Size is three contracts on BTC, ETH, SOL and XRP together, with no overlapping baskets, at most 5× leverage and an 80% cash allocation. Apply the $10 leg and $30 daily aggregate loss gates, a 1% stop, 2% target and ten-minute deadline. Use the next Delta trade open for all four entry proxies, with 5.9 bp commission and 3 bp drag per side. Exclude hourly funding boundaries at entry, inside the hold and at deadline. Retain missing entries and exits as execution uncertainty, and suspend the rule for the period after an unresolved exit. No exchange account or order calls. Replicate the chronology of the basket engine, adding the Binance feature completeness gate before proposal. The three basket accounts are separate experiments.

Require every period to have at least 30 settled baskets, ten distinct entry dates, positive base and +50%-cost stressed net, a positive calendar-day-block lower mean with tail 0.05/18, and no unresolved entries or exits. Compute win rates on complete baskets. Preserve all evidence and fail the gate if any required period is unavailable. No additional trials are authorized under this version.

</details>

<details>
<summary>Round 7 registration — conditional four-coin basket outcomes</summary>

Original file · [round7-protocol.md](crypto-trader-skills/research/new-strategies/round7-protocol.md)

Fit one policy to May 1–15, June 1–15 and July 1–15, 2026 UTC, using the existing Delta trade and mark archive. The training data were used in earlier project rounds. Fit once and save the classifier before fetching or scoring the following test blocks. August 1–15 and October 16–30 are the two 15-day chronological tests. November 23 through December 1 inclusive is a nine-day recent replication. The latter overlaps calendar dates in the separately registered four-READY study. August and October also overlap prior project research on some markets. The tests are out of this model's training sample. They are historical evidence, with no prospective account results.

Use four fixed candidate actions ordered as all long, all short, long BTC/ETH against short SOL/XRP, and the reverse. Every action uses three contracts per symbol. Staying flat is available. Outcome labels use the existing Delta basket engine and the 1% stop, 2% target, ten-minute deadline, 5.9 bp commission and 3 bp execution drag per side, 50% extra cost stress, hourly funding exclusion, directional planned risk and modeled margin. Start each evaluation block with $136.80, permit up to 5× and use at most 80% of available cash. Retain the $10 leg and $30 daily risk limits and no overlapping baskets. Candidate actions in a training slot are alternative labels for a single opportunity, never four independent observed trades.

#### Inputs and training

Decide at minute 05, 20 or 35 of each UTC hour. These fifteen-minute spacings leave complete ten-minute label horizons. Use 24 consecutive completed five-minute trade and mark bars for every symbol, ending immediately before the decision. Require each final trade bar's volume to be positive. Construct one of eight states from three binary features.

1. The median of the four 30-minute mark log returns is nonnegative.
2. The mean SOL/XRP 30-minute mark log return is at least the mean BTC/ETH return.
3. At least two final trade-to-mark log premiums differ by 8.9 bp or more in absolute value from their own median over the preceding 12 bars. For the median require seven active observations per coin. Return no state if history is insufficient.

For each training slot and action, test a stand-alone account at the fixed starting cash with zero previous realized loss. This estimates outcomes conditional on individual opportunity feasibility. Decisions in chronological test simulation use their own evolving cash, loss and exposure. Count failures of data, margin, entry evidence and exit evidence separately. Only wholly priced baskets supply labels. Measure base-net win (strictly positive) and gross less 1.5 times all transaction costs, divided by gross entry notional, converted to basis points. For each action compute its average pooled training-day win fraction and stressed basis points, giving equal weight to UTC days with labels. Within each state compute those daily means separately and give them equal weight. Shrink the state estimates toward the corresponding action's pooled mean with a prior weight of five days. Require 20 pooled label dates for that action and at least 30 labels on five dates across two training months in the state.

Keep actions with strictly positive shrunk stressed basis points. Among these choose the highest shrunk base-net win probability, breaking ties by stressed basis points and then by the fixed action order. If none qualifies, stay flat. There is one selected action or abstention per state. No threshold tuning, fallback to the best losing action, or re-fitting during testing.

#### Decision and evidence

Each full test block must independently have at least 30 settled baskets across ten entry dates, positive net and stressed net, a positive lower whole-UTC-day-bootstrap mean at one-sided 0.05/19, and no unresolved triggered entries or exits. The nine-day block cannot meet the ten-day gate and serves only as additional evidence. For settled test baskets also report Brier score for the preassigned win probabilities, compared with the fixed same-action pooled training prediction. Report an undefined score at zero closes. No entry or exit observation can feed the same decision's state, predicted probability or selection.

</details>

<details>
<summary>Round 9 · Post-release continuation in four Delta contracts</summary>

Original file · [round9-protocol.md](crypto-trader-skills/research/new-strategies/round9-protocol.md)

Registered December 3, 2026 before retrieving or inspecting event-window prices. One model, one decision per verified release, no fitted parameters. Previously researched historical periods overlap, so the chronological split tests repeatability on reused market history. No economic surprise data enter the rule.

#### Event clock and matched control

Use all actual US BLS CPI and Employment Situation press bulletins published January 1 through December 2, 2026 inclusive. Read each official embargo header, including the releases of December 2025 data. Convert the printed Eastern time with America/New_York. First period ends June 30 UTC. Second starts July 1 and ends December 2 inclusive. Do not replace missing events, select by liquidity, add another event publisher, or search alternative thresholds.

Each control is the same weekday and local time seven calendar days earlier. If that instant is another enrolled event, step back seven more days until clear. Other announcements may coincidentally occur on control dates. The first 5-minute mark impulse diagnostic uses the same four instrument weights on event and control dates. The return placebo copies the event's four sides onto its control date, regardless of control-day signal. This is a retrospective paired comparator.

#### Signal and modeled execution

Use exactly the first completed post-release 5-minute TRADE and MARK candle for each of BTCUSD, ETHUSD, SOLUSD and XRPUSD. Require all eight valid observations and positive trade volume on every leg. Compute signed basis-point returns from each bar's open to its close. Require a majority of at least three marks in one direction with same-direction trade returns on those same three instruments. Set all four legs to that common direction. Require the median of the four absolute mark returns to meet 26.7 basis points, the pre-existing stressed turnover assumption. This hurdle measures motion already observed and gives no guarantee of a second impulse. The only decision is five minutes after the release. Entering at that boundary models zero reaction latency.

Independently evaluate affordability and payoff for each isolated event/control from identical illustrative $136.80 accounts, four contracts of different products with three contracts per product, maximum 5× leverage, 80% cash reserved for maximum margin, $10 planned risk per leg, $30 combined with same-day loss, and zero prior exposure or same-day loss. This estimates fixed-capital event opportunity rather than compounded account wealth. Use the established public basket engine, with the just-closed TRADE bar as turnover history. Use four positive-volume next traded candle opens and conservative bracket handling, 1% stops, 2% targets and a ten-minute deadline from entry. Permitted fees of 5.9 bp and assumed execution drag of 3 bp per side enter net, with both multiplied by 1.5 for stress. Actual order-book prices, size, funding, account and fills are unobserved. If an entry/exit is unobservable, report the basket as unresolved. Do not count partial legs as a basket. No hypothetical results from infeasible entries enter P&L.

For each period report total verified events, synchronized coverage, signal and execution funnel, and standalone event basket economics. Report paired control economics only when both accepted, and first-bar absolute mark motion on dates with all four valid mark prices on both sides (including dates with zero trade activity). Positive net and stressed net in each split, positive paired differences in each, and at least 10 settled pairs per split would constitute preliminary historical support. All other results are descriptive. No alternative threshold after disclosure.

</details>

<details>
<summary>Fee room at the same UTC minute on earlier days</summary>

Original file · [seasonal_room_protocol.md](crypto-trader-skills/research/new-strategies/seasonal_room_protocol.md)

Register before calculating seasonal values, selecting the clocks or evaluating their outcomes. BTCUSD, ETHUSD, SOLUSD and XRPUSD keep three contracts each. The calendar is the original 72 daily clocks at :05, :20 and :35 each UTC hour. Use 11–20 November 2026 exclusively to estimate a direction-free feasibility screen. Test exactly 22 November–1 December 2026, leaving 21 November unused. The ten later days do not contribute any fit or update, although this project has used both windows for other studies. This is a historical held-out test of the new rule. No threshold search or preferred hours.

At each training clock take contemporaneous Binance USD-M USDT perpetual opening prices and the last close in its ten-minute interval, using the registered four base-unit quantities. Require all ten one-minute candles and positive traded quote volume throughout for every coin. In each fully observed basket divide the sum of the absolute ten-minute price changes times quantities by the initial four-leg notional. This grants perfect direction in hindsight **only on earlier days**, so it measures historical potential movement, not a tradable direction. For each exact UTC clock offset, freeze the median of all ten original training days. No imputation. At that offset on every later day the screen passes only when this median strictly exceeds 26.7 basis points, the pre-existing stressed round-trip hurdle. This price-relative USDT measure is transferred to USD contracts without currency P&L attribution.

Use the registered residual_newdays.propose direction, without changing or relaxing its own guards, from official testnet five-minute trade/mark data. Use the seasonal screen as an extra admission condition. Compare ungated residual, gated residual, ungated always-long and gated always-long; also reverse the original residual at exactly the same gated clocks. Calculate separately how many later exchange mark endpoint ranges would cover 17.8 bp base and 26.7 bp stressed costs even with perfect four independent directions. Use actual open-to-open endpoint notionals for this diagnostic. Do not treat that hindsight ceiling as a proposed direction.

Use the existing lag_response.trial and r6_session_transport.model risk and settlement conventions per arm/venue, including positive preceding activity, minimum three contracts observed in entry and exit candles, 1% stop/2% target, ten-minute deadline, 5.9 bp fees plus 3 bp drag per side, 1.5× stressed costs, starting cash $136.80, 5× leverage ceiling, 80% margin ceiling and $10 per-leg/$30 daily loss limits. Keep chronological paths, drawdown, unresolved-exit suspension, and standalone diagnostics separate. All registered clocks avoid hour boundaries. Replay the native demo and public production markets. Both historical venues are models. Inspect missingness, net wins and losses, fees, drag and terminal P&L separately. No account access, orders or live rule changes.

</details>

<details>
<summary>Two additional tests of the seasonal fee-room screen</summary>

Original file · [seasonal_room_transfer_protocol.md](crypto-trader-skills/research/new-strategies/seasonal_room_transfer_protocol.md)

Freeze before any July or August seasonal outcome reads. Train on July 1–10 and test July 11–20, 2026 UTC. Train separately on August 1–10 and test August 11–20, 2026 UTC. All four date sets are disjoint, with no overlap with November. Use exactly the same direction-free room estimator, strict 26.7 bp hurdle, original testnet residual signal, 72 UTC slots, missingness, five policy arms, both venues and position accounting as the November registration. Monthly checksum-verified official Binance USD-M 1m kline archives may supply the four training prices. Limit extraction strictly to the ten preceding training dates. Use testnet five-minute feature bars only through the completed bar before each later slot. Do not refit on July to change the August rule. Archive every later scheduled result, including no signals.

Report clock-level feasible and actual modeled outcomes, daily numerator/denominator for both venues, controls and incremental net from the screen. Report the economic difference between gated and ungated on the same offered schedule with abstention at zero solely when the original and alternative outcomes are identified. Point out any unresolved entered trade. Pair long and reverse to gated residual observed settlements at identical timestamps. No account activity, changes to signal or aggregate backtest qualification. The transfer dates were used by other project studies and are held out only from this fixed strategy and its respective earlier training days.

</details>

<details>
<summary>Cross-sectional recovery after a common four-coin shock</summary>

Original file · [shock_recovery_protocol.md](crypto-trader-skills/research/new-strategies/shock_recovery_protocol.md)

Register before computing this candidate's signals or outcomes. The verified workbook ledger's 209 long legs lost money after fees, while simply combining two catalogue winners or extrapolating relative returns also failed to transfer. Here the hypothesis is that an abrupt common move temporarily masks differences in demand, and that the strongest and weakest subsequent closes continue diverging. The previous residual rule extrapolates autoregression of relative returns, the buyer-support rule goes uniformly long on improving aggressive turnover, and the peer-dip rule quotes a passive relative bid. This rule uses neither direction of individual 15-minute returns as the trade side nor flow, limit placement, a fitted coefficient, or a prior strategy's entry list. Compare solely against the project catalogue and studied mechanisms; global uniqueness is unknown.

Universe BTCUSD, ETHUSD, SOLUSD and XRPUSD, three contracts each. On each :05, :20 and :35 UTC clock on 11–20 November and 22 November–1 December 2026, use the same Delta India testnet mark inputs for both pricing venues. These two disjoint blocks have previously been used by other studies. First require a common directional shock in the fifteen minutes [t−21m,t−6m): all four open-to-close percentage returns must share the same nonzero sign and their median absolute move must exceed the existing 17.8 bp round-trip cost hurdle. Then inspect the five minutes [t−6m,t−1m). For each instrument compute its recovery-bar close location in the full observed high–low range, (last close − lowest low)/(highest high − lowest low). Require a nonzero range, at least two closes strictly above the midrange and two strictly below, with all input minutes present. Long the upper two and short the lower two regardless of prior shock sign. The signed ranking tests differences in response after the shock; there are no fitted weights, extra clocks or signal substitutions. Final input bar ends at least one minute before decision.

At every qualified clock compute identical four-leg costed ten-minute mark endpoint diagnostics on testnet and production. Use public candles only. For simulation use prior active trade minute, original cohort planner, three contracts of each, $136.80 per period, maximum 5× and 80% combined margin, $10 fee-inclusive per-leg planned loss and $30 IST-day risk limitation. Require at least three observed contracts during the selected entry and exit minutes, stop at 1%, take profit at 2% with the registered mark-triggered next-minute trade policy, or exact ten-minute deadline. Charge 5.9 bp commission and 3 bp added drag on each side, then stress at 1.5×. Compare retained planned directions with all-long and exact reversal on the same admitted clocks; report jointly observed denominators and missing exits. Reset-account independent diagnostics and one sequential account per venue/block; suspend on unknown entry exposure, report drawdown on known closes and leave terminal P&L unknown thereafter. To test whether the shock condition contributed, report all ten-minute TESTNET mark endpoints of otherwise eligible close-location orientations without a qualifying shock as an additional descriptive same-period comparison, separately for each block. Prices and depth at the exact opening instant are not observable. No orders.

</details>

<details>
<summary>Prior U.S. Treasury note auction demand at the next New York equity open</summary>

Original file · [treasury_demand_protocol.md](crypto-trader-skills/research/new-strategies/treasury_demand_protocol.md)

Freeze before reading any matched cryptocurrency prices. Use all NYSE cash opens in July and November 2026, two complete calendar months where earlier, unrelated research found at least some four-coin baskets within the account budget. There is no claim that these market dates are pristine. Screen every scheduled open even without a preceding eligible auction.

1. Source Treasury's public auction index and TreasuryDirect's dated competitive results files. Eligible U.S. securities are conventional fixed-rate nominal notes having original term 2, 3, 5, 7 or 10 years. Include reopenings and compare with the immediately previous competitive auction of the same original tenor, including reopenings. Exclude bills, bonds, FRNs, TIPS, buybacks and noncompetitive-only releases. Pull March through November 2026 for predecessors. Verify CUSIP, auction date, competitive close time and available original result fields. Identify later revisions or differences with index fields, document contemporary-publication limitations, and classify an unverified original as unknown.
2. For each eligible auction compare its published bid-to-cover ratio and indirect bidders' share of allocated competitive bids against the preceding same-tenor auction. Share equals indirect accepted divided by the sum of accepted primary dealer, direct and indirect bids. Using decimal field values, if both indicators strictly increase, predict long. If both strictly decrease, predict short. Mixed or tied differences abstain. Greater participation is hypothesized to favor subsequent crypto risk appetite; the competing flight-to-quality interpretation is tested by reversing the same calls. Do not infer the identity or inventory of indirect bidders.
3. Enter once at exactly 09:30 America/New_York on the first NYSE session strictly after the auction date, never again for that auction. Include weekend/NYSE-holiday displacement, DST, and early-close dates with a normal open. For several eligible auctions mapping to one open, require all auction directions established, nonzero and identical; otherwise abstain (unknown if any missing). Opens with no such auction abstain. Count distinct auctions by CUSIP and auction date. Accept only a dated Treasury press-result file associated with the earlier auction day; the auction closing time documents the bidding deadline, not an exact release or download timestamp. This is a retrospective overnight availability assumption; do not represent the document as an observed contemporary receipt.
4. Apply one common direction to BTCUSD, ETHUSD, SOLUSD and XRPUSD. Three contracts each. Reuse unmodified calendar_impulse.evaluate in both Delta India testnet and public production with previous active minute, actual three-contract entry-minute volume, 1% stop, 2% target, ten-minute timeout, $136.80 starting cash per month, maximum 5× leverage and 80% aggregate margin. Per-trade risk $10 and daily $30. Model fees 5.9 bp and execution drag 3 bp each side, stress 1.5× both. Timed exits do not span a UTC hour. Keep independent stand-alone same-clock all-long and reverse controls, cumulative account, missing or ambiguous exits and suspension, and separately labelled non-executable mark-only comparisons.
5. Require positive base and stress and better than both matched controls in both periods and both venues, with at least five complete baskets across three different dates per period per venue. Unknown exits remain unknown and can preclude qualification. No new threshold or substitute date following results. Save dated sources, comparable auction fields and per-open decisions, source SHA-256 and compact Delta paths. No account access or orders.

[U.S. Treasury auction releases](https://www.treasurydirect.gov/auctions/announcements-data-results/announcement-results-press-releases/auction-results/) · [Fiscal Data auction index](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/treasury-securities-auctions-data-updated/) · [NYSE holidays and session times](https://www.nyse.com/trade/hours-calendars)

</details>

<details>
<summary>Follow the same basket directions only after two paid moves</summary>

Original file · [trend_room_protocol.md](crypto-trader-skills/research/new-strategies/trend_room_protocol.md)

Freeze before viewing this signal's cross-tab or returns. The first two archived R6 periods cover July 16–30 and August 16–30, 2026 UTC. Both have previously been used for other studies. Use every hourly :05, :20, :35 decision, 1,080 per block. The motivating trade1.xlsx ledger had 31 exact BTC/ETH/SOL/XRP baskets, of which only seven actually won and at most 16 could have won when choosing separate perfect hindsight directions at the original observed endpoints. This is not a forecast or a win-rate target.

Build one common roster using only public production traded candles. At t require every coin to have all five consecutive five-minute candles with opening stamps t−30m, −25m, −20m, −15m, −10m, each with at least three traded contracts. Take closes of the first, third and fifth bars. These are the two adjacent non-overlapping ten-minute changes ending t−15m and t−5m; the last input closes five minutes before entry. Every one of the four first changes must have a strictly nonzero sign. Use the first change's per-coin signs as the prior prediction of each subsequent move. At each of these two earlier intervals require sum(direction × quantity × price change) strictly above the contemporaneous basket's full modeled round-trip charges of 0.00089 × sum(quantity × sum of both endpoint prices). Require the same strict per-coin signs in the second interval as the first. Do not require all coins to move in the same direction as one another. If all gates clear, trade the established signs for the next ten minutes. Ties abstain. Report disjoint counts for missing or insufficient-volume lookback, flat/changed direction, first interval below cost, second interval below cost, and signal, in that order with flat/changed signs checked before the cost thresholds. The prior six-interval volatility study summed absolute changes across six intervals irrespective of persistence; it did not require the first sign vector to earn its costs in the second and remain identical.

Replay those same signals on native testnet and Delta public production separately using their archived venue ticks, contract multipliers and original three-contract risk planner. For each venue/block retain independent portfolios for candidate, reversed, and all-long; also pair control P&L only on common settled clocks. Start each at $136.80, 80% margin budget, 5× leverage maximum, $10 per-leg reserve, $30 maximum daily loss. Apply the unchanged R6 five-minute market model: 24 closed bars for planning, positive traded entry, 1% protection, 2% target, ten-minute deadline, adverse-first candle model, funding-boundary avoidance and suspension following unknown admitted exit. Report zero processed fills separately from unknown terminal P&L. Separately enumerate three-contract standalone candidate, long and reversed directions at each signal under the same fixed starting cash and zero prior exposure, to isolate chronology. No actual quotes or award of realized demo trades. Stress multiplies commission (5.9 bp per side) and drag (3 bp per side) by 1.5.

Use the registered funding clock, timing and admission intact. Report known gross, fees, drag, net, stressed net, wins, drawdown, market coverage and unresolved outcomes by venue and period. Favorable evidence would require both independent calendar blocks to have positive after-cost and stressed candidate portfolios on both venues, each with at least 30 fully observed four-leg settlements on ten trading days, plus a positive advantage over both matched controls. Any failure leaves the rule unqualified. No threshold or delay is changed after seeing outcomes. No orders.

</details>

<details>
<summary>Volatility needed to pay for a ten-minute basket</summary>

Original file · [vol_budget_protocol.md](crypto-trader-skills/research/new-strategies/vol_budget_protocol.md)

Freeze this gate before generating its outcomes. Use every UTC decision at minutes 05, 20 and 35 in both full July and August 2026 periods already archived in the public Delta India production perpetual five-minute candle pack. These calendar cohorts were previously used for unrelated studies. This test reuses market history, including periods known to the campaign. It is an opportunity-screening study.

Keep three contracts in each of BTC, ETH, SOL and XRP. Use the production contract multipliers. At decision t read 13 five-minute **opening** prices from t−65 minutes through t−5 minutes inclusive for each leg. Require all 13 consecutive completed candles per leg and volume of at least three contracts per candle. Form six consecutive ten-minute intervals using the first, third, fifth through thirteenth opening prices. For each interval sum the absolute price move times the fixed underlying units across four legs. Compute the combined fee and execution budget using both endpoint notionals at 5.9 bp fee plus 3 bp execution allowance on each side. Admit the clock only when the sums of preceding absolute movements exceed the sums of preceding costs across the six intervals. A tie is ineligible. This compares dollars to dollars and fixes the threshold at break-even without fitting a percentile or using the next candle.

For the future outcome use traded five-minute opens at t and t+10 minutes for all four legs. Require at least three total contracts traded in both source candles on each leg; this is a retrospective observability requirement, never part of the pre-entry gate. Keep unpriceable clocks in the coverage. All three decision minutes avoid touching or crossing a funding hour and outcomes do not overlap. Do not use future highs or lows. The independent-four-direction ceiling is the sum of absolute endpoint dollar moves minus two-sided costs. It allows the best direction on each leg after seeing the endpoint. A common-direction ceiling uses the absolute value of the joint signed dollar move. As a simple causal check, buy or sell each leg in the direction of its latest completed ten-minute move; if any leg is flat the control abstains. Also report always-long on matched endpoints.

Calculate the selected and rejected cohorts separately for July and August, and report unknown-history clocks, after-cost wins / observable clocks, stress wins at 1.5 times combined costs, mean net room, per-day paired win-fraction differences, share of all positive ceilings retained, and causal-control results. Preserve source digests and verify the calculations using a second implementation that explicitly enumerates the 16 hindsight directions. Distinguish hypothetical traded opens from fills and the true ability to enter, exit or hold within limits. The single purpose is to rank conditions for later directional research; no thresholds, directions or account settings are promoted from these observations.

</details>

<details>
<summary>Prospective volatility gate on native testnet bid and ask</summary>

Original file · [vol_forward_protocol.md](crypto-trader-skills/research/new-strategies/vol_forward_protocol.md)

Register at 04:38 UTC on 3 December 2026, before the first included clock. Fixed enrollment is the last 129 of the previously registered 132 unconditional quote-control clocks: :05, :20 and :35 UTC from December 3 05:05 through December 4 23:35 inclusive. Omit the three previously elapsed 04:xx clocks permanently. Keep missing clocks, do not backfill prices from candles or a later capture, and use no new collector or account order.

Use the unchanged paper quantities BTC 0.003, ETH 0.03, SOL 3 and XRP 3. Source features must come from the original on-time native testnet residual decision's four traded series, even if its own signal abstained. Validate the registered URL, symbol, request and response chronology, original decision status and receipt checksum. Require precisely the 13 consecutive five-minute bars opening t−65m through t−5m, all completed by t, each reporting at least three contracts. Do not replace an inactive trade candle with a mark. Use the first, third, fifth through thirteenth opening prices to build six successive ten-minute changes. Select when sum of absolute dollar moves exceeds 0.00089 times sum of the two endpoint notionals over all legs and intervals; equality declines. On valid inputs, record the four signs of the latest ten-minute change (any flat leg makes only that causal direction rule abstain). This is the exact July/August volume-gate calculation, now from returned native testnet candles.

For the joined result require the full original decision to finish strictly before the earliest of the four actual recorded entry book request times. If any request time is absent or receipts do not justify that ordering, preserve the separate source-gate diagnostic and mark joined admission unknown. Require the same verified unconditional entry and exit phase identities and freshness/depth rules as the registered control: t+30s / t+630s due, same four symbols, crossed executable sides, at least three displayed contracts, three-second phase deadline. Require both phases eligible for an economic observation. Missing/invalid quotes do not change a source decline into a selection. A stored published snapshot cannot include receipts after its as-of cutoff or future decision windows.

For each joined selected and declined group report the best hindsight net among all sixteen direction combinations that pass the existing per-clock risk projection (each leg three contracts, illustrative cash $136.80, 5×, maximum 80% margin, $10 planned risk per leg and $30 daily with zero prior exposure in the standalone comparison). At base costs maximize net, and at 1.5× costs independently maximize stressed net. A causal control follows each last ten-minute move and another is always long; charge 5.9 bp fees plus 3 bp extra execution drag per side, in addition to crossed bid and ask. Report each direction's risk veto, unknown quotes, observed denominator, base/stress net and wins separately. No timestamp outside enrollment contributes to these statistics. These are cross-sectional fixed-endpoint observations and incorporate neither intervening bracket fills nor sequential account outcomes. Zero observed outcomes imply undefined net and win rate. No inference that the profitability of an oracle can be achieved by a trader. Public result publications validate all elapsed clocks and change only when source evidence advances.

</details>

<details>
<summary>Pre-entry volatility directions on the first eligible native four-coin book</summary>

Original file · [vol_queue_protocol.md](crypto-trader-skills/research/new-strategies/vol_queue_protocol.md)

At 06:05 UTC the original volatility measurement identified all-short in advance and the separately queued, modeled basket later favored that direction. The combination was noticed after seeing its price outcome. Label that clock discovery only. The older 05:35 source was incomplete. Preserve both original studies and never insert a result into the original fixed-time REST group.

Freeze three confirmation decisions on December 3, 2026 at 06:20, 06:35 and 07:05 UTC. Use the unmodified vol_forward registration and its four last-ten-minute signs from original testnet candles. Record the actual immutable decision receipt from its original recorder before queue opening. At the fixed slot +12 seconds attempt one read; an incomplete, unfinished or unavailable receipt abstains. Bind the raw payload to its SHA and observer registration. Verify that the entire original observation and this local read completed strictly before slot +30 under the causal upper UTC clock offset; the feed's first later correction may not promote the observation. For the 06:05 discovery only, local read-before-entry was not witnessed; report receipt-finished time and do not assert a prospective order.

Select the first four eligible native books on the predeclared UTC grid +30 through +40 irrespective of direction or future availability. At +1 second after that decision attempt once, cross executable spread and exit at exactly 600 seconds. Record the source veto and quote status separately. On a selected, witnessed direction require 3 contracts each, 5x and 80% of $136.80, $10/leg and $30 planned risk, existing quote checks and conditional 5.9+3 bp expenses per side, 1.5x stress. Compare same-clock all-long and mirror, preserving risk vetoes, missing prices and unknown trade endpoints. Use no mark substitution or alternative clock. Source-unknown, not-selected or candidate without all four signs abstains. Unobserved exits are not break-even. These three daytime tests share a market day; a profitable public endpoint cannot establish a private fill or the bracket path.

06:20 uses the already-running native recorder. The other two slots use separate finite recordings of identical duration and transport on scratch. No private endpoint, no order, no change to the original R6 pilot or its clock or risk rules. Halt collectors at the owner's 15% quota reserve and retain incomplete data. Positive findings require other dates and exchange fills before any qualification.

</details>

## Implementation aur evidence index

Neeche har tracked public research file ki entry hai. Ek hi strategy ke source rule, script, tests aur results ko filename se milaya ja sakta hai. Badi raw files, private account journals aur credentials local rehte hain.

<details>
<summary>Implementation and verification (320 files)</summary>

- [absorption.py](crypto-trader-skills/research/new-strategies/absorption.py)
- [abstention_books.py](crypto-trader-skills/research/new-strategies/abstention_books.py)
- [abstention_checks.py](crypto-trader-skills/research/new-strategies/abstention_checks.py)
- [abstention_verified.py](crypto-trader-skills/research/new-strategies/abstention_verified.py)
- [account_edge_books.py](crypto-trader-skills/research/new-strategies/account_edge_books.py)
- [account_edge_forward.py](crypto-trader-skills/research/new-strategies/account_edge_forward.py)
- [account_edge_forward_check.py](crypto-trader-skills/research/new-strategies/account_edge_forward_check.py)
- [account_edge_replay.py](crypto-trader-skills/research/new-strategies/account_edge_replay.py)
- [account_edge_signal.py](crypto-trader-skills/research/new-strategies/account_edge_signal.py)
- [account_edge_verify.py](crypto-trader-skills/research/new-strategies/account_edge_verify.py)
- [account_preflight.py](crypto-trader-skills/research/new-strategies/account_preflight.py)
- [aligned_books.py](crypto-trader-skills/research/new-strategies/aligned_books.py)
- [aligned_books_capture.py](crypto-trader-skills/research/new-strategies/aligned_books_capture.py)
- [aligned_books_checks.py](crypto-trader-skills/research/new-strategies/aligned_books_checks.py)
- [aligned_pair.py](crypto-trader-skills/research/new-strategies/aligned_pair.py)
- [aligned_pair_capture.py](crypto-trader-skills/research/new-strategies/aligned_pair_capture.py)
- [aligned_pair_checks.py](crypto-trader-skills/research/new-strategies/aligned_pair_checks.py)
- [alt_anchor.py](crypto-trader-skills/research/new-strategies/alt_anchor.py)
- [alt_anchor_capture.py](crypto-trader-skills/research/new-strategies/alt_anchor_capture.py)
- [alt_anchor_verify.py](crypto-trader-skills/research/new-strategies/alt_anchor_verify.py)
- [alt_public.py](crypto-trader-skills/research/new-strategies/alt_public.py)
- [alt_public_capture.py](crypto-trader-skills/research/new-strategies/alt_public_capture.py)
- [alt_public_verify.py](crypto-trader-skills/research/new-strategies/alt_public_verify.py)
- [basis_rules.py](crypto-trader-skills/research/new-strategies/basis_rules.py)
- [basket_forward.py](crypto-trader-skills/research/new-strategies/basket_forward.py)
- [basket_lock.py](crypto-trader-skills/research/new-strategies/basket_lock.py)
- [basket_lock_checks.py](crypto-trader-skills/research/new-strategies/basket_lock_checks.py)
- [basket_replay.py](crypto-trader-skills/research/new-strategies/basket_replay.py)
- [basket_rules.py](crypto-trader-skills/research/new-strategies/basket_rules.py)
- [book_clock_room.py](crypto-trader-skills/research/new-strategies/book_clock_room.py)
- [book_clock_room_checks.py](crypto-trader-skills/research/new-strategies/book_clock_room_checks.py)
- [book_inputs.py](crypto-trader-skills/research/new-strategies/book_inputs.py)
- [book_replay.py](crypto-trader-skills/research/new-strategies/book_replay.py)
- [book_transport_audit.py](crypto-trader-skills/research/new-strategies/book_transport_audit.py)
- [book_transport_checks.py](crypto-trader-skills/research/new-strategies/book_transport_checks.py)
- [book_transport_extension.py](crypto-trader-skills/research/new-strategies/book_transport_extension.py)
- [book_wait.py](crypto-trader-skills/research/new-strategies/book_wait.py)
- [book_wait_checks.py](crypto-trader-skills/research/new-strategies/book_wait_checks.py)
- [breadth_gap.py](crypto-trader-skills/research/new-strategies/breadth_gap.py)
- [breadth_gap_checks.py](crypto-trader-skills/research/new-strategies/breadth_gap_checks.py)
- [breadth_transfer.py](crypto-trader-skills/research/new-strategies/breadth_transfer.py)
- [breadth_transfer_checks.py](crypto-trader-skills/research/new-strategies/breadth_transfer_checks.py)
- [btc_print.py](crypto-trader-skills/research/new-strategies/btc_print.py)
- [btc_print_capture.py](crypto-trader-skills/research/new-strategies/btc_print_capture.py)
- [btc_print_check_replay.py](crypto-trader-skills/research/new-strategies/btc_print_check_replay.py)
- [btc_print_checks.py](crypto-trader-skills/research/new-strategies/btc_print_checks.py)
- [buyer_support.py](crypto-trader-skills/research/new-strategies/buyer_support.py)
- [buyer_support_checks.py](crypto-trader-skills/research/new-strategies/buyer_support_checks.py)
- [buyer_support_coverage.py](crypto-trader-skills/research/new-strategies/buyer_support_coverage.py)
- [calendar_cash.py](crypto-trader-skills/research/new-strategies/calendar_cash.py)
- [calendar_cash_checks.py](crypto-trader-skills/research/new-strategies/calendar_cash_checks.py)
- [calendar_impulse.py](crypto-trader-skills/research/new-strategies/calendar_impulse.py)
- [calendar_impulse_capture.py](crypto-trader-skills/research/new-strategies/calendar_impulse_capture.py)
- [calendar_impulse_verify.py](crypto-trader-skills/research/new-strategies/calendar_impulse_verify.py)
- [carry_window.py](crypto-trader-skills/research/new-strategies/carry_window.py)
- [carry_window_verify.py](crypto-trader-skills/research/new-strategies/carry_window_verify.py)
- [catalog_blend.py](crypto-trader-skills/research/new-strategies/catalog_blend.py)
- [catalog_blend_evidence.py](crypto-trader-skills/research/new-strategies/catalog_blend_evidence.py)
- [catalog_blend_verify.py](crypto-trader-skills/research/new-strategies/catalog_blend_verify.py)
- [catalogue_pair_check.py](crypto-trader-skills/research/new-strategies/catalogue_pair_check.py)
- [catalogue_uncertainty.py](crypto-trader-skills/research/new-strategies/catalogue_uncertainty.py)
- [collect.py](crypto-trader-skills/research/new-strategies/collect.py)
- [compression.py](crypto-trader-skills/research/new-strategies/compression.py)
- [coverage_bottleneck.py](crypto-trader-skills/research/new-strategies/coverage_bottleneck.py)
- [coverage_bottleneck_checks.py](crypto-trader-skills/research/new-strategies/coverage_bottleneck_checks.py)
- [crosscoin.py](crypto-trader-skills/research/new-strategies/crosscoin.py)
- [crosslead_v2.py](crypto-trader-skills/research/new-strategies/crosslead_v2.py)
- [crosslead_v2_capture.py](crypto-trader-skills/research/new-strategies/crosslead_v2_capture.py)
- [crosslead_v2_forward.py](crypto-trader-skills/research/new-strategies/crosslead_v2_forward.py)
- [crosslead_v2_verify.py](crypto-trader-skills/research/new-strategies/crosslead_v2_verify.py)
- [crossvenue_diagnostic.py](crypto-trader-skills/research/new-strategies/crossvenue_diagnostic.py)
- [day_analogue.py](crypto-trader-skills/research/new-strategies/day_analogue.py)
- [day_analogue_checks.py](crypto-trader-skills/research/new-strategies/day_analogue_checks.py)
- [deadline_bracket_audit.py](crypto-trader-skills/research/new-strategies/deadline_bracket_audit.py)
- [deadline_sensitivity.py](crypto-trader-skills/research/new-strategies/deadline_sensitivity.py)
- [depth_replenishment.py](crypto-trader-skills/research/new-strategies/depth_replenishment.py)
- [depth_replenishment_0345_check.py](crypto-trader-skills/research/new-strategies/depth_replenishment_0345_check.py)
- [depth_replenishment_capture.mjs](crypto-trader-skills/research/new-strategies/depth_replenishment_capture.mjs)
- [depth_replenishment_checks.py](crypto-trader-skills/research/new-strategies/depth_replenishment_checks.py)
- [dollar_anchor.py](crypto-trader-skills/research/new-strategies/dollar_anchor.py)
- [dollar_anchor_checks.py](crypto-trader-skills/research/new-strategies/dollar_anchor_checks.py)
- [dual_usd.py](crypto-trader-skills/research/new-strategies/dual_usd.py)
- [dual_usd_capture.py](crypto-trader-skills/research/new-strategies/dual_usd_capture.py)
- [dual_usd_checks.py](crypto-trader-skills/research/new-strategies/dual_usd_checks.py)
- [event_clock.py](crypto-trader-skills/research/new-strategies/event_clock.py)
- [event_clock_checks.py](crypto-trader-skills/research/new-strategies/event_clock_checks.py)
- [event_clock_offset.py](crypto-trader-skills/research/new-strategies/event_clock_offset.py)
- [executable_book_rules.py](crypto-trader-skills/research/new-strategies/executable_book_rules.py)
- [executable_ceiling.py](crypto-trader-skills/research/new-strategies/executable_ceiling.py)
- [executable_ceiling_checks.py](crypto-trader-skills/research/new-strategies/executable_ceiling_checks.py)
- [executable_heartbeat.py](crypto-trader-skills/research/new-strategies/executable_heartbeat.py)
- [executable_heartbeat_checks.py](crypto-trader-skills/research/new-strategies/executable_heartbeat_checks.py)
- [external_fee_effect.py](crypto-trader-skills/research/new-strategies/external_fee_effect.py)
- [family_transfer.py](crypto-trader-skills/research/new-strategies/family_transfer.py)
- [family_transfer_books.py](crypto-trader-skills/research/new-strategies/family_transfer_books.py)
- [family_transfer_checks.py](crypto-trader-skills/research/new-strategies/family_transfer_checks.py)
- [family_transfer_exit_audit.py](crypto-trader-skills/research/new-strategies/family_transfer_exit_audit.py)
- [family_transfer_forward.py](crypto-trader-skills/research/new-strategies/family_transfer_forward.py)
- [family_transfer_forward_check.py](crypto-trader-skills/research/new-strategies/family_transfer_forward_check.py)
- [fee_sensitivity.py](crypto-trader-skills/research/new-strategies/fee_sensitivity.py)
- [fill_reference.py](crypto-trader-skills/research/new-strategies/fill_reference.py)
- [fill_reference_checks.py](crypto-trader-skills/research/new-strategies/fill_reference_checks.py)
- [forward-funnel.py](crypto-trader-skills/research/new-strategies/forward-funnel.py)
- [forward_scan.py](crypto-trader-skills/research/new-strategies/forward_scan.py)
- [frontier_predict.py](crypto-trader-skills/research/new-strategies/frontier_predict.py)
- [frontier_predict_checks.py](crypto-trader-skills/research/new-strategies/frontier_predict_checks.py)
- [funding_release.py](crypto-trader-skills/research/new-strategies/funding_release.py)
- [funding_release_checks.py](crypto-trader-skills/research/new-strategies/funding_release_checks.py)
- [holdout_calendar.py](crypto-trader-skills/research/new-strategies/holdout_calendar.py)
- [holdout_calendar_check.py](crypto-trader-skills/research/new-strategies/holdout_calendar_check.py)
- [holdout_calendar_inventory.py](crypto-trader-skills/research/new-strategies/holdout_calendar_inventory.py)
- [inflation_execution.py](crypto-trader-skills/research/new-strategies/inflation_execution.py)
- [inflation_execution_checks.py](crypto-trader-skills/research/new-strategies/inflation_execution_checks.py)
- [inflation_latency.py](crypto-trader-skills/research/new-strategies/inflation_latency.py)
- [inflation_latency_checks.py](crypto-trader-skills/research/new-strategies/inflation_latency_checks.py)
- [inflation_vintage.py](crypto-trader-skills/research/new-strategies/inflation_vintage.py)
- [ioc_live_checks.py](crypto-trader-skills/research/new-strategies/ioc_live_checks.py)
- [ioc_live_study.py](crypto-trader-skills/research/new-strategies/ioc_live_study.py)
- [ioc_margin.py](crypto-trader-skills/research/new-strategies/ioc_margin.py)
- [ioc_margin_checks.py](crypto-trader-skills/research/new-strategies/ioc_margin_checks.py)
- [ioc_margin_execute_checks.py](crypto-trader-skills/research/new-strategies/ioc_margin_execute_checks.py)
- [ioc_pilot.py](crypto-trader-skills/research/new-strategies/ioc_pilot.py)
- [ioc_pilot_broker.py](crypto-trader-skills/research/new-strategies/ioc_pilot_broker.py)
- [ioc_pilot_checks.py](crypto-trader-skills/research/new-strategies/ioc_pilot_checks.py)
- [jump_recovery.py](crypto-trader-skills/research/new-strategies/jump_recovery.py)
- [jump_recovery_checks.py](crypto-trader-skills/research/new-strategies/jump_recovery_checks.py)
- [jump_roster.py](crypto-trader-skills/research/new-strategies/jump_roster.py)
- [jump_roster_capture.py](crypto-trader-skills/research/new-strategies/jump_roster_capture.py)
- [jump_roster_checks.py](crypto-trader-skills/research/new-strategies/jump_roster_checks.py)
- [lag_direction.py](crypto-trader-skills/research/new-strategies/lag_direction.py)
- [lag_response.py](crypto-trader-skills/research/new-strategies/lag_response.py)
- [lag_response_check.py](crypto-trader-skills/research/new-strategies/lag_response_check.py)
- [ledger_hypothesis.py](crypto-trader-skills/research/new-strategies/ledger_hypothesis.py)
- [ledger_hypothesis_checks.py](crypto-trader-skills/research/new-strategies/ledger_hypothesis_checks.py)
- [ledger_polarity.py](crypto-trader-skills/research/new-strategies/ledger_polarity.py)
- [ledger_polarity_checks.py](crypto-trader-skills/research/new-strategies/ledger_polarity_checks.py)
- [ledger_polarity_transfer.py](crypto-trader-skills/research/new-strategies/ledger_polarity_transfer.py)
- [ledger_polarity_transfer_checks.py](crypto-trader-skills/research/new-strategies/ledger_polarity_transfer_checks.py)
- [liquidation_joint.py](crypto-trader-skills/research/new-strategies/liquidation_joint.py)
- [liquidation_joint_checks.py](crypto-trader-skills/research/new-strategies/liquidation_joint_checks.py)
- [liquidation_second.py](crypto-trader-skills/research/new-strategies/liquidation_second.py)
- [liquidation_second_check.py](crypto-trader-skills/research/new-strategies/liquidation_second_check.py)
- [liquidation_tape.mjs](crypto-trader-skills/research/new-strategies/liquidation_tape.mjs)
- [liquidation_tape_checks.mjs](crypto-trader-skills/research/new-strategies/liquidation_tape_checks.mjs)
- [live_review.py](crypto-trader-skills/research/new-strategies/live_review.py)
- [mark_book_window.py](crypto-trader-skills/research/new-strategies/mark_book_window.py)
- [mark_book_window_checks.py](crypto-trader-skills/research/new-strategies/mark_book_window_checks.py)
- [mark_lead.py](crypto-trader-skills/research/new-strategies/mark_lead.py)
- [marklead_liquidity.py](crypto-trader-skills/research/new-strategies/marklead_liquidity.py)
- [marklead_liquidity_checks.py](crypto-trader-skills/research/new-strategies/marklead_liquidity_checks.py)
- [microrep_checks.py](crypto-trader-skills/research/new-strategies/microrep_checks.py)
- [microrep_replay.py](crypto-trader-skills/research/new-strategies/microrep_replay.py)
- [move_budget.py](crypto-trader-skills/research/new-strategies/move_budget.py)
- [next_regime.py](crypto-trader-skills/research/new-strategies/next_regime.py)
- [next_regime_checks.py](crypto-trader-skills/research/new-strategies/next_regime_checks.py)
- [next_regime_markouts.py](crypto-trader-skills/research/new-strategies/next_regime_markouts.py)
- [observer_clock.py](crypto-trader-skills/research/new-strategies/observer_clock.py)
- [observer_clock_checks.py](crypto-trader-skills/research/new-strategies/observer_clock_checks.py)
- [offer_comparison.py](crypto-trader-skills/research/new-strategies/offer_comparison.py)
- [offer_comparison_checks.py](crypto-trader-skills/research/new-strategies/offer_comparison_checks.py)
- [option_census.py](crypto-trader-skills/research/new-strategies/option_census.py)
- [option_census_verify.py](crypto-trader-skills/research/new-strategies/option_census_verify.py)
- [option_delta_capture.py](crypto-trader-skills/research/new-strategies/option_delta_capture.py)
- [option_delta_gap_check.py](crypto-trader-skills/research/new-strategies/option_delta_gap_check.py)
- [option_delta_replay.py](crypto-trader-skills/research/new-strategies/option_delta_replay.py)
- [option_delta_verify.py](crypto-trader-skills/research/new-strategies/option_delta_verify.py)
- [option_external.py](crypto-trader-skills/research/new-strategies/option_external.py)
- [option_external_verify.py](crypto-trader-skills/research/new-strategies/option_external_verify.py)
- [option_flow.py](crypto-trader-skills/research/new-strategies/option_flow.py)
- [option_flow_checks.py](crypto-trader-skills/research/new-strategies/option_flow_checks.py)
- [option_impulse.py](crypto-trader-skills/research/new-strategies/option_impulse.py)
- [paired_direction_audit.py](crypto-trader-skills/research/new-strategies/paired_direction_audit.py)
- [passive_checks.py](crypto-trader-skills/research/new-strategies/passive_checks.py)
- [passive_diagnosis.py](crypto-trader-skills/research/new-strategies/passive_diagnosis.py)
- [passive_extension.py](crypto-trader-skills/research/new-strategies/passive_extension.py)
- [passive_forward.py](crypto-trader-skills/research/new-strategies/passive_forward.py)
- [passive_microtape.mjs](crypto-trader-skills/research/new-strategies/passive_microtape.mjs)
- [passive_preflight.py](crypto-trader-skills/research/new-strategies/passive_preflight.py)
- [passive_print_audit.py](crypto-trader-skills/research/new-strategies/passive_print_audit.py)
- [passive_quotes.py](crypto-trader-skills/research/new-strategies/passive_quotes.py)
- [passive_replay.py](crypto-trader-skills/research/new-strategies/passive_replay.py)
- [passive_room.py](crypto-trader-skills/research/new-strategies/passive_room.py)
- [passive_room_checks.py](crypto-trader-skills/research/new-strategies/passive_room_checks.py)
- [passive_terminal.py](crypto-trader-skills/research/new-strategies/passive_terminal.py)
- [passive_terminal_verify.py](crypto-trader-skills/research/new-strategies/passive_terminal_verify.py)
- [payoff_frontier.py](crypto-trader-skills/research/new-strategies/payoff_frontier.py)
- [peer_public.py](crypto-trader-skills/research/new-strategies/peer_public.py)
- [peer_public_capture.py](crypto-trader-skills/research/new-strategies/peer_public_capture.py)
- [peer_public_verify.py](crypto-trader-skills/research/new-strategies/peer_public_verify.py)
- [pilot_delta_broker.py](crypto-trader-skills/research/new-strategies/pilot_delta_broker.py)
- [pilot_delta_broker_checks.py](crypto-trader-skills/research/new-strategies/pilot_delta_broker_checks.py)
- [pilot_ioc_accounting_checks.py](crypto-trader-skills/research/new-strategies/pilot_ioc_accounting_checks.py)
- [pilot_lifecycle.py](crypto-trader-skills/research/new-strategies/pilot_lifecycle.py)
- [pilot_lifecycle_checks.py](crypto-trader-skills/research/new-strategies/pilot_lifecycle_checks.py)
- [pilot_margin.py](crypto-trader-skills/research/new-strategies/pilot_margin.py)
- [pilot_margin_checks.py](crypto-trader-skills/research/new-strategies/pilot_margin_checks.py)
- [pilot_settlement.py](crypto-trader-skills/research/new-strategies/pilot_settlement.py)
- [pilot_settlement_checks.py](crypto-trader-skills/research/new-strategies/pilot_settlement_checks.py)
- [pilot_supervisor.py](crypto-trader-skills/research/new-strategies/pilot_supervisor.py)
- [pilot_supervisor_checks.py](crypto-trader-skills/research/new-strategies/pilot_supervisor_checks.py)
- [position_pullback.py](crypto-trader-skills/research/new-strategies/position_pullback.py)
- [position_pullback_checks.py](crypto-trader-skills/research/new-strategies/position_pullback_checks.py)
- [positioning_5s.py](crypto-trader-skills/research/new-strategies/positioning_5s.py)
- [positioning_freshness.py](crypto-trader-skills/research/new-strategies/positioning_freshness.py)
- [positioning_minute.py](crypto-trader-skills/research/new-strategies/positioning_minute.py)
- [positioning_public.py](crypto-trader-skills/research/new-strategies/positioning_public.py)
- [positioning_public_register.py](crypto-trader-skills/research/new-strategies/positioning_public_register.py)
- [positioning_public_verify.py](crypto-trader-skills/research/new-strategies/positioning_public_verify.py)
- [positioning_session_handoff_check.py](crypto-trader-skills/research/new-strategies/positioning_session_handoff_check.py)
- [positioning_session_handoff_fixtures.py](crypto-trader-skills/research/new-strategies/positioning_session_handoff_fixtures.py)
- [positioning_session_observer.py](crypto-trader-skills/research/new-strategies/positioning_session_observer.py)
- [positioning_vol.py](crypto-trader-skills/research/new-strategies/positioning_vol.py)
- [positioning_vol_verify.py](crypto-trader-skills/research/new-strategies/positioning_vol_verify.py)
- [promotion_review_check.py](crypto-trader-skills/research/new-strategies/promotion_review_check.py)
- [public_window2_verify.py](crypto-trader-skills/research/new-strategies/public_window2_verify.py)
- [quote_opportunity.py](crypto-trader-skills/research/new-strategies/quote_opportunity.py)
- [quote_opportunity_checks.py](crypto-trader-skills/research/new-strategies/quote_opportunity_checks.py)
- [quote_path.py](crypto-trader-skills/research/new-strategies/quote_path.py)
- [quote_path_independent.py](crypto-trader-skills/research/new-strategies/quote_path_independent.py)
- [quote_path_tests.py](crypto-trader-skills/research/new-strategies/quote_path_tests.py)
- [quote_queue.py](crypto-trader-skills/research/new-strategies/quote_queue.py)
- [quote_queue_capture.py](crypto-trader-skills/research/new-strategies/quote_queue_capture.py)
- [quote_queue_checks.py](crypto-trader-skills/research/new-strategies/quote_queue_checks.py)
- [r6_clock_history.py](crypto-trader-skills/research/new-strategies/r6_clock_history.py)
- [r6_clock_history_checks.py](crypto-trader-skills/research/new-strategies/r6_clock_history_checks.py)
- [r6_cost_hurdle.py](crypto-trader-skills/research/new-strategies/r6_cost_hurdle.py)
- [r6_cost_hurdle_checks.py](crypto-trader-skills/research/new-strategies/r6_cost_hurdle_checks.py)
- [r6_exit_lock.py](crypto-trader-skills/research/new-strategies/r6_exit_lock.py)
- [r6_exit_lock_checks.py](crypto-trader-skills/research/new-strategies/r6_exit_lock_checks.py)
- [r6_exit_trace.py](crypto-trader-skills/research/new-strategies/r6_exit_trace.py)
- [r6_exit_trace_checks.py](crypto-trader-skills/research/new-strategies/r6_exit_trace_checks.py)
- [r6_first_offer.py](crypto-trader-skills/research/new-strategies/r6_first_offer.py)
- [r6_first_offer_checks.py](crypto-trader-skills/research/new-strategies/r6_first_offer_checks.py)
- [r6_quote_latency.py](crypto-trader-skills/research/new-strategies/r6_quote_latency.py)
- [r6_quote_schedule.py](crypto-trader-skills/research/new-strategies/r6_quote_schedule.py)
- [r6_quote_schedule_checks.py](crypto-trader-skills/research/new-strategies/r6_quote_schedule_checks.py)
- [r6_session_transport.py](crypto-trader-skills/research/new-strategies/r6_session_transport.py)
- [r6_session_transport_checks.py](crypto-trader-skills/research/new-strategies/r6_session_transport_checks.py)
- [r8_checks.py](crypto-trader-skills/research/new-strategies/r8_checks.py)
- [r8_old_archive.py](crypto-trader-skills/research/new-strategies/r8_old_archive.py)
- [r8_replay.py](crypto-trader-skills/research/new-strategies/r8_replay.py)
- [r8_successor.py](crypto-trader-skills/research/new-strategies/r8_successor.py)
- [r8_successor_checks.py](crypto-trader-skills/research/new-strategies/r8_successor_checks.py)
- [renewal_pattern.py](crypto-trader-skills/research/new-strategies/renewal_pattern.py)
- [renewal_pattern_checks.py](crypto-trader-skills/research/new-strategies/renewal_pattern_checks.py)
- [replay.py](crypto-trader-skills/research/new-strategies/replay.py)
- [repricing_forward_check.py](crypto-trader-skills/research/new-strategies/repricing_forward_check.py)
- [repricing_forward_tests.py](crypto-trader-skills/research/new-strategies/repricing_forward_tests.py)
- [repricing_public.py](crypto-trader-skills/research/new-strategies/repricing_public.py)
- [repricing_public_capture.py](crypto-trader-skills/research/new-strategies/repricing_public_capture.py)
- [repricing_public_check.py](crypto-trader-skills/research/new-strategies/repricing_public_check.py)
- [repricing_transfer.py](crypto-trader-skills/research/new-strategies/repricing_transfer.py)
- [repricing_transfer_capture.py](crypto-trader-skills/research/new-strategies/repricing_transfer_capture.py)
- [repricing_transfer_checks.py](crypto-trader-skills/research/new-strategies/repricing_transfer_checks.py)
- [residual_5s.py](crypto-trader-skills/research/new-strategies/residual_5s.py)
- [residual_ceiling.py](crypto-trader-skills/research/new-strategies/residual_ceiling.py)
- [residual_ceiling_checks.py](crypto-trader-skills/research/new-strategies/residual_ceiling_checks.py)
- [residual_forward.py](crypto-trader-skills/research/new-strategies/residual_forward.py)
- [residual_forward_checks.py](crypto-trader-skills/research/new-strategies/residual_forward_checks.py)
- [residual_forward_review.py](crypto-trader-skills/research/new-strategies/residual_forward_review.py)
- [residual_forward_review_checks.py](crypto-trader-skills/research/new-strategies/residual_forward_review_checks.py)
- [residual_gap_replay.py](crypto-trader-skills/research/new-strategies/residual_gap_replay.py)
- [residual_minute.py](crypto-trader-skills/research/new-strategies/residual_minute.py)
- [residual_minute_checks.py](crypto-trader-skills/research/new-strategies/residual_minute_checks.py)
- [residual_newdays.py](crypto-trader-skills/research/new-strategies/residual_newdays.py)
- [residual_newdays_sensitivity.py](crypto-trader-skills/research/new-strategies/residual_newdays_sensitivity.py)
- [residual_newdays_verify.py](crypto-trader-skills/research/new-strategies/residual_newdays_verify.py)
- [residual_replication.py](crypto-trader-skills/research/new-strategies/residual_replication.py)
- [resumed_forward_enrollment_checks.py](crypto-trader-skills/research/new-strategies/resumed_forward_enrollment_checks.py)
- [resumed_forward_quote_age.py](crypto-trader-skills/research/new-strategies/resumed_forward_quote_age.py)
- [reversal.py](crypto-trader-skills/research/new-strategies/reversal.py)
- [ridge_forecast.py](crypto-trader-skills/research/new-strategies/ridge_forecast.py)
- [ridge_forecast_checks.py](crypto-trader-skills/research/new-strategies/ridge_forecast_checks.py)
- [rotation_five.py](crypto-trader-skills/research/new-strategies/rotation_five.py)
- [rotation_five_checks.py](crypto-trader-skills/research/new-strategies/rotation_five_checks.py)
- [round10-availability.py](crypto-trader-skills/research/new-strategies/round10-availability.py)
- [round10proxy-markouts.py](crypto-trader-skills/research/new-strategies/round10proxy-markouts.py)
- [round10proxy.py](crypto-trader-skills/research/new-strategies/round10proxy.py)
- [round2.py](crypto-trader-skills/research/new-strategies/round2.py)
- [round2_forward.py](crypto-trader-skills/research/new-strategies/round2_forward.py)
- [round6_early_replay.py](crypto-trader-skills/research/new-strategies/round6_early_replay.py)
- [round6_enrollment.py](crypto-trader-skills/research/new-strategies/round6_enrollment.py)
- [round6_gate_audit.py](crypto-trader-skills/research/new-strategies/round6_gate_audit.py)
- [round6_inputs.py](crypto-trader-skills/research/new-strategies/round6_inputs.py)
- [round6_live.py](crypto-trader-skills/research/new-strategies/round6_live.py)
- [round6_live_calibrate.py](crypto-trader-skills/research/new-strategies/round6_live_calibrate.py)
- [round6_live_checks.py](crypto-trader-skills/research/new-strategies/round6_live_checks.py)
- [round6_live_labels.py](crypto-trader-skills/research/new-strategies/round6_live_labels.py)
- [round6_live_status.py](crypto-trader-skills/research/new-strategies/round6_live_status.py)
- [round6_markouts.py](crypto-trader-skills/research/new-strategies/round6_markouts.py)
- [round6_replay.py](crypto-trader-skills/research/new-strategies/round6_replay.py)
- [round6_rules.py](crypto-trader-skills/research/new-strategies/round6_rules.py)
- [round6_verify.py](crypto-trader-skills/research/new-strategies/round6_verify.py)
- [round7_model.py](crypto-trader-skills/research/new-strategies/round7_model.py)
- [round7_replay.py](crypto-trader-skills/research/new-strategies/round7_replay.py)
- [round7_verify.py](crypto-trader-skills/research/new-strategies/round7_verify.py)
- [round9_collect.py](crypto-trader-skills/research/new-strategies/round9_collect.py)
- [round9_replay.py](crypto-trader-skills/research/new-strategies/round9_replay.py)
- [round9_verify.py](crypto-trader-skills/research/new-strategies/round9_verify.py)
- [seasonal_room.py](crypto-trader-skills/research/new-strategies/seasonal_room.py)
- [seasonal_room_checks.py](crypto-trader-skills/research/new-strategies/seasonal_room_checks.py)
- [seasonal_room_transfer.py](crypto-trader-skills/research/new-strategies/seasonal_room_transfer.py)
- [shock_recovery.py](crypto-trader-skills/research/new-strategies/shock_recovery.py)
- [shock_recovery_verify.py](crypto-trader-skills/research/new-strategies/shock_recovery_verify.py)
- [stream_feasibility.py](crypto-trader-skills/research/new-strategies/stream_feasibility.py)
- [time_calibration.mjs](crypto-trader-skills/research/new-strategies/time_calibration.mjs)
- [time_calibration_verify.py](crypto-trader-skills/research/new-strategies/time_calibration_verify.py)
- [treasury_demand.py](crypto-trader-skills/research/new-strategies/treasury_demand.py)
- [treasury_demand_capture.py](crypto-trader-skills/research/new-strategies/treasury_demand_capture.py)
- [treasury_demand_checks.py](crypto-trader-skills/research/new-strategies/treasury_demand_checks.py)
- [trend_room.py](crypto-trader-skills/research/new-strategies/trend_room.py)
- [trend_room_checks.py](crypto-trader-skills/research/new-strategies/trend_room_checks.py)
- [update_strategy_record.py](crypto-trader-skills/research/new-strategies/update_strategy_record.py)
- [vol_budget.py](crypto-trader-skills/research/new-strategies/vol_budget.py)
- [vol_budget_check.py](crypto-trader-skills/research/new-strategies/vol_budget_check.py)
- [vol_forward.py](crypto-trader-skills/research/new-strategies/vol_forward.py)
- [vol_forward_checks.py](crypto-trader-skills/research/new-strategies/vol_forward_checks.py)
- [vol_queue.py](crypto-trader-skills/research/new-strategies/vol_queue.py)
- [vol_queue_witness.py](crypto-trader-skills/research/new-strategies/vol_queue_witness.py)
- [win_uncertainty.py](crypto-trader-skills/research/new-strategies/win_uncertainty.py)

</details>

<details>
<summary>Registered schedules, public observations and results (309 files)</summary>

- [.gitattributes](crypto-trader-skills/research/new-strategies/.gitattributes)
- [abstention_inputs.json.gz](crypto-trader-skills/research/new-strategies/abstention_inputs.json.gz)
- [abstention_registration.json](crypto-trader-skills/research/new-strategies/abstention_registration.json)
- [abstention_results.json](crypto-trader-skills/research/new-strategies/abstention_results.json)
- [account_edge_books.json](crypto-trader-skills/research/new-strategies/account_edge_books.json)
- [account_edge_evidence.json.gz](crypto-trader-skills/research/new-strategies/account_edge_evidence.json.gz)
- [account_edge_forward_evidence.json.gz](crypto-trader-skills/research/new-strategies/account_edge_forward_evidence.json.gz)
- [account_edge_forward_results.json](crypto-trader-skills/research/new-strategies/account_edge_forward_results.json)
- [account_edge_history.json](crypto-trader-skills/research/new-strategies/account_edge_history.json)
- [account_edge_registration.json](crypto-trader-skills/research/new-strategies/account_edge_registration.json)
- [admission_window3_checkpoint.json](crypto-trader-skills/research/new-strategies/admission_window3_checkpoint.json)
- [aligned_books_evidence.json.gz](crypto-trader-skills/research/new-strategies/aligned_books_evidence.json.gz)
- [aligned_books_results.json](crypto-trader-skills/research/new-strategies/aligned_books_results.json)
- [aligned_pair_evidence.json.gz](crypto-trader-skills/research/new-strategies/aligned_pair_evidence.json.gz)
- [aligned_pair_results.json](crypto-trader-skills/research/new-strategies/aligned_pair_results.json)
- [alt_anchor_inputs.json.gz](crypto-trader-skills/research/new-strategies/alt_anchor_inputs.json.gz)
- [alt_anchor_results.json](crypto-trader-skills/research/new-strategies/alt_anchor_results.json)
- [alt_public_inputs.json.gz](crypto-trader-skills/research/new-strategies/alt_public_inputs.json.gz)
- [alt_public_results.json](crypto-trader-skills/research/new-strategies/alt_public_results.json)
- [basket-discovery.json](crypto-trader-skills/research/new-strategies/basket-discovery.json)
- [basket-repeat.json](crypto-trader-skills/research/new-strategies/basket-repeat.json)
- [basket_lock_results.json](crypto-trader-skills/research/new-strategies/basket_lock_results.json)
- [book-forward-snapshot.json](crypto-trader-skills/research/new-strategies/book-forward-snapshot.json)
- [book-historical.json](crypto-trader-skills/research/new-strategies/book-historical.json)
- [book_clock_room_results.json](crypto-trader-skills/research/new-strategies/book_clock_room_results.json)
- [book_transport_results.json](crypto-trader-skills/research/new-strategies/book_transport_results.json)
- [book_wait_results.json](crypto-trader-skills/research/new-strategies/book_wait_results.json)
- [breadth_gap_results.json.gz](crypto-trader-skills/research/new-strategies/breadth_gap_results.json.gz)
- [breadth_transfer_inputs.json.gz](crypto-trader-skills/research/new-strategies/breadth_transfer_inputs.json.gz)
- [breadth_transfer_results.json.gz](crypto-trader-skills/research/new-strategies/breadth_transfer_results.json.gz)
- [btc_print_checks_results.json](crypto-trader-skills/research/new-strategies/btc_print_checks_results.json)
- [btc_print_flow.json.gz](crypto-trader-skills/research/new-strategies/btc_print_flow.json.gz)
- [btc_print_markets.json.gz](crypto-trader-skills/research/new-strategies/btc_print_markets.json.gz)
- [btc_print_results.json.gz](crypto-trader-skills/research/new-strategies/btc_print_results.json.gz)
- [buyer_support_checks_results.json](crypto-trader-skills/research/new-strategies/buyer_support_checks_results.json)
- [buyer_support_coverage_inputs.json.gz](crypto-trader-skills/research/new-strategies/buyer_support_coverage_inputs.json.gz)
- [buyer_support_coverage_results.json](crypto-trader-skills/research/new-strategies/buyer_support_coverage_results.json)
- [buyer_support_inputs.json.gz](crypto-trader-skills/research/new-strategies/buyer_support_inputs.json.gz)
- [buyer_support_results.json](crypto-trader-skills/research/new-strategies/buyer_support_results.json)
- [calendar_cash_checks_results.json](crypto-trader-skills/research/new-strategies/calendar_cash_checks_results.json)
- [calendar_cash_results.json](crypto-trader-skills/research/new-strategies/calendar_cash_results.json)
- [calendar_impulse_inputs.json.gz](crypto-trader-skills/research/new-strategies/calendar_impulse_inputs.json.gz)
- [calendar_impulse_results.json.gz](crypto-trader-skills/research/new-strategies/calendar_impulse_results.json.gz)
- [carry_window_evidence.json.gz](crypto-trader-skills/research/new-strategies/carry_window_evidence.json.gz)
- [carry_window_minutes.json.gz](crypto-trader-skills/research/new-strategies/carry_window_minutes.json.gz)
- [carry_window_results.json](crypto-trader-skills/research/new-strategies/carry_window_results.json)
- [carry_window_warmup.json.gz](crypto-trader-skills/research/new-strategies/carry_window_warmup.json.gz)
- [catalog_blend_books.json](crypto-trader-skills/research/new-strategies/catalog_blend_books.json)
- [catalog_blend_inputs.json.gz](crypto-trader-skills/research/new-strategies/catalog_blend_inputs.json.gz)
- [catalog_blend_results.json.gz](crypto-trader-skills/research/new-strategies/catalog_blend_results.json.gz)
- [catalogue_uncertainty_results.json](crypto-trader-skills/research/new-strategies/catalogue_uncertainty_results.json)
- [catalogue_uncertainty_workbook.json](crypto-trader-skills/research/new-strategies/catalogue_uncertainty_workbook.json)
- [coverage_bottleneck_results.json](crypto-trader-skills/research/new-strategies/coverage_bottleneck_results.json)
- [crosscoin.json](crypto-trader-skills/research/new-strategies/crosscoin.json)
- [crosslead_v2_evidence.json.gz](crypto-trader-skills/research/new-strategies/crosslead_v2_evidence.json.gz)
- [crosslead_v2_first_prediction.json](crypto-trader-skills/research/new-strategies/crosslead_v2_first_prediction.json)
- [crosslead_v2_forward_final.json](crypto-trader-skills/research/new-strategies/crosslead_v2_forward_final.json)
- [crosslead_v2_forward_registration.json](crypto-trader-skills/research/new-strategies/crosslead_v2_forward_registration.json)
- [crosslead_v2_manifest.json](crypto-trader-skills/research/new-strategies/crosslead_v2_manifest.json)
- [crosslead_v2_results.json](crypto-trader-skills/research/new-strategies/crosslead_v2_results.json)
- [crosslead_v2_second_prediction.json](crypto-trader-skills/research/new-strategies/crosslead_v2_second_prediction.json)
- [crossvenue-evidence.json](crypto-trader-skills/research/new-strategies/crossvenue-evidence.json)
- [day_analogue_results.json](crypto-trader-skills/research/new-strategies/day_analogue_results.json)
- [deadline-bracket-audit.json](crypto-trader-skills/research/new-strategies/deadline-bracket-audit.json)
- [deadline-sensitivity.json](crypto-trader-skills/research/new-strategies/deadline-sensitivity.json)
- [delta-basket-repeat.json.gz](crypto-trader-skills/research/new-strategies/delta-basket-repeat.json.gz)
- [delta-r3-extension.json.gz](crypto-trader-skills/research/new-strategies/delta-r3-extension.json.gz)
- [delta-round1.json.gz](crypto-trader-skills/research/new-strategies/delta-round1.json.gz)
- [delta-round2.json.gz](crypto-trader-skills/research/new-strategies/delta-round2.json.gz)
- [delta-round3.json.gz](crypto-trader-skills/research/new-strategies/delta-round3.json.gz)
- [depth_replenishment_0345_evidence.json.gz](crypto-trader-skills/research/new-strategies/depth_replenishment_0345_evidence.json.gz)
- [depth_replenishment_final_evidence.json](crypto-trader-skills/research/new-strategies/depth_replenishment_final_evidence.json)
- [depth_replenishment_final_results.json](crypto-trader-skills/research/new-strategies/depth_replenishment_final_results.json)
- [depth_replenishment_first.json](crypto-trader-skills/research/new-strategies/depth_replenishment_first.json)
- [dollar_anchor_inputs.json.gz](crypto-trader-skills/research/new-strategies/dollar_anchor_inputs.json.gz)
- [dollar_anchor_markets.json.gz](crypto-trader-skills/research/new-strategies/dollar_anchor_markets.json.gz)
- [dollar_anchor_results.json.gz](crypto-trader-skills/research/new-strategies/dollar_anchor_results.json.gz)
- [dual_usd_checks_results.json](crypto-trader-skills/research/new-strategies/dual_usd_checks_results.json)
- [dual_usd_inputs.json.gz](crypto-trader-skills/research/new-strategies/dual_usd_inputs.json.gz)
- [dual_usd_results.json](crypto-trader-skills/research/new-strategies/dual_usd_results.json)
- [dual_usd_spot.json.gz](crypto-trader-skills/research/new-strategies/dual_usd_spot.json.gz)
- [event_clock-final.json](crypto-trader-skills/research/new-strategies/event_clock-final.json)
- [event_clock-first.json](crypto-trader-skills/research/new-strategies/event_clock-first.json)
- [event_clock-offset.json](crypto-trader-skills/research/new-strategies/event_clock-offset.json)
- [event_clock-reserve.json](crypto-trader-skills/research/new-strategies/event_clock-reserve.json)
- [event_clock-times.json](crypto-trader-skills/research/new-strategies/event_clock-times.json)
- [executable_ceiling.json](crypto-trader-skills/research/new-strategies/executable_ceiling.json)
- [executable_heartbeat.json](crypto-trader-skills/research/new-strategies/executable_heartbeat.json)
- [external_fee_effect_summary.json](crypto-trader-skills/research/new-strategies/external_fee_effect_summary.json)
- [family_transfer_books.json](crypto-trader-skills/research/new-strategies/family_transfer_books.json)
- [family_transfer_evidence.json.gz](crypto-trader-skills/research/new-strategies/family_transfer_evidence.json.gz)
- [family_transfer_exit_audit.json](crypto-trader-skills/research/new-strategies/family_transfer_exit_audit.json)
- [family_transfer_forward_evidence.json.gz](crypto-trader-skills/research/new-strategies/family_transfer_forward_evidence.json.gz)
- [family_transfer_forward_registration.json](crypto-trader-skills/research/new-strategies/family_transfer_forward_registration.json)
- [family_transfer_forward_results.json](crypto-trader-skills/research/new-strategies/family_transfer_forward_results.json)
- [family_transfer_history.json](crypto-trader-skills/research/new-strategies/family_transfer_history.json)
- [family_transfer_sources.json](crypto-trader-skills/research/new-strategies/family_transfer_sources.json)
- [fee-sensitivity.json](crypto-trader-skills/research/new-strategies/fee-sensitivity.json)
- [fee-terms.json](crypto-trader-skills/research/new-strategies/fee-terms.json)
- [fill_reference_checks_results.json](crypto-trader-skills/research/new-strategies/fill_reference_checks_results.json)
- [fill_reference_results.json](crypto-trader-skills/research/new-strategies/fill_reference_results.json)
- [first-forward-window.json](crypto-trader-skills/research/new-strategies/first-forward-window.json)
- [forward-funnel-reserve.json](crypto-trader-skills/research/new-strategies/forward-funnel-reserve.json)
- [forward-funnel.json](crypto-trader-skills/research/new-strategies/forward-funnel.json)
- [frontier_predict_results.json](crypto-trader-skills/research/new-strategies/frontier_predict_results.json)
- [funding_release_inputs.json.gz](crypto-trader-skills/research/new-strategies/funding_release_inputs.json.gz)
- [funding_release_results.json](crypto-trader-skills/research/new-strategies/funding_release_results.json)
- [holdout_calendar_coverage.json.gz](crypto-trader-skills/research/new-strategies/holdout_calendar_coverage.json.gz)
- [holdout_calendar_inventory.json](crypto-trader-skills/research/new-strategies/holdout_calendar_inventory.json)
- [holdout_calendar_results.json](crypto-trader-skills/research/new-strategies/holdout_calendar_results.json)
- [inflation_execution_market.json.gz](crypto-trader-skills/research/new-strategies/inflation_execution_market.json.gz)
- [inflation_execution_results.json.gz](crypto-trader-skills/research/new-strategies/inflation_execution_results.json.gz)
- [inflation_latency_market.json.gz](crypto-trader-skills/research/new-strategies/inflation_latency_market.json.gz)
- [inflation_latency_results.json](crypto-trader-skills/research/new-strategies/inflation_latency_results.json)
- [inflation_vintage_events.json](crypto-trader-skills/research/new-strategies/inflation_vintage_events.json)
- [inflation_vintage_sources.json](crypto-trader-skills/research/new-strategies/inflation_vintage_sources.json)
- [jump_recovery_comparison.json.gz](crypto-trader-skills/research/new-strategies/jump_recovery_comparison.json.gz)
- [jump_recovery_delta.json.gz](crypto-trader-skills/research/new-strategies/jump_recovery_delta.json.gz)
- [jump_recovery_inputs.json.gz](crypto-trader-skills/research/new-strategies/jump_recovery_inputs.json.gz)
- [jump_recovery_results.json.gz](crypto-trader-skills/research/new-strategies/jump_recovery_results.json.gz)
- [jump_roster_delta.json.gz](crypto-trader-skills/research/new-strategies/jump_roster_delta.json.gz)
- [jump_roster_results.json.gz](crypto-trader-skills/research/new-strategies/jump_roster_results.json.gz)
- [jump_roster_signals.json.gz](crypto-trader-skills/research/new-strategies/jump_roster_signals.json.gz)
- [jump_roster_spot_nov11_20.json.gz](crypto-trader-skills/research/new-strategies/jump_roster_spot_nov11_20.json.gz)
- [jump_roster_spot_nov22_dec01.json.gz](crypto-trader-skills/research/new-strategies/jump_roster_spot_nov22_dec01.json.gz)
- [lag_direction_results.json](crypto-trader-skills/research/new-strategies/lag_direction_results.json)
- [lag_response_inputs.json.gz](crypto-trader-skills/research/new-strategies/lag_response_inputs.json.gz)
- [lag_response_results.json](crypto-trader-skills/research/new-strategies/lag_response_results.json)
- [ledger_hypothesis_market.json.gz](crypto-trader-skills/research/new-strategies/ledger_hypothesis_market.json.gz)
- [ledger_hypothesis_registration.json](crypto-trader-skills/research/new-strategies/ledger_hypothesis_registration.json)
- [ledger_hypothesis_results.json](crypto-trader-skills/research/new-strategies/ledger_hypothesis_results.json)
- [ledger_polarity_results.json](crypto-trader-skills/research/new-strategies/ledger_polarity_results.json)
- [ledger_polarity_transfer_results.json.gz](crypto-trader-skills/research/new-strategies/ledger_polarity_transfer_results.json.gz)
- [liquidation-first.json](crypto-trader-skills/research/new-strategies/liquidation-first.json)
- [liquidation_second.json](crypto-trader-skills/research/new-strategies/liquidation_second.json)
- [mark_book_window_1796276100_marks.json.gz](crypto-trader-skills/research/new-strategies/mark_book_window_1796276100_marks.json.gz)
- [mark_book_window_1796276100_results.json](crypto-trader-skills/research/new-strategies/mark_book_window_1796276100_results.json)
- [mark_book_window_1796277900_marks.json.gz](crypto-trader-skills/research/new-strategies/mark_book_window_1796277900_marks.json.gz)
- [mark_book_window_1796277900_results.json](crypto-trader-skills/research/new-strategies/mark_book_window_1796277900_results.json)
- [marklead_liquidity_inputs.json.gz](crypto-trader-skills/research/new-strategies/marklead_liquidity_inputs.json.gz)
- [marklead_liquidity_results.json](crypto-trader-skills/research/new-strategies/marklead_liquidity_results.json)
- [microrep_final.json](crypto-trader-skills/research/new-strategies/microrep_final.json)
- [microrep_first.json](crypto-trader-skills/research/new-strategies/microrep_first.json)
- [move-budget.json](crypto-trader-skills/research/new-strategies/move-budget.json)
- [next_regime_markouts.json](crypto-trader-skills/research/new-strategies/next_regime_markouts.json)
- [next_regime_results.json](crypto-trader-skills/research/new-strategies/next_regime_results.json)
- [observer_clock_results.json](crypto-trader-skills/research/new-strategies/observer_clock_results.json)
- [offer_comparison_checks_results.json](crypto-trader-skills/research/new-strategies/offer_comparison_checks_results.json)
- [offer_comparison_results.json](crypto-trader-skills/research/new-strategies/offer_comparison_results.json)
- [option_census_binance.json.gz](crypto-trader-skills/research/new-strategies/option_census_binance.json.gz)
- [option_census_dvol.json.gz](crypto-trader-skills/research/new-strategies/option_census_dvol.json.gz)
- [option_census_regimes.json](crypto-trader-skills/research/new-strategies/option_census_regimes.json)
- [option_census_signals.json](crypto-trader-skills/research/new-strategies/option_census_signals.json)
- [option_delta_evidence.json.gz](crypto-trader-skills/research/new-strategies/option_delta_evidence.json.gz)
- [option_delta_gap_receipts.json.gz](crypto-trader-skills/research/new-strategies/option_delta_gap_receipts.json.gz)
- [option_delta_raw.json.gz](crypto-trader-skills/research/new-strategies/option_delta_raw.json.gz)
- [option_delta_results.json](crypto-trader-skills/research/new-strategies/option_delta_results.json)
- [option_external_evidence.json.gz](crypto-trader-skills/research/new-strategies/option_external_evidence.json.gz)
- [option_external_results.json](crypto-trader-skills/research/new-strategies/option_external_results.json)
- [option_flow_delta.json.gz](crypto-trader-skills/research/new-strategies/option_flow_delta.json.gz)
- [option_flow_inputs.json.gz](crypto-trader-skills/research/new-strategies/option_flow_inputs.json.gz)
- [option_flow_results.json.gz](crypto-trader-skills/research/new-strategies/option_flow_results.json.gz)
- [option_impulse_evidence.json.gz](crypto-trader-skills/research/new-strategies/option_impulse_evidence.json.gz)
- [option_impulse_gap_check.json](crypto-trader-skills/research/new-strategies/option_impulse_gap_check.json)
- [option_impulse_results.json](crypto-trader-skills/research/new-strategies/option_impulse_results.json)
- [paired-direction-audit.json](crypto-trader-skills/research/new-strategies/paired-direction-audit.json)
- [passive-first-receipts.json](crypto-trader-skills/research/new-strategies/passive-first-receipts.json)
- [passive_extension.json](crypto-trader-skills/research/new-strategies/passive_extension.json)
- [passive_room_checks_results.json](crypto-trader-skills/research/new-strategies/passive_room_checks_results.json)
- [passive_room_inputs.json.gz](crypto-trader-skills/research/new-strategies/passive_room_inputs.json.gz)
- [passive_room_results.json](crypto-trader-skills/research/new-strategies/passive_room_results.json)
- [passive_terminal_results.json](crypto-trader-skills/research/new-strategies/passive_terminal_results.json)
- [payoff_frontier_results.json](crypto-trader-skills/research/new-strategies/payoff_frontier_results.json)
- [peer_public_inputs.json.gz](crypto-trader-skills/research/new-strategies/peer_public_inputs.json.gz)
- [peer_public_original_attribution.json](crypto-trader-skills/research/new-strategies/peer_public_original_attribution.json)
- [peer_public_results.json](crypto-trader-skills/research/new-strategies/peer_public_results.json)
- [position_pullback_features.json.gz](crypto-trader-skills/research/new-strategies/position_pullback_features.json.gz)
- [position_pullback_results.json.gz](crypto-trader-skills/research/new-strategies/position_pullback_results.json.gz)
- [positioning_5s_results.json](crypto-trader-skills/research/new-strategies/positioning_5s_results.json)
- [positioning_5s_tape.json.gz](crypto-trader-skills/research/new-strategies/positioning_5s_tape.json.gz)
- [positioning_freshness_results.json](crypto-trader-skills/research/new-strategies/positioning_freshness_results.json)
- [positioning_minute_results.json](crypto-trader-skills/research/new-strategies/positioning_minute_results.json)
- [positioning_minute_tape.json.gz](crypto-trader-skills/research/new-strategies/positioning_minute_tape.json.gz)
- [positioning_public_evidence.json.gz](crypto-trader-skills/research/new-strategies/positioning_public_evidence.json.gz)
- [positioning_public_registration.json](crypto-trader-skills/research/new-strategies/positioning_public_registration.json)
- [positioning_public_results.json](crypto-trader-skills/research/new-strategies/positioning_public_results.json)
- [positioning_session_london.json](crypto-trader-skills/research/new-strategies/positioning_session_london.json)
- [positioning_session_newyork.json](crypto-trader-skills/research/new-strategies/positioning_session_newyork.json)
- [positioning_vol_results.json.gz](crypto-trader-skills/research/new-strategies/positioning_vol_results.json.gz)
- [quote_opportunity_1796276100_results.json](crypto-trader-skills/research/new-strategies/quote_opportunity_1796276100_results.json)
- [quote_opportunity_1796277900_results.json](crypto-trader-skills/research/new-strategies/quote_opportunity_1796277900_results.json)
- [quote_path_independent_results.json](crypto-trader-skills/research/new-strategies/quote_path_independent_results.json)
- [quote_path_inputs.json.gz](crypto-trader-skills/research/new-strategies/quote_path_inputs.json.gz)
- [quote_path_results.json](crypto-trader-skills/research/new-strategies/quote_path_results.json)
- [quote_queue_1796276100_results.json](crypto-trader-skills/research/new-strategies/quote_queue_1796276100_results.json)
- [quote_queue_1796277900.json.gz](crypto-trader-skills/research/new-strategies/quote_queue_1796277900.json.gz)
- [quote_queue_1796277900_results.json](crypto-trader-skills/research/new-strategies/quote_queue_1796277900_results.json)
- [r6_clock_history_inputs.json.gz](crypto-trader-skills/research/new-strategies/r6_clock_history_inputs.json.gz)
- [r6_clock_history_results.json](crypto-trader-skills/research/new-strategies/r6_clock_history_results.json)
- [r6_cost_hurdle_results.json](crypto-trader-skills/research/new-strategies/r6_cost_hurdle_results.json)
- [r6_exit_lock_results.json.gz](crypto-trader-skills/research/new-strategies/r6_exit_lock_results.json.gz)
- [r6_exit_trace_archive.json](crypto-trader-skills/research/new-strategies/r6_exit_trace_archive.json)
- [r6_exit_trace_market.json.gz](crypto-trader-skills/research/new-strategies/r6_exit_trace_market.json.gz)
- [r6_exit_trace_results.json](crypto-trader-skills/research/new-strategies/r6_exit_trace_results.json)
- [r6_first_offer_results.json](crypto-trader-skills/research/new-strategies/r6_first_offer_results.json)
- [r6_quote_latency_results.json](crypto-trader-skills/research/new-strategies/r6_quote_latency_results.json)
- [r6_quote_schedule_results.json](crypto-trader-skills/research/new-strategies/r6_quote_schedule_results.json)
- [r6_session_transport_inputs.json.gz](crypto-trader-skills/research/new-strategies/r6_session_transport_inputs.json.gz)
- [r6_session_transport_results.json.gz](crypto-trader-skills/research/new-strategies/r6_session_transport_results.json.gz)
- [renewal_pattern_inputs.json.gz](crypto-trader-skills/research/new-strategies/renewal_pattern_inputs.json.gz)
- [renewal_pattern_results.json.gz](crypto-trader-skills/research/new-strategies/renewal_pattern_results.json.gz)
- [repricing_forward_inputs.json.gz](crypto-trader-skills/research/new-strategies/repricing_forward_inputs.json.gz)
- [repricing_forward_registration.json](crypto-trader-skills/research/new-strategies/repricing_forward_registration.json)
- [repricing_forward_results.json](crypto-trader-skills/research/new-strategies/repricing_forward_results.json)
- [repricing_public_candles.json.gz](crypto-trader-skills/research/new-strategies/repricing_public_candles.json.gz)
- [repricing_public_results.json.gz](crypto-trader-skills/research/new-strategies/repricing_public_results.json.gz)
- [repricing_transfer_minutes.json.gz](crypto-trader-skills/research/new-strategies/repricing_transfer_minutes.json.gz)
- [repricing_transfer_results.json](crypto-trader-skills/research/new-strategies/repricing_transfer_results.json)
- [residual_5s_inputs.json.gz](crypto-trader-skills/research/new-strategies/residual_5s_inputs.json.gz)
- [residual_5s_results.json](crypto-trader-skills/research/new-strategies/residual_5s_results.json)
- [residual_ceiling_results.json](crypto-trader-skills/research/new-strategies/residual_ceiling_results.json)
- [residual_forward_0320_inputs.json.gz](crypto-trader-skills/research/new-strategies/residual_forward_0320_inputs.json.gz)
- [residual_forward_0320_results.json](crypto-trader-skills/research/new-strategies/residual_forward_0320_results.json)
- [residual_forward_0335_inputs.json.gz](crypto-trader-skills/research/new-strategies/residual_forward_0335_inputs.json.gz)
- [residual_forward_0335_results.json](crypto-trader-skills/research/new-strategies/residual_forward_0335_results.json)
- [residual_forward_armed.json](crypto-trader-skills/research/new-strategies/residual_forward_armed.json)
- [residual_forward_registration.json](crypto-trader-skills/research/new-strategies/residual_forward_registration.json)
- [residual_forward_review_inputs.json.gz](crypto-trader-skills/research/new-strategies/residual_forward_review_inputs.json.gz)
- [residual_forward_review_results.json](crypto-trader-skills/research/new-strategies/residual_forward_review_results.json)
- [residual_gap_response.json.gz](crypto-trader-skills/research/new-strategies/residual_gap_response.json.gz)
- [residual_gap_result.json](crypto-trader-skills/research/new-strategies/residual_gap_result.json)
- [residual_minute_results.json](crypto-trader-skills/research/new-strategies/residual_minute_results.json)
- [residual_minute_tape.json](crypto-trader-skills/research/new-strategies/residual_minute_tape.json)
- [residual_newdays_capture.json.gz](crypto-trader-skills/research/new-strategies/residual_newdays_capture.json.gz)
- [residual_newdays_enrollment.json](crypto-trader-skills/research/new-strategies/residual_newdays_enrollment.json)
- [residual_newdays_results.json](crypto-trader-skills/research/new-strategies/residual_newdays_results.json)
- [residual_newdays_sensitivity.json](crypto-trader-skills/research/new-strategies/residual_newdays_sensitivity.json)
- [residual_replication_endpoint_checks.json](crypto-trader-skills/research/new-strategies/residual_replication_endpoint_checks.json)
- [residual_replication_enrollment.json](crypto-trader-skills/research/new-strategies/residual_replication_enrollment.json)
- [residual_replication_results.json](crypto-trader-skills/research/new-strategies/residual_replication_results.json)
- [resumed_forward_admission_schedule.json](crypto-trader-skills/research/new-strategies/resumed_forward_admission_schedule.json)
- [resumed_forward_final.json](crypto-trader-skills/research/new-strategies/resumed_forward_final.json)
- [resumed_forward_final_age.json](crypto-trader-skills/research/new-strategies/resumed_forward_final_age.json)
- [resumed_forward_final_gates.json](crypto-trader-skills/research/new-strategies/resumed_forward_final_gates.json)
- [resumed_forward_quote_age.json](crypto-trader-skills/research/new-strategies/resumed_forward_quote_age.json)
- [resumed_forward_schedule.json](crypto-trader-skills/research/new-strategies/resumed_forward_schedule.json)
- [ridge_forecast_results.json.gz](crypto-trader-skills/research/new-strategies/ridge_forecast_results.json.gz)
- [rotation_five_receipts.json](crypto-trader-skills/research/new-strategies/rotation_five_receipts.json)
- [rotation_five_results.json](crypto-trader-skills/research/new-strategies/rotation_five_results.json)
- [round1.json](crypto-trader-skills/research/new-strategies/round1.json)
- [round10-availability.json](crypto-trader-skills/research/new-strategies/round10-availability.json)
- [round10proxy-markouts.json](crypto-trader-skills/research/new-strategies/round10proxy-markouts.json)
- [round10proxy-results.json](crypto-trader-skills/research/new-strategies/round10proxy-results.json)
- [round2.json](crypto-trader-skills/research/new-strategies/round2.json)
- [round3.json](crypto-trader-skills/research/new-strategies/round3.json)
- [round6-delta.json.gz](crypto-trader-skills/research/new-strategies/round6-delta.json.gz)
- [round6-early-manifest.json](crypto-trader-skills/research/new-strategies/round6-early-manifest.json)
- [round6-early-results.json](crypto-trader-skills/research/new-strategies/round6-early-results.json)
- [round6-gate-diagnostic.json](crypto-trader-skills/research/new-strategies/round6-gate-diagnostic.json)
- [round6-gate-final.json](crypto-trader-skills/research/new-strategies/round6-gate-final.json)
- [round6-manifest.json](crypto-trader-skills/research/new-strategies/round6-manifest.json)
- [round6-markouts.json](crypto-trader-skills/research/new-strategies/round6-markouts.json)
- [round6-results.json](crypto-trader-skills/research/new-strategies/round6-results.json)
- [round6_live-calibration.json](crypto-trader-skills/research/new-strategies/round6_live-calibration.json)
- [round6_live-final.json](crypto-trader-skills/research/new-strategies/round6_live-final.json)
- [round6_live-first.json](crypto-trader-skills/research/new-strategies/round6_live-first.json)
- [round6_live-publication.json](crypto-trader-skills/research/new-strategies/round6_live-publication.json)
- [round7-delta.json.gz](crypto-trader-skills/research/new-strategies/round7-delta.json.gz)
- [round7-frozen.json](crypto-trader-skills/research/new-strategies/round7-frozen.json)
- [round7-results.json](crypto-trader-skills/research/new-strategies/round7-results.json)
- [round7-verification.json](crypto-trader-skills/research/new-strategies/round7-verification.json)
- [round8-old-archive.json](crypto-trader-skills/research/new-strategies/round8-old-archive.json)
- [round8-results.json](crypto-trader-skills/research/new-strategies/round8-results.json)
- [round8-successor.json](crypto-trader-skills/research/new-strategies/round8-successor.json)
- [round9-bls.json](crypto-trader-skills/research/new-strategies/round9-bls.json)
- [round9-delta.json.gz](crypto-trader-skills/research/new-strategies/round9-delta.json.gz)
- [round9-results.json](crypto-trader-skills/research/new-strategies/round9-results.json)
- [seasonal_room_07_demo.json.gz](crypto-trader-skills/research/new-strategies/seasonal_room_07_demo.json.gz)
- [seasonal_room_07_features.json.gz](crypto-trader-skills/research/new-strategies/seasonal_room_07_features.json.gz)
- [seasonal_room_07_production.json.gz](crypto-trader-skills/research/new-strategies/seasonal_room_07_production.json.gz)
- [seasonal_room_07_results.json.gz](crypto-trader-skills/research/new-strategies/seasonal_room_07_results.json.gz)
- [seasonal_room_07_training.json.gz](crypto-trader-skills/research/new-strategies/seasonal_room_07_training.json.gz)
- [seasonal_room_08_demo.json.gz](crypto-trader-skills/research/new-strategies/seasonal_room_08_demo.json.gz)
- [seasonal_room_08_features.json.gz](crypto-trader-skills/research/new-strategies/seasonal_room_08_features.json.gz)
- [seasonal_room_08_production.json.gz](crypto-trader-skills/research/new-strategies/seasonal_room_08_production.json.gz)
- [seasonal_room_08_results.json.gz](crypto-trader-skills/research/new-strategies/seasonal_room_08_results.json.gz)
- [seasonal_room_08_training.json.gz](crypto-trader-skills/research/new-strategies/seasonal_room_08_training.json.gz)
- [seasonal_room_demo.json.gz](crypto-trader-skills/research/new-strategies/seasonal_room_demo.json.gz)
- [seasonal_room_features.json.gz](crypto-trader-skills/research/new-strategies/seasonal_room_features.json.gz)
- [seasonal_room_production.json.gz](crypto-trader-skills/research/new-strategies/seasonal_room_production.json.gz)
- [seasonal_room_results.json.gz](crypto-trader-skills/research/new-strategies/seasonal_room_results.json.gz)
- [seasonal_room_training.json.gz](crypto-trader-skills/research/new-strategies/seasonal_room_training.json.gz)
- [shock_recovery_inputs.json.gz](crypto-trader-skills/research/new-strategies/shock_recovery_inputs.json.gz)
- [shock_recovery_results.json](crypto-trader-skills/research/new-strategies/shock_recovery_results.json)
- [stream_feasibility_evidence.json.gz](crypto-trader-skills/research/new-strategies/stream_feasibility_evidence.json.gz)
- [stream_feasibility_results.json](crypto-trader-skills/research/new-strategies/stream_feasibility_results.json)
- [time_calibration_sample.json](crypto-trader-skills/research/new-strategies/time_calibration_sample.json)
- [treasury_demand_auctions.json.gz](crypto-trader-skills/research/new-strategies/treasury_demand_auctions.json.gz)
- [treasury_demand_delta.json.gz](crypto-trader-skills/research/new-strategies/treasury_demand_delta.json.gz)
- [treasury_demand_results.json.gz](crypto-trader-skills/research/new-strategies/treasury_demand_results.json.gz)
- [treasury_demand_xml.json.gz](crypto-trader-skills/research/new-strategies/treasury_demand_xml.json.gz)
- [trend_room_results.json.gz](crypto-trader-skills/research/new-strategies/trend_room_results.json.gz)
- [vol_budget_results.json](crypto-trader-skills/research/new-strategies/vol_budget_results.json)
- [vol_forward_inputs.json.gz](crypto-trader-skills/research/new-strategies/vol_forward_inputs.json.gz)
- [vol_forward_registration.json](crypto-trader-skills/research/new-strategies/vol_forward_registration.json)
- [vol_forward_results.json](crypto-trader-skills/research/new-strategies/vol_forward_results.json)
- [vol_queue_1796277900_results.json](crypto-trader-skills/research/new-strategies/vol_queue_1796277900_results.json)
- [vol_queue_1796277900_witness.json](crypto-trader-skills/research/new-strategies/vol_queue_1796277900_witness.json)
- [win-uncertainty.json](crypto-trader-skills/research/new-strategies/win-uncertainty.json)

</details>

<details>
<summary>Research notes (219 files)</summary>

- [abstention_protocol.md](crypto-trader-skills/research/new-strategies/abstention_protocol.md)
- [account_edge_protocol.md](crypto-trader-skills/research/new-strategies/account_edge_protocol.md)
- [account_edge_readout.md](crypto-trader-skills/research/new-strategies/account_edge_readout.md)
- [aligned_books_protocol.md](crypto-trader-skills/research/new-strategies/aligned_books_protocol.md)
- [aligned_books_readout.md](crypto-trader-skills/research/new-strategies/aligned_books_readout.md)
- [aligned_pair_operational_note.md](crypto-trader-skills/research/new-strategies/aligned_pair_operational_note.md)
- [aligned_pair_protocol.md](crypto-trader-skills/research/new-strategies/aligned_pair_protocol.md)
- [aligned_pair_readout.md](crypto-trader-skills/research/new-strategies/aligned_pair_readout.md)
- [alt_anchor_protocol.md](crypto-trader-skills/research/new-strategies/alt_anchor_protocol.md)
- [alt_anchor_readout.md](crypto-trader-skills/research/new-strategies/alt_anchor_readout.md)
- [alt_public_protocol.md](crypto-trader-skills/research/new-strategies/alt_public_protocol.md)
- [alt_public_readout.md](crypto-trader-skills/research/new-strategies/alt_public_readout.md)
- [basket-protocol.md](crypto-trader-skills/research/new-strategies/basket-protocol.md)
- [basket_lock_protocol.md](crypto-trader-skills/research/new-strategies/basket_lock_protocol.md)
- [basket_lock_readout.md](crypto-trader-skills/research/new-strategies/basket_lock_readout.md)
- [book-audit.md](crypto-trader-skills/research/new-strategies/book-audit.md)
- [book-protocol.md](crypto-trader-skills/research/new-strategies/book-protocol.md)
- [book_clock_room.md](crypto-trader-skills/research/new-strategies/book_clock_room.md)
- [book_transport_protocol.md](crypto-trader-skills/research/new-strategies/book_transport_protocol.md)
- [book_transport_report.md](crypto-trader-skills/research/new-strategies/book_transport_report.md)
- [book_wait_protocol.md](crypto-trader-skills/research/new-strategies/book_wait_protocol.md)
- [breadth_gap_checks_readout.md](crypto-trader-skills/research/new-strategies/breadth_gap_checks_readout.md)
- [breadth_gap_protocol.md](crypto-trader-skills/research/new-strategies/breadth_gap_protocol.md)
- [breadth_transfer_protocol.md](crypto-trader-skills/research/new-strategies/breadth_transfer_protocol.md)
- [breadth_transfer_readout.md](crypto-trader-skills/research/new-strategies/breadth_transfer_readout.md)
- [btc_print_protocol.md](crypto-trader-skills/research/new-strategies/btc_print_protocol.md)
- [btc_print_readout.md](crypto-trader-skills/research/new-strategies/btc_print_readout.md)
- [buyer_support_checks_readout.md](crypto-trader-skills/research/new-strategies/buyer_support_checks_readout.md)
- [buyer_support_coverage_protocol.md](crypto-trader-skills/research/new-strategies/buyer_support_coverage_protocol.md)
- [buyer_support_protocol.md](crypto-trader-skills/research/new-strategies/buyer_support_protocol.md)
- [buyer_support_readout.md](crypto-trader-skills/research/new-strategies/buyer_support_readout.md)
- [calendar_cash_protocol.md](crypto-trader-skills/research/new-strategies/calendar_cash_protocol.md)
- [calendar_cash_readout.md](crypto-trader-skills/research/new-strategies/calendar_cash_readout.md)
- [calendar_impulse_protocol.md](crypto-trader-skills/research/new-strategies/calendar_impulse_protocol.md)
- [calendar_impulse_readout.md](crypto-trader-skills/research/new-strategies/calendar_impulse_readout.md)
- [campaign-checkpoint.md](crypto-trader-skills/research/new-strategies/campaign-checkpoint.md)
- [carry_window_protocol.md](crypto-trader-skills/research/new-strategies/carry_window_protocol.md)
- [carry_window_readout.md](crypto-trader-skills/research/new-strategies/carry_window_readout.md)
- [catalog_blend_protocol.md](crypto-trader-skills/research/new-strategies/catalog_blend_protocol.md)
- [catalog_blend_readout.md](crypto-trader-skills/research/new-strategies/catalog_blend_readout.md)
- [catalogue_uncertainty_readout.md](crypto-trader-skills/research/new-strategies/catalogue_uncertainty_readout.md)
- [comparison-design.md](crypto-trader-skills/research/new-strategies/comparison-design.md)
- [coverage_bottleneck_report.md](crypto-trader-skills/research/new-strategies/coverage_bottleneck_report.md)
- [crosslead_v2_protocol.md](crypto-trader-skills/research/new-strategies/crosslead_v2_protocol.md)
- [crosslead_v2_readout.md](crypto-trader-skills/research/new-strategies/crosslead_v2_readout.md)
- [crossvenue-observations.md](crypto-trader-skills/research/new-strategies/crossvenue-observations.md)
- [day_analogue_protocol.md](crypto-trader-skills/research/new-strategies/day_analogue_protocol.md)
- [day_analogue_readout.md](crypto-trader-skills/research/new-strategies/day_analogue_readout.md)
- [depth_replenishment_0345.md](crypto-trader-skills/research/new-strategies/depth_replenishment_0345.md)
- [depth_replenishment_protocol.md](crypto-trader-skills/research/new-strategies/depth_replenishment_protocol.md)
- [dollar_anchor_protocol.md](crypto-trader-skills/research/new-strategies/dollar_anchor_protocol.md)
- [dollar_anchor_readout.md](crypto-trader-skills/research/new-strategies/dollar_anchor_readout.md)
- [dual_usd_checks_readout.md](crypto-trader-skills/research/new-strategies/dual_usd_checks_readout.md)
- [dual_usd_protocol.md](crypto-trader-skills/research/new-strategies/dual_usd_protocol.md)
- [dual_usd_readout.md](crypto-trader-skills/research/new-strategies/dual_usd_readout.md)
- [event_clock-protocol.md](crypto-trader-skills/research/new-strategies/event_clock-protocol.md)
- [event_clock-readout.md](crypto-trader-skills/research/new-strategies/event_clock-readout.md)
- [executable_heartbeat.md](crypto-trader-skills/research/new-strategies/executable_heartbeat.md)
- [execution-study.md](crypto-trader-skills/research/new-strategies/execution-study.md)
- [external_fee_effect_readout.md](crypto-trader-skills/research/new-strategies/external_fee_effect_readout.md)
- [family_transfer_exit_audit.md](crypto-trader-skills/research/new-strategies/family_transfer_exit_audit.md)
- [family_transfer_protocol.md](crypto-trader-skills/research/new-strategies/family_transfer_protocol.md)
- [family_transfer_readout.md](crypto-trader-skills/research/new-strategies/family_transfer_readout.md)
- [fill_reference_checks_readout.md](crypto-trader-skills/research/new-strategies/fill_reference_checks_readout.md)
- [fill_reference_protocol.md](crypto-trader-skills/research/new-strategies/fill_reference_protocol.md)
- [fill_reference_readout.md](crypto-trader-skills/research/new-strategies/fill_reference_readout.md)
- [forward-funnel.md](crypto-trader-skills/research/new-strategies/forward-funnel.md)
- [frontier_predict_protocol.md](crypto-trader-skills/research/new-strategies/frontier_predict_protocol.md)
- [frontier_predict_readout.md](crypto-trader-skills/research/new-strategies/frontier_predict_readout.md)
- [funding_release_protocol.md](crypto-trader-skills/research/new-strategies/funding_release_protocol.md)
- [funding_release_readout.md](crypto-trader-skills/research/new-strategies/funding_release_readout.md)
- [holdout_calendar_protocol.md](crypto-trader-skills/research/new-strategies/holdout_calendar_protocol.md)
- [holdout_calendar_readout.md](crypto-trader-skills/research/new-strategies/holdout_calendar_readout.md)
- [inflation_execution_protocol.md](crypto-trader-skills/research/new-strategies/inflation_execution_protocol.md)
- [inflation_execution_readout.md](crypto-trader-skills/research/new-strategies/inflation_execution_readout.md)
- [inflation_latency_protocol.md](crypto-trader-skills/research/new-strategies/inflation_latency_protocol.md)
- [inflation_latency_readout.md](crypto-trader-skills/research/new-strategies/inflation_latency_readout.md)
- [inflation_vintage.md](crypto-trader-skills/research/new-strategies/inflation_vintage.md)
- [ioc_pilot_evidence.md](crypto-trader-skills/research/new-strategies/ioc_pilot_evidence.md)
- [jump_recovery_protocol.md](crypto-trader-skills/research/new-strategies/jump_recovery_protocol.md)
- [jump_recovery_readout.md](crypto-trader-skills/research/new-strategies/jump_recovery_readout.md)
- [jump_roster_protocol.md](crypto-trader-skills/research/new-strategies/jump_roster_protocol.md)
- [jump_roster_readout.md](crypto-trader-skills/research/new-strategies/jump_roster_readout.md)
- [lag_direction_readout.md](crypto-trader-skills/research/new-strategies/lag_direction_readout.md)
- [lag_response_protocol.md](crypto-trader-skills/research/new-strategies/lag_response_protocol.md)
- [lag_response_readout.md](crypto-trader-skills/research/new-strategies/lag_response_readout.md)
- [ledger_hypothesis_protocol.md](crypto-trader-skills/research/new-strategies/ledger_hypothesis_protocol.md)
- [ledger_hypothesis_readout.md](crypto-trader-skills/research/new-strategies/ledger_hypothesis_readout.md)
- [ledger_polarity_protocol.md](crypto-trader-skills/research/new-strategies/ledger_polarity_protocol.md)
- [ledger_polarity_readout.md](crypto-trader-skills/research/new-strategies/ledger_polarity_readout.md)
- [ledger_polarity_transfer_protocol.md](crypto-trader-skills/research/new-strategies/ledger_polarity_transfer_protocol.md)
- [liquidation-observer.md](crypto-trader-skills/research/new-strategies/liquidation-observer.md)
- [liquidation_second_protocol.md](crypto-trader-skills/research/new-strategies/liquidation_second_protocol.md)
- [mark_book_window_protocol.md](crypto-trader-skills/research/new-strategies/mark_book_window_protocol.md)
- [mark_book_window_readout.md](crypto-trader-skills/research/new-strategies/mark_book_window_readout.md)
- [marklead_liquidity_readout.md](crypto-trader-skills/research/new-strategies/marklead_liquidity_readout.md)
- [microrep_protocol.md](crypto-trader-skills/research/new-strategies/microrep_protocol.md)
- [microrep_readout.md](crypto-trader-skills/research/new-strategies/microrep_readout.md)
- [next_regime_protocol.md](crypto-trader-skills/research/new-strategies/next_regime_protocol.md)
- [next_regime_readout.md](crypto-trader-skills/research/new-strategies/next_regime_readout.md)
- [observer_clock_protocol.md](crypto-trader-skills/research/new-strategies/observer_clock_protocol.md)
- [observer_clock_readout.md](crypto-trader-skills/research/new-strategies/observer_clock_readout.md)
- [offer_comparison_checks_readout.md](crypto-trader-skills/research/new-strategies/offer_comparison_checks_readout.md)
- [offer_comparison_readout.md](crypto-trader-skills/research/new-strategies/offer_comparison_readout.md)
- [option_census_protocol.md](crypto-trader-skills/research/new-strategies/option_census_protocol.md)
- [option_census_readout.md](crypto-trader-skills/research/new-strategies/option_census_readout.md)
- [option_delta_protocol.md](crypto-trader-skills/research/new-strategies/option_delta_protocol.md)
- [option_delta_readout.md](crypto-trader-skills/research/new-strategies/option_delta_readout.md)
- [option_external_protocol.md](crypto-trader-skills/research/new-strategies/option_external_protocol.md)
- [option_external_readout.md](crypto-trader-skills/research/new-strategies/option_external_readout.md)
- [option_flow_checks_readout.md](crypto-trader-skills/research/new-strategies/option_flow_checks_readout.md)
- [option_flow_protocol.md](crypto-trader-skills/research/new-strategies/option_flow_protocol.md)
- [option_flow_readout.md](crypto-trader-skills/research/new-strategies/option_flow_readout.md)
- [option_impulse_protocol.md](crypto-trader-skills/research/new-strategies/option_impulse_protocol.md)
- [option_impulse_readout.md](crypto-trader-skills/research/new-strategies/option_impulse_readout.md)
- [passive-audit.md](crypto-trader-skills/research/new-strategies/passive-audit.md)
- [passive-diagnosis.md](crypto-trader-skills/research/new-strategies/passive-diagnosis.md)
- [passive_room_checks_readout.md](crypto-trader-skills/research/new-strategies/passive_room_checks_readout.md)
- [passive_room_protocol.md](crypto-trader-skills/research/new-strategies/passive_room_protocol.md)
- [passive_room_readout.md](crypto-trader-skills/research/new-strategies/passive_room_readout.md)
- [passive_terminal_readout.md](crypto-trader-skills/research/new-strategies/passive_terminal_readout.md)
- [payoff_frontier_readout.md](crypto-trader-skills/research/new-strategies/payoff_frontier_readout.md)
- [peer_public_protocol.md](crypto-trader-skills/research/new-strategies/peer_public_protocol.md)
- [peer_public_readout.md](crypto-trader-skills/research/new-strategies/peer_public_readout.md)
- [position_pullback_protocol.md](crypto-trader-skills/research/new-strategies/position_pullback_protocol.md)
- [position_pullback_readout.md](crypto-trader-skills/research/new-strategies/position_pullback_readout.md)
- [positioning_5s_readout.md](crypto-trader-skills/research/new-strategies/positioning_5s_readout.md)
- [positioning_minute_readout.md](crypto-trader-skills/research/new-strategies/positioning_minute_readout.md)
- [positioning_public_protocol.md](crypto-trader-skills/research/new-strategies/positioning_public_protocol.md)
- [positioning_public_readout.md](crypto-trader-skills/research/new-strategies/positioning_public_readout.md)
- [positioning_public_tick_note.md](crypto-trader-skills/research/new-strategies/positioning_public_tick_note.md)
- [positioning_session_handoff.md](crypto-trader-skills/research/new-strategies/positioning_session_handoff.md)
- [positioning_session_protocol.md](crypto-trader-skills/research/new-strategies/positioning_session_protocol.md)
- [positioning_vol_protocol.md](crypto-trader-skills/research/new-strategies/positioning_vol_protocol.md)
- [positioning_vol_readout.md](crypto-trader-skills/research/new-strategies/positioning_vol_readout.md)
- [promotion_review.md](crypto-trader-skills/research/new-strategies/promotion_review.md)
- [protocol.md](crypto-trader-skills/research/new-strategies/protocol.md)
- [quote_opportunity_protocol.md](crypto-trader-skills/research/new-strategies/quote_opportunity_protocol.md)
- [quote_opportunity_readout.md](crypto-trader-skills/research/new-strategies/quote_opportunity_readout.md)
- [quote_path_independent_readout.md](crypto-trader-skills/research/new-strategies/quote_path_independent_readout.md)
- [quote_path_protocol.md](crypto-trader-skills/research/new-strategies/quote_path_protocol.md)
- [quote_path_readout.md](crypto-trader-skills/research/new-strategies/quote_path_readout.md)
- [quote_queue_protocol.md](crypto-trader-skills/research/new-strategies/quote_queue_protocol.md)
- [quote_queue_readout.md](crypto-trader-skills/research/new-strategies/quote_queue_readout.md)
- [r6_clock_history_protocol.md](crypto-trader-skills/research/new-strategies/r6_clock_history_protocol.md)
- [r6_clock_history_readout.md](crypto-trader-skills/research/new-strategies/r6_clock_history_readout.md)
- [r6_cost_hurdle_readout.md](crypto-trader-skills/research/new-strategies/r6_cost_hurdle_readout.md)
- [r6_exit_lock_protocol.md](crypto-trader-skills/research/new-strategies/r6_exit_lock_protocol.md)
- [r6_exit_lock_readout.md](crypto-trader-skills/research/new-strategies/r6_exit_lock_readout.md)
- [r6_exit_trace_protocol.md](crypto-trader-skills/research/new-strategies/r6_exit_trace_protocol.md)
- [r6_exit_trace_readout.md](crypto-trader-skills/research/new-strategies/r6_exit_trace_readout.md)
- [r6_first_offer_protocol.md](crypto-trader-skills/research/new-strategies/r6_first_offer_protocol.md)
- [r6_first_offer_readout.md](crypto-trader-skills/research/new-strategies/r6_first_offer_readout.md)
- [r6_operability_check.md](crypto-trader-skills/research/new-strategies/r6_operability_check.md)
- [r6_quote_latency_readout.md](crypto-trader-skills/research/new-strategies/r6_quote_latency_readout.md)
- [r6_quote_schedule_protocol.md](crypto-trader-skills/research/new-strategies/r6_quote_schedule_protocol.md)
- [r6_quote_schedule_readout.md](crypto-trader-skills/research/new-strategies/r6_quote_schedule_readout.md)
- [r6_session_transport_protocol.md](crypto-trader-skills/research/new-strategies/r6_session_transport_protocol.md)
- [r6_session_transport_readout.md](crypto-trader-skills/research/new-strategies/r6_session_transport_readout.md)
- [r8-protocol.md](crypto-trader-skills/research/new-strategies/r8-protocol.md)
- [renewal_pattern_protocol.md](crypto-trader-skills/research/new-strategies/renewal_pattern_protocol.md)
- [renewal_pattern_readout.md](crypto-trader-skills/research/new-strategies/renewal_pattern_readout.md)
- [repricing_forward_protocol.md](crypto-trader-skills/research/new-strategies/repricing_forward_protocol.md)
- [repricing_public_protocol.md](crypto-trader-skills/research/new-strategies/repricing_public_protocol.md)
- [repricing_public_readout.md](crypto-trader-skills/research/new-strategies/repricing_public_readout.md)
- [repricing_public_tick_note.md](crypto-trader-skills/research/new-strategies/repricing_public_tick_note.md)
- [repricing_transfer_protocol.md](crypto-trader-skills/research/new-strategies/repricing_transfer_protocol.md)
- [repricing_transfer_readout.md](crypto-trader-skills/research/new-strategies/repricing_transfer_readout.md)
- [residual_5s_readout.md](crypto-trader-skills/research/new-strategies/residual_5s_readout.md)
- [residual_ceiling_readout.md](crypto-trader-skills/research/new-strategies/residual_ceiling_readout.md)
- [residual_forward_protocol.md](crypto-trader-skills/research/new-strategies/residual_forward_protocol.md)
- [residual_forward_review_readout.md](crypto-trader-skills/research/new-strategies/residual_forward_review_readout.md)
- [residual_gap_readout.md](crypto-trader-skills/research/new-strategies/residual_gap_readout.md)
- [residual_minute_readout.md](crypto-trader-skills/research/new-strategies/residual_minute_readout.md)
- [residual_newdays_protocol.md](crypto-trader-skills/research/new-strategies/residual_newdays_protocol.md)
- [residual_newdays_readout.md](crypto-trader-skills/research/new-strategies/residual_newdays_readout.md)
- [residual_replication_readout.md](crypto-trader-skills/research/new-strategies/residual_replication_readout.md)
- [resumed_forward_admission.md](crypto-trader-skills/research/new-strategies/resumed_forward_admission.md)
- [resumed_forward_readout.md](crypto-trader-skills/research/new-strategies/resumed_forward_readout.md)
- [ridge_forecast_protocol.md](crypto-trader-skills/research/new-strategies/ridge_forecast_protocol.md)
- [ridge_forecast_readout.md](crypto-trader-skills/research/new-strategies/ridge_forecast_readout.md)
- [rotation_five_protocol.md](crypto-trader-skills/research/new-strategies/rotation_five_protocol.md)
- [rotation_five_report.md](crypto-trader-skills/research/new-strategies/rotation_five_report.md)
- [round10-availability.md](crypto-trader-skills/research/new-strategies/round10-availability.md)
- [round10proxy-markouts.md](crypto-trader-skills/research/new-strategies/round10proxy-markouts.md)
- [round10proxy-protocol.md](crypto-trader-skills/research/new-strategies/round10proxy-protocol.md)
- [round10proxy-report.md](crypto-trader-skills/research/new-strategies/round10proxy-report.md)
- [round2-audit.md](crypto-trader-skills/research/new-strategies/round2-audit.md)
- [round2-protocol.md](crypto-trader-skills/research/new-strategies/round2-protocol.md)
- [round3-protocol.md](crypto-trader-skills/research/new-strategies/round3-protocol.md)
- [round6-early-registration.md](crypto-trader-skills/research/new-strategies/round6-early-registration.md)
- [round6-early-report.md](crypto-trader-skills/research/new-strategies/round6-early-report.md)
- [round6-execution-study.md](crypto-trader-skills/research/new-strategies/round6-execution-study.md)
- [round6-protocol.md](crypto-trader-skills/research/new-strategies/round6-protocol.md)
- [round6-report.md](crypto-trader-skills/research/new-strategies/round6-report.md)
- [round6_live-report.md](crypto-trader-skills/research/new-strategies/round6_live-report.md)
- [round7-protocol.md](crypto-trader-skills/research/new-strategies/round7-protocol.md)
- [round7-report.md](crypto-trader-skills/research/new-strategies/round7-report.md)
- [round8-readout.md](crypto-trader-skills/research/new-strategies/round8-readout.md)
- [round9-protocol.md](crypto-trader-skills/research/new-strategies/round9-protocol.md)
- [round9-report.md](crypto-trader-skills/research/new-strategies/round9-report.md)
- [seasonal_room_protocol.md](crypto-trader-skills/research/new-strategies/seasonal_room_protocol.md)
- [seasonal_room_readout.md](crypto-trader-skills/research/new-strategies/seasonal_room_readout.md)
- [seasonal_room_transfer_protocol.md](crypto-trader-skills/research/new-strategies/seasonal_room_transfer_protocol.md)
- [seasonal_room_transfer_readout.md](crypto-trader-skills/research/new-strategies/seasonal_room_transfer_readout.md)
- [shock_recovery_protocol.md](crypto-trader-skills/research/new-strategies/shock_recovery_protocol.md)
- [shock_recovery_readout.md](crypto-trader-skills/research/new-strategies/shock_recovery_readout.md)
- [source-transfer.md](crypto-trader-skills/research/new-strategies/source-transfer.md)
- [stream_feasibility.md](crypto-trader-skills/research/new-strategies/stream_feasibility.md)
- [time_calibration_report.md](crypto-trader-skills/research/new-strategies/time_calibration_report.md)
- [treasury_demand_protocol.md](crypto-trader-skills/research/new-strategies/treasury_demand_protocol.md)
- [treasury_demand_readout.md](crypto-trader-skills/research/new-strategies/treasury_demand_readout.md)
- [trend_room_protocol.md](crypto-trader-skills/research/new-strategies/trend_room_protocol.md)
- [trend_room_readout.md](crypto-trader-skills/research/new-strategies/trend_room_readout.md)
- [vol_budget_protocol.md](crypto-trader-skills/research/new-strategies/vol_budget_protocol.md)
- [vol_budget_readout.md](crypto-trader-skills/research/new-strategies/vol_budget_readout.md)
- [vol_forward_protocol.md](crypto-trader-skills/research/new-strategies/vol_forward_protocol.md)
- [vol_forward_readout.md](crypto-trader-skills/research/new-strategies/vol_forward_readout.md)
- [vol_queue_protocol.md](crypto-trader-skills/research/new-strategies/vol_queue_protocol.md)

</details>

<details>
<summary>Research workbook (1 files)</summary>

- [strategy-research.xlsx](crypto-trader-skills/research/new-strategies/strategy-research.xlsx)

</details>

### Evidence checkpoint

Tracked research code, public results, workbook sources aur workbook audit ke staged Git versions ka combined fingerprint. Kisi tracked source ke content mein change par journal refresh hota hai.

<!-- strategy-evidence-sha256: 4e5a036d01d4589926e0682681e2746e113ee87230be5ca2bedda671afc2ef0f -->
SHA-256 · `4e5a036d01d4589926e0682681e2746e113ee87230be5ca2bedda671afc2ef0f`

### Workbook fingerprints

In versions se results dobara match kiye ja sakte hain.

| Workbook | SHA-256 |
|---|---|
| [stratergies.xlsx](crypto-trader-skills/outputs/01a1df70-6789-76b0-9431-f0c905a7987a/stratergies.xlsx) | `01e035a2dcba1a23ca2d25c987faa98eb0d708b68dc3ca419d332889f0cfe8be` |
| [trade1.xlsx](crypto-trader-skills/outputs/01a1df70-6789-76b0-9431-f0c905a7987a/trade1.xlsx) | `e929537728f08b5dfd7ada145cb994a7d42ed86cd642573d0cc6f4ac791c4bba` |
| [strategy-research.xlsx](crypto-trader-skills/research/new-strategies/strategy-research.xlsx) | `0a149b85693798ff9705fee800d193d08993c4cc6379cb06563e7e527eb6b57d` |
