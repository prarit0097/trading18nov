"""Pin Shannon's Demon source and author defaults to the previously verified BTC trade/book tape."""
import argparse,json,re
from pathlib import Path
from urllib.parse import unquote
from zipfile import ZipFile

from fmz_native_round20_880_capture import sha


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('archive','catalog','recorded','author-page','output'):
        p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args()
    [row]=[q for q in json.loads(a.catalog.read_bytes())['disposition'] if q['id']==929]
    with ZipFile(a.archive) as z:raw=z.read('strategies-'+unquote(row['source'].split('/blob/')[1]))
    assert sha(raw)==row['pinned_document_sha256']
    text=raw.decode();[source]=re.findall(r'(?ms)^`{3}[ \t]*javascript[ \t]*\n(.*?)^`{3}',text)
    args={'DELAY':30,'DS':1.04,'DB':1.08,'RSIB':80,'RSIS':20}
    for k,v in args.items():assert f'|{k}|{v}|' in text
    public=a.author_page.read_bytes()
    assert b'Shannon' in public
    date='2019-09-01'
    out={'archive_sha256':sha(raw),'source_url':row['source'],'source_sha256':sha(source.encode()),'source':source,
         'publisher_url':'https://www.fmz.com/strategy/64455','publisher_snapshot_sha256':sha(public),'params':args,
         'tape_sha256':sha(a.recorded.read_bytes()),'date':date,'begin':1567299600,'end':1567375200}
    a.output.write_text(json.dumps(out,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8',newline='\n')
    print({k:v for k,v in out.items() if k!='source'},flush=True)


if __name__=='__main__':main()
