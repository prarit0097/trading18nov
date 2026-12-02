from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
import csv,ftplib,json,re,sys

out=Path(sys.argv[1])
days=tuple(sys.argv[2:]) or ('20240809','20230208','20221230','20260908')
host='ftp.cmegroup.com'
archive_name='RT.COMMODITY.{day}.csv.zip'
product=re.compile(r'hash\s*(?:rate|price)|luxor|bitcoin|(?:\bBTC\b)|(?:\bXBT\b)',re.I)
def read(day):
    filename=archive_name.format(day=day)
    dest=out/filename
    remote=f'pub/sdr/commodities/{day[:4]}/{day[4:6]}/{filename}'
    capped=BytesIO()
    def append(raw):
        if capped.tell()+len(raw)>300000:
            raise ValueError('Public archive exceeds the byte cap')
        capped.write(raw)
    try:
        with ftplib.FTP(host,timeout=10) as ftp:
            server=ftp.getwelcome()
            ftp.login()
            terminal=ftp.retrbinary('RETR '+remote,append)
    except (OSError,ftplib.Error) as err:
        return day,{'public_ftp_path':remote,'exception':type(err).__name__}
    data=capped.getvalue()
    with ZipFile(BytesIO(data)) as zipped:
        names=zipped.infolist()
        assert len(names)==1 and names[0].file_size<5_000_000 and zipped.testzip() is None
        member=names[0].filename
        rows_bytes=zipped.read(member)
    reader=csv.DictReader(rows_bytes.decode('utf-8-sig').splitlines())
    rows=list(reader)
    fields=reader.fieldnames
    assert rows and fields and all(None not in row for row in rows)
    matches=[{k:v for k,v in row.items() if v and product.search(v)} for row in rows]
    cols={}
    for field in fields:
        term=field.lower()
        if any(txt in term for txt in ('asset class','underlier','upi','product','currency','unit of measure','settlement')):
            count=Counter(v.strip() for row in rows if (v:=row[field]))
            if count:
                cols[field]={'unique':len(count),'top':[list(pair) for pair in count.most_common(8)]}
    receipt={'public_ftp_path':remote,'http_listing':f'https://www.cmegroup.com/ftp/pub/sdr/commodities/{day[:4]}/{day[4:6]}/',
        'server':server,'transfer_finished':terminal,'bytes':len(data),'archive_sha256':sha256(data).hexdigest(),'member':member,
        'csv_sha256':sha256(rows_bytes).hexdigest(),'rows':len(rows),'columns':fields,'known_keyword_matches':[m for m in matches if m],
        'underlier_and_product_columns':cols}
    dest.write_bytes(data)
    return day,receipt

with ThreadPoolExecutor(max_workers=4) as pool:
    records=dict(pool.map(read,days))
p=out/'cme-anonymous-archive-records.json'
p.write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8',newline='\n')
print({k:{'rows':r.get('rows'),'keywords':len(r.get('known_keyword_matches',[])),'exception':r.get('exception')} for k,r in records.items()})
