from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

root=Path.cwd()
base='https://data.binance.vision/data/futures/um/daily/'
for channel, cap in [('aggTrades', 60 * 1024 * 1024), ('bookDepth', 1024 * 1024)]:
    name=f'BTCUSDT-{channel}-2025-03-07.zip'
    url=f'{base}{channel}/BTCUSDT/{name}'
    with urlopen(url+'.CHECKSUM',timeout=25) as handle:
        receipt=handle.read()
    digest, file=receipt.decode().split()
    assert file==name
    out=root/name
    if not out.exists():
        with urlopen(url,timeout=45) as handle:
            data=handle.read(cap+1)
        assert len(data)<=cap and sha256(data).hexdigest()==digest
        out.write_bytes(data)
    assert sha256(out.read_bytes()).hexdigest()==digest
    out.with_suffix('.zip.CHECKSUM').write_bytes(receipt)
    print(name,out.stat().st_size,digest,flush=True)
