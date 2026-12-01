from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

root=Path.cwd()
url='https://raw.githubusercontent.com/hummingbot/quants-lab/3ea4e095d6cff3f006e2bbf3688eb3d220e86df1/core/data_sources/clob.py'
with urlopen(url,timeout=20) as h:
    payload=h.read()
(root/'clob.py').write_bytes(payload)
print(len(payload),sha256(payload).hexdigest())
