from hashlib import sha256
from pathlib import Path
from bs4 import BeautifulSoup
import ast
import json

p = Path(__file__).resolve().parent
receipts = json.loads((p / 'source-receipts.json').read_bytes())
source_hash = 'aa44c3f467a23427ddf05ede88bbd3d8d4740a4f838e220c6c37a974c7b97fc8'
publisher_names = ['publisher-20200810042834', 'publisher-20201023044529', 'publisher-20210413153555']
issuer_names = ['futures-api-20200510231243', 'futures-api-20200613014232']

def checked_page(name):
    data = (p / f'{name}.html').read_bytes()
    assert len(data) == receipts[name]['bytes']
    assert sha256(data).hexdigest() == receipts[name]['sha256']
    return BeautifulSoup(data, 'html.parser')

def section(page, anchor):
    heading = page.find(id=anchor)
    content = []
    for sibling in heading.next_siblings:
        if getattr(sibling, 'name', '') in {'h1', 'h2', 'h3'}:
            break
        if getattr(sibling, 'name', ''):
            content.append(sibling.get_text(' ', strip=True))
    return ' '.join(content)

def table_row(page, anchor, name):
    heading = page.find(id=anchor)
    table = heading.find_next('table')
    for row in table.select('tr'):
        cells = [item.get_text(' ', strip=True) for item in row.select('td')]
        if cells and cells[0] == name:
            return cells[3]

publisher = {}
for name in publisher_names:
    page = checked_page(name)
    assert '汇链资本' in page.get_text(' ', strip=True)
    code = page.select_one('pre').get_text().strip()
    assert sha256(code.encode()).hexdigest() == source_hash
    funcs = {node.name: ast.get_source_segment(code, node)
             for node in ast.parse(code).body if isinstance(node, ast.FunctionDef)}
    assert "Version = '0.1.3'" in code and "symbols = trade_symbols + ['BTC']" in code
    assert 'ETH' not in code
    assert funcs['updateAccount'].count("'positionSide'") == 2
    assert "['positionSide'] == 'BOTH'" in funcs['updateAccount']
    assert "['positionSide'] != 'BOTH'" in funcs['updateAccount']
    assert funcs['updateAccount'].count('coin not in trade_symbols') == 2
    assert 'def updateStatus' in funcs['updateStatus']
    assert 'for i in range(len(trade_symbols))' in funcs['onTick']
    assert 'for i in range(len(trade_symbols))' in funcs['stopLoss']
    assert 'str_cmd = GetCommand()' in funcs['RunCommand']
    assert 'id = place_order(-1, abs(amount), symbol)' in funcs['RunCommand']
    assert 'CancelOrder' not in funcs['RunCommand']
    assert 'GetOrder' not in funcs['RunCommand']
    publisher[name] = {**receipts[name], 'executable_sha256':source_hash}

current = checked_page('public-publisher')
current_text = current.get_text(' ', strip=True)
assert '这个策略是需要开双向持仓模式吗' in current_text

issuer = {}
for name in issuer_names:
    page = checked_page(name)
    order_anchor = 'new-order-trade'
    position_side = table_row(page, order_anchor, 'positionSide')
    reply_mode = table_row(page, order_anchor, 'newOrderRespType')
    assert all(term in position_side for term in ('BOTH','One-way','LONG','SHORT','Hedge Mode','must be sent'))
    assert all(term in reply_mode for term in ('ACK','RESULT','default'))
    order_text = section(page, order_anchor)
    assert 'final FILLED result' in order_text
    assert 'executedQty' in order_text and 'orderId' in order_text
    user_event = section(page,'event-order-update')
    assert all(term in user_event for term in ('ORDER_TRADE_UPDATE','PARTIALLY_FILLED','FILLED','Order Last Filled Quantity','Order Filled Accumulated Quantity'))
    assert 'New field ps for' in page.get_text(' ', strip=True)
    trades = section(page,'account-trade-list-user_data')
    assert all(term in trades for term in ('orderId','realizedPnl','positionSide','commission','qty'))
    mode = section(page,'get-current-position-mode-user_data')
    assert 'dualSidePosition' in mode and 'One-way Mode' in mode and 'Hedge Mode' in mode
    issuer[name] = {
        **receipts[name],
        'documented_position_side_rule':position_side,
        'documented_order_response_mode':reply_mode,
        'may_confirm_fill_with_order_event_or_trade_record':True,
        'event_payload_example_includes_position_side':'Position Side' in user_event,
        'has_conditional_close_position_parameter': bool(table_row(page, order_anchor, 'closePosition')),
    }
assert not issuer[issuer_names[0]]['has_conditional_close_position_parameter']
assert issuer[issuer_names[1]]['has_conditional_close_position_parameter']

report = {
    'strategy_id':4426,
    'status':'pending',
    'author':'汇链资本',
    'published_runtime_version':'0.1.3',
    'publisher_captures':publisher,
    'issuer_api_captures':issuer,
    'issuer_mode_launch':'https://www.binance.com/en/support/announcement/detail/360041952611',
    'publisher_scope':'Three dated archives prove the pinned-equivalent release applies its configured trade list to owned positions, strategy trades and emergency close attempts, and uses BTC as the additional benchmark symbol. The dated pages expose no alternative author configuration that includes BTC or ETH.',
    'account_binding':'The executable consumes BOTH positions and ignores LONG or SHORT rows. Binance announced One-way as its original default on 2020-04-06 and had introduced optional Hedge Mode before this strategy was published. Actual account mode requires account evidence.',
    'manual_close_boundary':'The manual handler requests a signed-amount-derived market side without reading a position or confirming an execution. In one-way mode an actual opposite fill can reduce an existing net exposure, with equal filled quantity needed to flatten it. Hedge mode requires an explicit LONG or SHORT side at the venue. The exact FMZ translation, historical account mode, command and paired fills remain unverified.',
    'issuer_fill_boundary':'The May and June API captures establish ACK as default and a final FILLED market response for an explicit RESULT request. An order ID alone leaves the outcome open. Matching order-trade updates or user-trade records provide position side, executed quantities and linked identifiers. Example payloads are schema examples.',
    'results':[],
}
out = p / 'round113-4426-publisher-position-fill-boundary.json'
out.write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode())
print(sha256(out.read_bytes()).hexdigest(), out)


