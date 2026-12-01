'use strict'
const { createHash } = require('node:crypto')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const assert = require('node:assert/strict')
const archive = path.join(__dirname, 'archive')
const STOP = Symbol('bounded diagnostic clock')
const sha = body => createHash('sha256').update(body).digest('hex')
const load = name => fs.readFileSync(path.join(archive, name), 'utf8')

function readSource(name, docHash, scriptHash) {
  const document = load(name)
  assert.equal(sha(document), docHash)
  const script = document.match(/^\x60{3}[^\n]*\n([\s\S]+?)^\x60{3}/m)[1]
  assert.equal(sha(script), scriptHash)
  const settings = {}
  for (const m of document.matchAll(/^\|([A-Za-z]+)\|([^|]+)\|[^|]+\|$/gm)) {
    settings[m[1]] = Number.isNaN(Number(m[2])) ? m[2] : Number(m[2])
  }
  return { script, settings, docHash, scriptHash }
}
const old = readSource('first.md', '6c6ffe6dfcf7624a18226e0756e3e10ac66d64d202cfe979f64beeb59ccad43f',
  '9daec036d2cf298ad92e8168813d3af264424ae1f8ddf51d3bb420f0da1fbee6')
const current = readSource('last.md', 'bdaffc6f2dbb3fba2ebfd9877a4ef80fa3310c550d4b17e7881f3b0470932ae4',
  '55a898d77daaf0ea41f7cc80643dce24fbcd37ec798a064dcc2c5ec6df3494c3')
const intermediate = readSource('reintroduced.md', '55d6cb3834635f3950579977e27cffd9109b60a4f386e9965c1606b179b1c185',
  current.scriptHash)
assert.equal(intermediate.script, current.script)
assert.equal(old.settings.Amount, 10)
assert.equal(old.settings.HoldAmount, 100)
assert.equal(old.settings.CoverAmount, 2)
assert.doesNotMatch(old.script, /\bCoverAmount\b|post_?only|closelong|closeshort/i)
assert.equal(old.settings.CoverTime, 60)
assert.equal(current.settings.MaxAmount, 1000)
assert.equal(old.settings.Url, current.settings.Url)

function runOld(mode) {
  const cap = mode === 'cap-and-empty-position'
  const guide = mode === 'publisher-status-control'
  const end = cap ? 302 : 2
  const history = []
  const active = new Map()
  const status = new Map()
  let tick = 0
  let position = cap ? 100 : 0
  let nextId = 1
  let direction = null
  let latestBids = 10859
  const expectedAsk = guide ? 9263 : 10860
  function request(kind, price, quantity) {
    assert.equal(kind, direction)
    const rejects = guide || (!cap && tick === 1 && kind === 'buy')
    const row = { tick, time_ms: tick * 2000, kind, price, quantity,
                  accepted: !rejects, id: rejects ? null : nextId++ }
    history.push(row)
    assert.equal(quantity, 10)
    if (!rejects) active.set(row.id, row)
    return row.id
  }
  const exchange = {
    IO: (op, url) => {
      assert.equal(op, 'base')
      assert.equal(url, 'https://api.testnet.fmex.com')
    },
    SetContractType: type => assert.equal(type, 'swap'),
    SetMarginLevel: x => assert.equal(x, 0),
    GetOrders: () => [...active.keys()].map(id => ({ Id: id })),
    GetPosition: () => {
      history.push({ tick, kind: 'position', amount: position })
      return position > 0 ? [{ Amount: position, Type: 0 }] : []
    },
    GetTicker: () => {
      latestBids = guide ? 9261.5 : 10859 - (tick > 0 ? 1 : 0)
      return { Buy: latestBids, Sell: expectedAsk }
    },
    GetAccount: () => ({ Info: { data: { BTC: [1, 0, 0] } } }),
    SetDirection: op => { direction = op },
    Buy: (price, quantity) => request('buy', price, quantity),
    Sell: (price, quantity) => request('sell', price, quantity),
    CancelOrder: id => {
      const didCancel = active.delete(id)
      history.push({ tick, kind: 'cancel', id, didCancel })
      return didCancel
    },
  }
  const context = vm.createContext({
    ...old.settings, exchange, Date: { now: () => 1000000 + tick * 2000 },
    _C: f => f(), _N: (x, n) => Number(x.toFixed(n)), LogProfit: () => null,
    LogStatus: text => {
      const parsed = JSON.parse(text.split('\n').at(-1))
      status.set(tick, { cached_exposure: parsed.pos, raw_status: parsed, active: [...active.values()].map(x => x.kind) })
    },
    Sleep: delay => {
      assert.equal(delay, 2000)
      if (tick === end) throw STOP
      if (cap && tick === 0) {
        const buy = [...active.values()].find(x => x.kind === 'buy')
        assert.equal(buy.quantity, 10)
        active.delete(buy.id)
        position += buy.quantity
        history.push({ tick, kind: 'fixture delayed fill', quantity: 10, resulting_position: position })
      }
      if (cap && tick === 31) {
        position = 0
        history.push({ tick, kind: 'fixture external flatten', position })
      }
      tick++
    },
  }, { codeGeneration: { strings: false, wasm: false } })
  vm.runInContext(old.script, context, { timeout: 1000 })
  assert.throws(() => vm.runInContext('main()', context, { timeout: 1000 }), e => e === STOP)
  const markers = cap ? [0, 1, 30, 31, 62, 299, 300, 301, 302] : [0, 1, 2]
  if (cap) {
    assert.equal(status.get(0).cached_exposure, 100)
    assert.equal(status.get(30).cached_exposure, 100)
    assert.equal(status.get(31).cached_exposure, 110)
    assert.equal(status.get(62).cached_exposure, 110)
    assert.ok(history.some(x => x.tick === 62 && x.kind === 'position' && x.amount === 0))
    assert.equal(status.get(300).cached_exposure, 110)
    assert.equal(status.get(301).cached_exposure, 0)
    assert.deepEqual(history.filter(x => x.kind === 'buy').map(x => x.tick), [0, 1, 302])
    assert.ok(history.filter(x => x.kind === 'sell').every(x => x.quantity === 10))
  } else if (guide) {
    const expected = { buyId: 0, buyPrice: 9261.5, buyAmount: 10, sellId: 0, sellPrice: 9263, sellAmount: 10, pos: 0 }
    assert.deepEqual(status.get(0).raw_status, expected)
    assert.deepEqual(status.get(2).raw_status, expected)
    assert.deepEqual(status.get(2).active, [])
    assert.deepEqual(history.filter(x => x.kind === 'buy' || x.kind === 'sell').map(x => [x.tick, x.accepted]), [[0, false], [0, false]])
  } else {
    const attempts = history.filter(x => x.kind === 'buy')
    assert.deepEqual(attempts.map(x => [x.tick, x.accepted]), [[0, true], [1, false]])
    const failed = history.indexOf(attempts[1])
    assert.deepEqual(history[failed + 1], { tick: 1, kind: 'cancel', id: attempts[0].id, didCancel: true })
    assert.deepEqual(status.get(2).active, ['sell'])
  }
  return { mode, events: history, decisions: markers.map(x => ({ tick: x, ...status.get(x) })) }
}

