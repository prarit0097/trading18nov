"""One immutable schedule. The expired December 3 16:25 registration is retained separately."""
from pathlib import Path

ROOT=Path(__file__).resolve().parent
LEGACY=ROOT/"frontier_ioc_registration.json"
LEGACY_SHA="1a85f832618da39a6b02b35de828f440021c442ee31987cc09dbb4fd41ed1349"
REG=ROOT/"frontier_ioc_v2_registration.json"
REG_SHA="b71b783405401ea269bd1003527da4c37aa6b0f5084b5db71933cfd0e7047491"
STUDY="delta-demo-mark-frontier-ioc-v2"
SLOT=1796319900
PROTOCOL=ROOT/"frontier_ioc_v2_protocol.md"
