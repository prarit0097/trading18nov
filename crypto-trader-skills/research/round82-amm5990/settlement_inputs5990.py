import json

import acquire5990 as chain


ROUTER='0x7a250d5630b4cf539739df2c5dacb4c659f2488d'
QUOTE_BLOCK, FILL_BLOCK=24_565_508,24_565_509
COMPETITOR='0x2922878abb6d7f8a1248081fb916ff28ce22ba34d72976b4ef97c79d7562f184'


def main():
    calls={}
    call_head='0x1f00ca74'
    fields=(10**18,64,2,int(chain.USDT,16),int(chain.WETH,16))
    args=call_head+''.join(f'{i:064x}' for i in fields)
    for height in (QUOTE_BLOCK,FILL_BLOCK,FILL_BLOCK+1):
        block=chain.rpc_call('eth_getBlockByNumber',[hex(height),False])
        obs=chain.rpc_call('eth_call',[{'to':ROUTER,'data':args},hex(height)])
        calls[str(height)]={'header':{k:block[k] for k in ('number','timestamp','hash','parentHash','baseFeePerGas','gasUsed','gasLimit')},
                            'router_exact_out_words':[int(obs[i:i+64],16) for i in range(2,len(obs),64)]}
    tx=chain.rpc_call('eth_getTransactionReceipt',[COMPETITOR])
    out={'router_address':ROUTER,'path':[chain.USDT,chain.WETH],'blocks':calls,
         'repricing_transaction':{k:tx[k] for k in ('transactionHash','blockHash','blockNumber','gasUsed','effectiveGasPrice','status','transactionIndex')},
         'pool_sync_log':next(log for log in tx['logs'] if log['address'].lower()==chain.POOL and log['topics'][0]==chain.SYNC)}
    (chain.ROOT/'settlement-inputs5990.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
    print('Verified router view quotes',[(key,data['router_exact_out_words'][2]) for key,data in calls.items()])
    print('Observed block same-pool repricing gas rate wei',int(tx['effectiveGasPrice'],16))


if __name__=='__main__':
    main()
