# Native quote timing replication

Two fixed one-minute windows were observed on the same native Delta demo order-book stream. Their registration and two-provider clock probe were saved before the first window. The original portfolio feasibility checks were applied to every second.

| UTC window on December 3 | Flexible pass at phases 3 and 4 | Flexible pass at other phases | Fixed roster pass |
|---|---:|---:|---:|
| 19:25–19:26 | 7/24 | 0/36 | 0/60 |
| 19:28–19:29 | 0/24 | 0/36 | 0/60 |

The first window reproduced the timing pattern but had fewer usable quote clusters than the two development windows. The second window did not establish a comparison between phases. The original native stream did continue to deliver messages (600 book and 149 mark packets in the local one-minute capture). As the time since the preregistered common clock probe increased, its conservative lower bound no longer proved that publication preceded receipt. This occurred on all 300 market/second pairs for each channel. Separately, the native update was too old on 106 book pairs and nine mark pairs. The second window consequently failed quote usability throughout. Retain its zero admissions and the evidence gap.

A follow-up should repeat the same checks with recent probes before each segment and compare with the original shared-bound calculation. This is infrastructure evidence. It establishes neither a trading edge nor an account return.

[Preregistration](sweep_depth_phase_protocol.md) · [Combined results](sweep_depth_phase_result_2.json.gz)
