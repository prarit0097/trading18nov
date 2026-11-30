'use strict'
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const zlib = require('node:zlib')
const assert = require('node:assert/strict')
const crypto = require('node:crypto')
const nativeProcess = require('node:process')
const engine = require('./fmz-wasm-engine.cjs')

const here = name => path.join(__dirname, name)
const sha = name => crypto.createHash('sha256').update(fs.readFileSync(here(name))).digest('hex')

function replay(job) {
  const requests = []
  global.__offlineProbe = text => {
    const url = new URL(text)
    const query = url.searchParams
    assert.equal(url.origin + url.pathname, 'https://q.fmz.com/data/history')
    assert.ok(['Futures_OKCoin', 'Futures_OKX'].includes(query.get('eid')), text)
    assert.equal(query.get('symbol'), 'ETH_USD.quarter', text)
    const period = +query.get('period')
    assert.ok([60_000, 900_000, 1_800_000, 86_400_000].includes(period), text)
    const from = +query.get('from') * 1000
    const to = +query.get('to') * 1000
    const buckets = new Map()
    const offset = to % period
    for (const [time, open, high, low, close, volume] of job.data) {
      const start = Math.floor((time - offset) / period) * period + offset
      if (start < from || start + period > to + 60_000) continue
      const existing = buckets.get(start)
      if (existing) {
        existing[2] = Math.max(existing[2], high)
        existing[3] = Math.min(existing[3], low)
        existing[4] = close
        existing[5] += volume
        existing[6] += 1
      } else {
        buckets.set(start, [start, open, high, low, close, volume, 1])
      }
    }
    const data = Array.from(buckets.values()).filter(row => row[6] === period / 60_000).map(row => row.slice(0, 6))
    assert.ok(data.length, text)
    requests.push([from, to, data.length, query.get('event'), period])
    return JSON.stringify({ schema: job.schema, detail: job.detail, data })
  }
  const format = stamp => new Date(stamp).toISOString().replace('T', ' ').replace('.000Z', ' +0000')
  const ctx = engine.VCtx({
    start: format(job.begin),
    end: format(job.end),
    period: '30m',
    basePeriod: '1m',
    exchanges: [{ eid: 'Futures_OKCoin', currency: 'ETH_USD', balance: 0, stocks: 1.6, fee: [0.02, 0.05] }],
  })
  const scope = ctx.scope
  const exchange = scope.exchange
  const clock = () => scope.Date.now()
  assert.equal(clock(), job.begin)
  const contract = exchange.SetContractType
  const direction = exchange.SetDirection
  let side
  let tick
  const bindings = []
  const actions = []
  const conditions = []
  const latest = {}
  const logs = []
  const originalTicker = exchange.GetTicker
  exchange.GetTicker = (...args) => {
    const result = originalTicker(...args)
    tick = [result.Time, result.Buy, result.Sell, result.Last]
    return result
  }
  const originalRecords = exchange.GetRecords
  exchange.GetRecords = timeframe => {
    const result = originalRecords(timeframe)
    const current = result.at(-1)
    const length = result.length
    const prior = result.slice(-(timeframe === scope.PERIOD_D1 ? 6 : 21), -1)
    latest[timeframe] = [length, current.Time, Math.max(...prior.map(r=>r.High)), Math.min(...prior.map(r=>r.Low))]
    return result
  }
  exchange.SetContractType = type => {
    const result = contract(type)
    bindings.push(result)
    assert.equal(result.InstrumentID, job.detail.alias)
    assert.equal(result.VolumeMultiple, 10)
    return result
  }
  exchange.SetDirection = which => {
    side = which
    return direction(which)
  }
  for (const method of ['Buy', 'Sell', 'CancelOrder']) {
    const original = exchange[method]
    exchange[method] = (...args) => {
      const before = clock()
      const result = original(...args)
      actions.push([before, clock(), method, side, args, result, tick])
      return result
    }
  }
  const sleep = scope.Sleep
  scope.Sleep = ms => {
    conditions.push([clock(), scope.status, scope.dhigh, scope.dlow, scope.mhigh, scope.mlow, latest[scope.PERIOD_D1], latest[scope.PERIOD_M30]])
    return sleep(ms)
  }
  const log = scope.Log
  scope.Log = (...args) => {
    logs.push([clock(), ...args])
    return log(...args)
  }
  Object.assign(scope, { Interval: 10, dnum: 5, mnum: 20, initRatio: 0.5 })
  let stop
  try {
    vm.runInNewContext(job.source + '\nmain();', scope, {
      timeout: 200_000, filename: 'FMZ-4910.js',
      contextCodeGeneration: { strings: false, wasm: false },
    })
  } catch (error) {
    stop = String(error.stack || error).split('\n').slice(0, 4).join('\n')
  }
  const raw = ctx.Join()
  const result = typeof raw === 'string' ? JSON.parse(raw) : raw
  return { requests, bindings, actions, conditions, logs, stop, result }
}

setTimeout(() => {
  try {
    const input = 'r52-4910-quarter-input.json.gz'
    assert.equal(sha(input), '60d991977fcb9dd6355bf8ab9ca3f8626db9789690b89d81287b4d3719842426')
    assert.equal(sha('fmz-wasm-engine.cjs'), '10759660cb8d8979176908703326e8e2a83d9f25edc31e11e0b22330f7d3b483')
    const job = JSON.parse(zlib.gunzipSync(fs.readFileSync(here(input))))
    assert.equal(crypto.createHash('sha256').update(job.source).digest('hex'), job.raw_source_sha256)
    const receipt = replay(job)
    receipt.input_sha256 = sha(input)
    receipt.worker_sha256 = sha(path.basename(__filename))
    fs.writeFileSync(here(nativeProcess.argv[2]), zlib.gzipSync(JSON.stringify(receipt)))
  } catch (error) {
    fs.writeFileSync(here('r52-4910-error.txt'), String(error.stack || error))
    nativeProcess.exitCode = 1
  }
}, 500)
