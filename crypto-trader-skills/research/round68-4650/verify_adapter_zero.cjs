'use strict'
const assert = require('node:assert/strict')
const fs = require('node:fs')
const crypto = require('node:crypto')
const vm = require('node:vm')

const template = fs.readFileSync('fmz-native-current.js', 'utf8')
const cfg = {
  PD_LONG: 0, PD_SHORT: 1, PD_LONG_YD: 2, PD_SHORT_YD: 3,
  ORDER_TYPE_BUY: 0, ORDER_TYPE_SELL: 1, SyncTime: 1,
  ContractType: 'swap', SlideTick: 2, MarginLevel: 5, ZPrecision: 1,
  XPrecision: 3, MaxAmountOnce: 500, MaxRetry: 1, SyncDelay: 0,
  RunMode: 0, TradeAmount: 1, MinLot: 0.001, MinStock: 0.001,
  AutoRecover: false,
}
function exercise(initial, method, quantity, isVirtual) {
  const pos = amount => ({
    ContractType: 'swap', Symbol: 'BTC_USDT.swap', Type: amount > 0 ? 0 : 1,
    Amount: Math.abs(amount), Price: 19999.8, FrozenAmount: 0, Profit: 0,
    Margin: 100, MarginLevel: 5,
  })
  let signedPosition = initial
  let direction
  const issued = []
  const properties = new Map()
  const venue = {
    GetName: () => 'Futures_Binance',
    GetCurrency: () => 'BTC_USDT',
    SetContractType: () => ({ InstrumentID: 'swap' }),
    SetMarginLevel: () => undefined,
    GetAccount: () => ({
      Balance: 0, Stocks: 50000, FrozenBalance: 0, FrozenStocks: 0,
    }),
    GetPosition: () => signedPosition === 0 ? [] : [pos(signedPosition)],
    GetPositions: () => signedPosition === 0 ? [] : [pos(signedPosition)],
    GetDepth: () => ({
      Bids: [{ Price: 20000, Amount: 5 }],
      Asks: [{ Price: 20000.1, Amount: 5 }],
    }),
    GetOrders: () => [],
    GetOrder: id => {
      const fill = issued[id - 1]
      return { DealAmount: fill.quantity, AvgPrice: fill.price }
    },
    SetDirection: value => { direction = value },
    Sell: (price, quantity) => {
      assert(['sell', 'closebuy'].includes(direction))
      issued.push({ direction, price, quantity })
      signedPosition = Number((signedPosition - quantity).toFixed(9))
      return issued.length
    },
    Buy: (price, quantity) => {
      assert(['buy', 'closesell'].includes(direction))
      issued.push({ direction, price, quantity })
      signedPosition = Number((signedPosition + quantity).toFixed(9))
      return issued.length
    },
  }
  const context = vm.createContext({
    ...cfg, $: {}, exchange: venue,
    _C: (f, ...args) => f(...args),
    _G: (key, ...v) => v.length ? properties.set(key, v[0]) : properties.get(key),
    _T: s => s.split('|').at(-1),
    _D: () => '2023-02-09 20:00:00',
    _N: (v, p = 8) => Number(v.toFixed(p)),
    IsVirtual: () => isVirtual,
    Log: () => {},
    Sleep: () => {},
    GetLastError: () => '',
    probeMethod: method, probeQuantity: quantity,
  })
  vm.runInContext(template, context, { timeout: 1000, filename: 'fmz-native-current.js' })
  const settings = vm.runInContext('$.GetTradeArgs()', context, { timeout: 1000 })
  let result = null
  let error = null
  try {
    result = vm.runInContext('$.NewTradeManager()[probeMethod](probeQuantity)', context, { timeout: 1000 })
  } catch (err) {
    error = String(err)
  }
  return { isVirtual, initial, method, quantity, ending: signedPosition, issued, error, settled_quantity: result?.amount ?? null, min_qty: settings.minQty }
}

const cases = []
for (const isVirtual of [true, false]) {
  for (const [initial, method, quantity] of [
    [0, 'OpenShort', 0],
    [0.02, 'OpenShort', 0],
    [0.02, 'OpenShort', 0.01],
    [0.02, 'CloseLong', 0],
    [0.02, 'CloseLong', 0.01],
    [0, 'OpenShort', 0.01],
    [-0.02, 'CloseShort', 0],
    [-0.02, 'CloseShort', 0.01],
  ]) {
    const receipt = exercise(initial, method, quantity, isVirtual)
    if (method === 'OpenShort' && initial > 0) {
      assert.match(receipt.error, /opposite position/)
      assert.equal(receipt.issued.length, 0)
      assert.equal(receipt.ending, initial)
    } else if (quantity === 0) {
      assert.equal(receipt.error, null)
      assert.equal(receipt.issued.length, 0)
      assert.equal(receipt.ending, initial)
    } else {
      assert.equal(receipt.error, null)
      assert.equal(receipt.issued.length, 1)
      assert.equal(receipt.issued[0].quantity, quantity)
      assert.equal(receipt.settled_quantity, quantity)
    }
    cases.push(receipt)
  }
}
const hash = value => crypto.createHash('sha256').update(value).digest('hex')
const payload = {
  adapter_source_url: 'https://www.fmz.com/strategy/358374',
  adapter_template_id: 358374,
  adapter_publisher: 'Zero',
  adapter_last_modified: '2026-10-10 19:49:04',
  source_normalized_sha256: hash(template.replaceAll('\r\n', '\n')),
  cases,
}
fs.writeFileSync('adapter-zero-receipt.json', JSON.stringify(payload, null, 2) + '\n')
console.log(JSON.stringify({cases: cases.length, valid: true, normalized_sha256: payload.source_normalized_sha256}))
