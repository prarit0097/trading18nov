import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import sleep
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError


ROOT=Path(__file__).resolve().parent
RPC='https://eth.drpc.org'
BLOCKSCOUT='https://eth.blockscout.com/api'
START_BLOCK,END_BLOCK=24_558_867,24_566_043
START_TIME,END_TIME=1_772_323_200,1_772_409_600
POOL='0x0d4a11d5eeaac28ec3f61d100daf4d40471f1852'
FACTORY='0x5c69bee701ef814a2b6a3edd4b1652cb9cc5aa6f'
WETH='0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2'
USDT='0xdac17f958d2ee523a2206206994597c13d831ec7'
SYNC='0x1c411e9a96e071241c2f21f7726b17ae89e3cab4c78be50e062b03a9fffbbad1'


def request(url,body=None):
    wire=None if body is None else json.dumps(body).encode()
    req=Request(url,wire,{'Content-Type':'application/json','User-Agent':'market-archive-replay/1.0'})
    with urlopen(req,timeout=30) as response:
        return json.load(response)


def rpc_call(method,params):
    raw=request(RPC,{'jsonrpc':'2.0','id':1,'method':method,'params':params})
    return raw['result']


def batch(calls):
    return [rpc_call(method,params) for method,params in calls]


def sync_events(first):
    last=min(first+99,END_BLOCK)
    target=ROOT/f'chain-slice-{first}-{last}.json'
    if target.exists():
        rows=json.loads(target.read_bytes())
    else:
        query={'address':POOL,'topics':[SYNC],'fromBlock':hex(first),'toBlock':hex(last)}
        try:
            rows=rpc_call('eth_getLogs',[query])
        except HTTPError as exc:
            if exc.code!=429:
                raise
            sleep(min(30,int(exc.headers.get('Retry-After') or 12)))
            rows=rpc_call('eth_getLogs',[query])
        target.write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
    assert isinstance(rows,list) and len(rows)<1000
    assert all(first<=int(x['blockNumber'],16)<=last for x in rows)
    return rows


def get_blocks(blocks):
    raw=batch([('eth_getBlockByNumber',[hex(h),False]) for h in blocks])
    return [{key:r[key] for key in ('number','timestamp','hash','parentHash','baseFeePerGas')} for r in raw]


def main():
    assert request('https://coins.llama.fi/block/ethereum/1772323200')=={'height':START_BLOCK,'timestamp':START_TIME-1}
    assert request('https://coins.llama.fi/block/ethereum/1772409600')=={'height':END_BLOCK,'timestamp':END_TIME-1}
    block0=hex(START_BLOCK)
    check=lambda to,signature,block: ('eth_call',[{'to':to,'data':signature},block])
    pair_call='0xe6a43905'+(WETH[2:]).rjust(64,'0')+(USDT[2:]).rjust(64,'0')
    first,last,tok0,tok1,factory,factory_pair=batch([
        check(POOL,'0x0902f1ac',block0),check(POOL,'0x0902f1ac',hex(END_BLOCK)),
        check(POOL,'0x0dfe1681',block0),check(POOL,'0xd21220a7',block0),
        check(POOL,'0xc45a0155',block0),check(FACTORY,pair_call,block0)])
    assert ['0x'+x[-40:] for x in (tok0,tok1,factory,factory_pair)]==[WETH,USDT,FACTORY,POOL]
    with ThreadPoolExecutor(max_workers=3) as pool:
        by_range=list(pool.map(sync_events,range(START_BLOCK+1,END_BLOCK+1,100)))
    events=[r for s in by_range for r in s]
    for r in events:
        assert r['address'].lower()==POOL and r['topics']==[SYNC] and not r['removed']
    events.sort(key=lambda r:(int(r['blockNumber'],16),int(r['logIndex'],16)))
    unique={(r['transactionHash'],int(r['logIndex'],16)):r for r in events}
    assert len(unique)==len(events)>0
    chosen=sorted({START_BLOCK,END_BLOCK,*[int(events[i]['blockNumber'],16) for i in (0,len(events)//2,len(events)-1)]})
    blocks=get_blocks(chosen)
    samples=[]
    for blk in blocks[1:-1]:
        number=blk['number']
        received=rpc_call('eth_getLogs',[{'address':POOL,'topics':[SYNC],'fromBlock':number,'toBlock':number}])
        for raw in received:
            native=unique[raw['transactionHash'],int(raw['logIndex'],16)]
            assert raw['data']==native['data'] and raw['blockHash']==blk['hash']
            assert raw['blockTimestamp']==native['blockTimestamp']==blk['timestamp']
        idxrecords=[r for r in events if int(r['blockNumber'],16)==int(number,16)]
        assert len(received)==len(idxrecords)>0
        samples.extend(received)
    rendered={'rpc':RPC,'independent_index':BLOCKSCOUT,'pool':POOL,'factory':FACTORY,'token0':WETH,'token1':USDT,'first_block':START_BLOCK,
              'last_block':END_BLOCK,'first_reserves':first,'last_reserves':last,'sync_events':events,'block_headers':blocks,
              'rpc_crosscheck_logs':samples}
    (ROOT/'public-univ2-chain5990.json').write_text(json.dumps(rendered,indent=2)+'\n',encoding='utf8')
    print('Chain block receipts',len(blocks),'reserve updates',len(events), 'market',POOL)


if __name__=='__main__':
    main()
