from pathlib import Path
from bs4 import BeautifulSoup
from hashlib import sha256
import ast
import json

p=Path(__file__).resolve().parent
base=p.parent.parent
receipts=json.loads((p/'capture-receipts.json').read_bytes())
expected={
    'archive-sibling-1-20211016080227':'e251cafbbce8017dda22bc7a665384a491de503e593ab7c3a6a748f66a97f9d2',
    'archive-sibling-1-20220119035414':'e251cafbbce8017dda22bc7a665384a491de503e593ab7c3a6a748f66a97f9d2',
    'archive-sibling-2-20211016081619':'da1e57b2f2a7b29ac46643faa2dfeb6a43f8d3085809b92c6ca94a9c47900cb1',
    'archive-sibling-2-20220119040754':'ff0d068df84d1187ce8eea7e24796a2db36a968f06009aca16231374359228da',
}

def checked_page(name):
    data=(p/f'{name}.body').read_bytes()
    assert sha256(data).hexdigest()==receipts[name]['sha256']
    return BeautifulSoup(data,'html.parser')

def normalized(text):
    return '\n'.join(line.rstrip() for line in text.splitlines()).strip() + '\n'

def trade_path(tree):
    functions=[node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name.lower()=='trade']
    assert len(functions)==1
    return functions[0]

SHARED={
    'endpoint': "url = '/fapi/v1/order'",
    'timestamp': 'para += "&timestamp="+str(time.time() * 1000)',
    'handoff': 'go = exchange.Go("IO", "api", "POST", url, para)',
    'wait': 'ret = go.wait()',
}
nodes={key:ast.dump(ast.parse(statement).body[0],include_attributes=False) for key,statement in SHARED.items()}

def verify_trade_path(code,tif):
    tree=ast.parse(code)
    function=trade_path(tree)
    body={ast.dump(node,include_attributes=False) for node in ast.walk(function)}
    assert set(nodes.values()).issubset(body)
    assert f'&type=LIMIT&timeInForce={tif}' in ast.get_source_segment(code,function)
    placements=[node for node in ast.walk(tree) if isinstance(node,ast.Call)
                and isinstance(node.func,ast.Attribute)
                and isinstance(node.func.value,ast.Name)
                and node.func.value.id=='exchange'
                and node.func.attr in {'Buy','Sell','IO','Go'}
                and any(isinstance(item,ast.Constant) and item.value=='POST' for item in node.args)]
    assert len(placements)==1
    assert not any(
        isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute)
        and isinstance(node.func.value,ast.Name) and node.func.value.id=='exchange'
        and node.func.attr in {'Buy','Sell'}
        for node in ast.walk(tree))

original_raw=(base/'round102'/'equity4629'/'fmz-20211016.html').read_bytes()
assert sha256(original_raw).hexdigest()=='d46c7de93c57d7fc506f96ca817f69559363fefc0fc1d7ea6e78fd76d1e1ecff'
original=BeautifulSoup(original_raw,'html.parser').select_one('pre').get_text().strip()
assert sha256(normalized(original).encode()).hexdigest()=='a9dec930fa8c870d83c910634c0114186268f304cea063b4d7ce633cc2d6c87f'
assert normalized(checked_page('index').select_one('pre').get_text())==normalized(original)
verify_trade_path(original,'IOC')

analogs={}
for name,expected_hash in expected.items():
    page=checked_page(name)
    assert 'XMaxZone' in page.get_text(' ',strip=True)
    source=page.select_one('pre').get_text().strip()
    assert sha256(source.encode()).hexdigest()==expected_hash
    verify_trade_path(source,'GTC')
    analogs[name]={**receipts[name],'source_sha256':expected_hash}

comment_page=checked_page('archive-sibling-2-20211016081619')
comment_rows=[row.get_text(' ',strip=True) for row in comment_page.select('p')]
author_rows=[row for row in comment_rows if row.startswith('XMaxZone')]
assert any('367613' in row and '实盘测试地址' in row for row in author_rows)
assert any('trx' in row.lower() for row in author_rows)
assert any('-2019' in row and 'Margin is insufficient' in row and '实盘跑了一下' in row for row in comment_rows)
public_shell=checked_page('sibling-2-live')
assert 'this page requires javascript' in public_shell.get_text(' ',strip=True).lower()
assert not any(row.get('capture') for name,row in receipts.items() if name.startswith('lookup-sibling-2-live'))
assert str(1635724965.0*1000)=='1635724965000.0'

report={
    'strategy_id':4629,
    'status':'pending',
    'shared_order_dispatch':SHARED,
    'original_time_in_force':'IOC',
    'sibling_time_in_force':'GTC',
    'sibling_authored_archives':analogs,
    'dated_sibling_live_comment':'The October 16 2021 grid capture preserves the author’s link to a public live test, the author’s statement that he tested TRX, and a user-reported Binance insufficient-margin rejection during a live ETH run. These are contemporary statements about the related grid strategy.',
    'inference':'The source-linked sibling testimony supports the possibility that production FMZ submitted the shared helper’s request far enough for a venue business rule. The exact executed revision and signed wire data are unavailable, so the evidence cannot establish replacement, normalization, duplication or forwarding of the timestamp in #4629.',
    'public_live_link':receipts['sibling-2-live'],
    'public_live_record_boundary':'The current anonymous live link returns an application shell without visible order or fill data. Three date-specific Wayback availability checks found no capture.',
    'remaining':['Exact production FMZ signed request or versioned connector implementation.', 'The original admitted #4629 orders, both fills and account startup.'],
    'results':[],
}
out=p/'round114-4629-same-author-live-handoff.json'
out.write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode())
print(sha256(out.read_bytes()).hexdigest(),out)

