import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE=Path(__file__).resolve().parent
BASE='https://web.archive.org/cdx/search/cdx?'
TARGETS=[('uploads-7z','pcclean.io/wp-content/uploads/*','original:.*\\.(7z|zip|js)(\\?.*)?$'),
         ('author-archive-7z','www.pcclean.io/','original:.*(botvs_tools|botvstools).*\\.(7z|zip|js)(\\?.*)?$'),
         ('wordpress-package-binary','www.pcclean.io/wp-content/uploads/wpdmpro/*','original:.*(botvs|5404|海龟|%E6%B5%B7%E9%BE%9F).*')]


def seek(item):
    label,path,pattern=item
    params=[('url',path),('output','json'),('from','2019'),('to','2024'),('filter','statuscode:200'),
            ('filter',pattern),('fl','timestamp,original,mimetype,statuscode,digest,length'),('limit','100')]
    if label=='author-archive-7z':
        params.append(('matchType','domain'))
    url=BASE+urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Market Research Archive Verification'}),timeout=16) as response:
            body=response.read()
            status=response.status
    except urllib.error.HTTPError as exc:
        body=exc.read(256000)
        status=exc.code
    except OSError as exc:
        return label,{'url':url,'response_error_type':type(exc).__name__,'error':str(exc),'comparable':False}
    (HERE/f'archive-{label}.body').write_bytes(body)
    try:
        records=json.loads(body)
    except ValueError:
        records=None
    return label,{'url':url,'response_code':status,'sha256':hashlib.sha256(body).hexdigest(),
                  'records':records,'comparable':status==200 and isinstance(records,list)}


with ThreadPoolExecutor(len(TARGETS)) as pool:
    result=dict(pool.map(seek,TARGETS))
(HERE/'archive4855.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
for key,row in result.items():
    print(key,row.get('response_code'),row.get('comparable'),len(row.get('records') or []))
