'use strict'
const fs = require('node:fs')
const path = require('node:path')
const zlib = require('node:zlib')
const vm = require('node:vm')
const assert = require('node:assert/strict')
const process = require('node:process')
const engine = require('./fmz-wasm-engine.cjs')
const read = name => fs.readFileSync(path.join(__dirname, name))
const start = Date.parse('2019-09-01T01:00:00Z')
setTimeout(() => {
  try {
    const tape = JSON.parse(zlib.gunzipSync(read('round45-5094-input.json.gz'))).tape
    const buckets = new Map()
    for (const row of tape) {
      const time = Math.floor(row[0] / 60000000) * 60000
      if (time < start - 3600000 || time > start + 3600000) continue
      const price = row[5]
      const volume = row[6]
      const bar = buckets.get(time)
      if (bar) {
        bar[2] = Math.max(bar[2], price)
        bar[3] = Math.min(bar[3], price)
        bar[4] = price
        bar[5] += volume
      } else {
        buckets.set(time, [time, price, price, price, price, volume])
      }
    }
    global.__offlineProbe = input => {
      const url = new URL(input)
      const q = url.searchParams
      assert.equal(url.origin + url.pathname, 'https://q.fmz.com/data/history')
      assert.equal(q.get('symbol'), 'BTC_USDT')
      assert.equal(q.get('eid'), 'Binance')
      assert.equal(q.get('period'), '60000')
      const [from, to] = [+q.get('from') * 1000, +q.get('to') * 1000]
      return JSON.stringify({
        schema: ['time', 'open', 'high', 'low', 'close', 'vol'],
        detail: {
          symbol: 'BTC_USDT', alias: 'BTCUSDT', eid: 'Binance',
          baseCurrency: 'BTC', basePrecision: 8, quoteCurrency: 'USDT', quotePrecision: 2,
          minQty: .00001, maxQty: 1000, minNotional: 5, maxNotional: 100000000,
          priceTick: .01, volumeTick: .00001,
        },
        data: Array.from(buckets.values()).filter(r => from <= r[0] && r[0] <= to),
      })
    }
    const setting = {
      start: '2019-09-01 01:00:00 +0000', end: '2019-09-01 01:10:00 +0000',
      period: '1m', basePeriod: '1m',
      exchanges: [{ eid: 'Binance', currency: 'BTC_USDT', balance: 10000, stocks: 1.6, fee: [.25,.25] }],
    }
    const ctx = engine.VCtx(setting)
    const input = [9566.235, 9516.235, 9466.235, 9516.236, 9516.234, 9566.225, 9566.245, 9566.255, 9566.265]
    const scope = ctx.scope
    const exchange = scope.exchange
    const ticker = exchange.GetTicker()
    const submissions = input.map(price => [price, exchange.Buy(price, .1)])
    const orders = exchange.GetOrders()
    fs.writeFileSync(path.join(__dirname, process.argv[2]), JSON.stringify({ ticker, submissions, orders })+'\n')
    ctx.Join()
  } catch (error) {
    fs.writeFileSync(path.join(__dirname, 'precision-error.txt'), String(error.stack || error))
    process.exitCode = 1
  }
}, 400)
