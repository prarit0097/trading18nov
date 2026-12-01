'use strict'
const fs = require('node:fs')
const vm = require('node:vm')
const assert = require('node:assert/strict')
const crypto = require('node:crypto')
const inputPath = process.argv[2]
const outputPath = process.argv[3]
const input = fs.readFileSync(inputPath)
const sha = data => crypto.createHash('sha256').update(data).digest('hex')
const pin = '15796d64a8ac503d51cc215f13c64e8ac0201746b10817f1b7e3133625634f6f'
assert.equal(sha(input), pin)
const source = input.toString('utf8').match(/\x60{3} javascript\r?\n([\s\S]*?)\r?\n\x60{3}/)[1]
const native = source.split(/\r?\n/).map(s => s.trimEnd()).join('\n').trim()
assert.equal(sha(native), '89881d651795063dcd41ddeb2289c588cc115fe679cb98878bf0b8ba5d29d4df')
const expiry = Date.UTC(2019, 10, 1, 8)
const old = 'ETH-USD-191101'
const next = 'ETH-USD-191108'

function exercise(hasUnrelatedPosition) {
  let clock = expiry - 60_000
  let phase = 0
  let spot = 3
  let cash = 10_000
  let oldContracts = 0
  let nextContracts = hasUnrelatedPosition ? 256 : 0
  let alias = null
  let direction = null
  const messages = []
  const activity = []
  const fills = new Map()
  const binding = () => clock < expiry ? old : next
  const currentPrice = isFuture => {
    if (!isFuture) return 2000
    return [1960, 2010, 2000][phase]
  }
  function send(isFuture, method, price, amount) {
    assert.ok(price > 0 && amount > 0)
    const contract = isFuture ? alias : 'ETH-USDT'
    if (!isFuture) {
      const change = method === 'Buy' ? amount : -amount
      spot += change
      cash -= change * price
    } else if (contract === old && direction === 'buy' && method === 'Buy') {
      oldContracts += amount
    } else if (contract === next && direction === 'closebuy' && method === 'Sell') {
      assert.ok(nextContracts >= amount)
      nextContracts -= amount
    } else {
      assert.fail(JSON.stringify({ contract, direction, method }))
    }
    const id = fills.size + 1
    activity.push({ kind: 'Order', phase, time: clock - expiry, contract, direction: isFuture ? direction : null, method, price, amount })
    fills.set(id, { Status: 1, Type: method === 'Buy' ? 0 : 1, Amount: amount, DealAmount: amount, Price: price })
    return id
  }
  function adapter(isFuture) {
    return {
      GetName: () => isFuture ? 'Futures_OKCoin' : 'OKEX',
      GetCurrency: () => isFuture ? 'ETH_USD' : 'ETH_USDT',
      GetQuoteCurrency: () => isFuture ? 'USD' : 'USDT',
      GetAccount: () => isFuture ? { Stocks: 3, Balance: 0 } : { Stocks: spot, Balance: cash },
      GetTicker: () => ({ Last: currentPrice(isFuture) }),
      GetDepth: () => ({
        Bids: [{ Price: currentPrice(isFuture) - .01, Amount: 1000 }],
        Asks: [{ Price: currentPrice(isFuture) + .01, Amount: 1000 }],
      }),
      GetOrders: () => [],
      GetOrder: id => fills.get(id),
      SetContractType: name => {
        assert.equal(name, 'this_week')
        alias = binding()
        activity.push({ kind: 'Bind', phase, time: clock - expiry, name, contract: alias })
      },
      SetMarginLevel: level => assert.equal(level, 10),
      SetDirection: name => { direction = name },
      GetPosition: () => {
        const amount = clock < expiry ? oldContracts : nextContracts
        activity.push({ kind: 'Positions', phase, time: clock - expiry, contract: alias, amount })
        return amount ? [{ Amount: amount, FrozenAmount: 0, Price: currentPrice(true), Profit: 0, Type: 0, ContractType: alias }] : []
      },
      Buy: (price, amount) => send(isFuture, 'Buy', price, amount),
      Sell: (price, amount) => send(isFuture, 'Sell', price, amount),
    }
  }
  class Clock extends Date {
    constructor(...args) { super(...(args.length ? args : [clock])) }
    static now() { return clock }
  }
  const scope = vm.createContext({
    A: adapter(false), B: adapter(true), Date: Clock,
    _C: (fn, ...args) => fn(...args), _CDelay: () => null,
    _N: (amount, digits) => Number(amount.toFixed(digits)),
    Log: (...items) => messages.push({ phase, messages: items }),
    Sleep: ms => { clock += ms },
    HttpQuery: url => {
      assert.equal(url, 'https://api.coinmarketcap.com/v2/ticker/825/')
      return '{"data":{"quotes":{"USD":{"price":1}}}}'
    },
    ORDER_STATE_CLOSED: 1, ORDER_TYPE_BUY: 0, ORDER_TYPE_SELL: 1,
  }, { codeGeneration: { strings: false, wasm: false } })
  const call = expression => vm.runInContext(expression, scope, { timeout: 1000 })
  call(native)
  call('var p = ExchangProcessor.createNew(A,B); p.init_obj();')
  const snapshots = []
  function poll() {
    const raw = call('p.work(); p.logstatus')
    const rows = JSON.parse(raw.trim().slice(1, -1))
    snapshots.push({
      phase, exposure: { spot, oldContracts, nextContracts },
      counts: rows[1].rows[0][3], pending: rows[2].rows,
      positions: rows[4].rows,
    })
  }
  poll()
  assert.equal(oldContracts, 98)
  assert.equal(spot, 2.5)
  activity.push({ kind: 'FixtureExpiry', phase: 1, time: 0, contract: old, closedQuantity: oldContracts })
  oldContracts = 0
  clock = expiry + 60_000
  phase = 1
  poll()
  clock = expiry + 120_000
  phase = 2
  poll()
  assert.equal(snapshots[0].counts, '1/1/0')
  assert.deepEqual(snapshots[0].pending.map(row => row[1]), ['spot-sell', 'futures-buyup'])
  const after = activity.filter(item => item.kind === 'Order' && item.phase > 0)
  if (hasUnrelatedPosition) {
    assert.equal(snapshots[1].counts, '1/1/0')
    assert.equal(snapshots[1].pending.length, 2)
    assert.deepEqual(after.map(x => [x.phase, x.contract, x.method, x.amount]), [
      [2, 'ETH-USDT', 'Buy', .5], [2, next, 'Sell', 98],
    ])
    assert.equal(nextContracts, 158)
  } else {
    assert.equal(snapshots[1].counts, '1/1/1')
    assert.equal(snapshots[1].pending.length, 0)
    assert.deepEqual(after.map(x => [x.phase, x.contract, x.method]), [[1, 'ETH-USDT', 'Buy']])
    assert.equal(after[0].amount, .5)
    assert.ok(messages.some(x => x.phase === 1 && /强平/.test(x.messages[0])))
  }
  assert.equal(spot, 3)
  return { hasUnrelatedPosition, activity, messages, snapshots }
}

const results = {
  source_sha256: pin,
  strategy_js_normalized_sha256: sha(native),
  scope: 'Two source-executed rollover controls with synthetic quotes, balances and fills. No historical trade P&L. The venue position scope and alias resolution in this diagnostic are explicit fixture inputs.',
  cases: [exercise(false), exercise(true)]
}
fs.writeFileSync(outputPath, JSON.stringify(results, null, 2) + '\n')
console.log('Rollover controls passed. Zero-position branch closed spot only; unrelated new maturity branch sent a 98-contract close against the next contract.')