function runNew(rev) {
  const calls = []
  const record = (op, value) => { calls.push({ op, ...(value === undefined ? {} : { value }) }) }
  const exchange = {
    SetBase: url => record('SetBase', url), GetName: () => 'Futures_FMex',
    SetContractType: name => record('SetContractType', name),
    SetMarginLevel: level => record('SetMarginLevel', level),
    GetAccount: () => { record('GetAccount'); return { Info: { data: { BTC: [1, 0, 0] } } } },
    GetOrders: () => { record('GetOrders'); return [] },
    GetPosition: () => { record('GetPosition'); return [] },
    GetRecords: period => { record('GetRecords', period); return [{ Volume: 100 }] },
    Buy: () => assert.fail('Published code reached an order unexpectedly'),
    Sell: () => assert.fail('Published code reached an order unexpectedly'),
  }
  const store = new Map()
  const vmctx = vm.createContext({
    ...rev.settings, exchange, _D: () => '2020-09-25 15:34:00',
    _N: (x, n) => Number(x.toFixed(n)), _G: (...args) => args.length === 2 ? store.set(...args) : store.get(args[0]),
    Log: () => null, Sleep: () => assert.fail('Unexpected continuation'), LogProfit: () => null,
  }, { codeGeneration: { strings: false, wasm: false } })
  vm.runInContext(rev.script, vmctx, { timeout: 1000 })
  let exception
  try { vm.runInContext('main()', vmctx, { timeout: 1000 }) } catch(error) {
    exception = { type: error.name, message: error.message }
  }
  assert.deepEqual(exception, { type: 'ReferenceError', message: 'calcDepth is not defined' })
  assert.ok(calls.some(x => x.op === 'GetRecords' && x.value === 60))
  const bindingFacts = vm.runInContext(
    '[typeof Amount, typeof depth, typeof CoverProfit, typeof nowPeriod, typeof calcDepth, typeof coverPosition, typeof calcEfficiency]',
    vmctx, { timeout: 1000 }
  )
  assert.deepEqual(Array.from(bindingFacts), ['undefined','undefined','undefined','undefined','undefined','function','function'])
  assert.equal((rev.script.match(/\bcoverPosition\(/g) || []).length, 1)
  assert.equal((rev.script.match(/\bcalcEfficiency\(/g) || []).length, 1)
  for (const setting of ['Fee', 'CoverCost', 'PeriodTradeBack', 'MaxAmount']) {
    assert.ok(!new RegExp('\\b' + setting + '\\b').test(rev.script))
  }
  return { document_sha256: rev.docHash, script_sha256: rev.scriptHash, calls, exception,
           undefined_runtime_names: ['Amount','depth','CoverProfit','nowPeriod','calcDepth'],
           declared_but_never_invoked: ['coverPosition','calcEfficiency'],
           published_unused_settings: ['Fee', 'CoverCost', 'PeriodTradeBack', 'MaxAmount'] }
}

const adapter = load('legacy-adapter.go')
const absent = ['GetFutureOrders','GetFutureOrder','GetContractValue','GetFee','GetTrades','GetHistoricalFunding']
for (const method of absent) {
  assert.match(adapter, new RegExp('func \\(fm \\*FMexSwap\\) ' + method + '\\([^\\n]+\\{\\s*panic\\("not support"\\)'))
}
const oldA = runOld('cap-and-empty-position')
const oldB = runOld('failed-replacement-cancels-previous')
const newA = runNew(intermediate)
const newB = runNew(current)
assert.deepEqual(newA.calls, newB.calls)
const output = {
  scope: 'Source-executed structural controls. The third control uses the two quotes shown in the runtime guide; placement rejections are hypothetical. The other scenarios use synthetic prices, position, fills and acceptances. None supports realized P&L or reward settlement.',
  earlier_defaults: old.settings, earlier_script_sha256: old.scriptHash,
  earlier_cases: [oldA, oldB, runOld('publisher-status-control')],
  later_defaults: current.settings, later_cases: [newA, newB],
  public_goex_adapter_unsupported_queries: absent,
}
fs.writeFileSync(process.argv[2] || 'runtime358.json', JSON.stringify(output, null, 2) + '\n')
console.log('Earlier cap, stale empty-position branch and rejected requote controls passed. The two later publisher revisions both stop before submitting orders.')
