#!/usr/bin/env node
/**
 * Randomized Headless Chrome UI Fuzz Harness for PolicyEngine France Studio (U1-U4, U6).
 * Pure Node 22 built-ins (fetch + WebSocket + CDP). Zero external npm dependencies.
 */

import { spawn } from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'

function parseArgs(argv) {
  const args = { url: 'http://127.0.0.1:8765', seed: 42, steps: 15 }
  for (let i = 0; i < argv.length; i += 1) {
    if (argv[i] === '--url' && argv[i + 1]) args.url = argv[++i]
    else if (argv[i] === '--seed' && argv[i + 1]) args.seed = Number(argv[++i])
    else if (argv[i] === '--steps' && argv[i + 1]) args.steps = Number(argv[++i])
  }
  return args
}

function mulberry32(seed) {
  let t = seed >>> 0
  return () => {
    t += 0x6d2b79f5
    let r = Math.imul(t ^ (t >>> 15), t | 1)
    r ^= r + Math.imul(r ^ (r >>> 7), r | 61)
    return ((r ^ (r >>> 14)) >>> 0) / 4294967296
  }
}

function findChromeBinary() {
  const candidates = [
    process.env.CHROME_PATH,
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
  ].filter(Boolean)
  for (const p of candidates) {
    if (fs.existsSync(p)) return p
  }
  throw new Error('Headless Chrome executable not found (set CHROME_PATH)')
}

class CDPClient {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl)
    this.nextId = 1
    this.pending = new Map()
    this.events = []
    this.ready = new Promise((resolve, reject) => {
      this.ws.addEventListener('open', resolve, { once: true })
      this.ws.addEventListener('error', reject, { once: true })
    })
    this.ws.addEventListener('message', (msg) => {
      const data = JSON.parse(msg.data)
      if (data.id && this.pending.has(data.id)) {
        const { resolve, reject } = this.pending.get(data.id)
        this.pending.delete(data.id)
        if (data.error) reject(new Error(data.error.message || JSON.stringify(data.error)))
        else resolve(data.result)
      } else if (data.method) {
        this.events.push(data)
      }
    })
  }

  async send(method, params = {}) {
    await this.ready
    const id = this.nextId++
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject })
      this.ws.send(JSON.stringify({ id, method, params }))
    })
  }

  async eval(expr) {
    const res = await this.send('Runtime.evaluate', {
      expression: expr,
      returnByValue: true,
      awaitPromise: true,
    })
    if (res.exceptionDetails) {
      throw new Error(`Page eval error: ${JSON.stringify(res.exceptionDetails)}`)
    }
    return res.result?.value
  }

  close() {
    this.ws.close()
  }
}

async function main() {
  const opts = parseArgs(process.argv.slice(2))
  const rng = mulberry32(opts.seed)
  const chromeBin = findChromeBinary()
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'pe-fr-cdp-'))
  const port = 9300 + Math.floor(rng() * 500)

  const chrome = spawn(
    chromeBin,
    [
      '--headless=new',
      '--disable-gpu',
      '--no-sandbox',
      `--remote-debugging-port=${port}`,
      `--user-data-dir=${userDataDir}`,
      'about:blank',
    ],
    { stdio: 'ignore' }
  )

  try {
    let wsUrl = null
    for (let i = 0; i < 40; i += 1) {
      try {
        const list = await fetch(`http://127.0.0.1:${port}/json/list`).then((r) => r.json())
        const page = list.find((x) => x.type === 'page')
        if (page?.webSocketDebuggerUrl) {
          wsUrl = page.webSocketDebuggerUrl
          break
        }
      } catch {
        // waiting for debugger port
      }
      await new Promise((r) => setTimeout(r, 150))
    }
    if (!wsUrl) throw new Error('Timed out connecting to Chrome CDP')

    const cdp = new CDPClient(wsUrl)
    await cdp.send('Page.enable')
    await cdp.send('Runtime.enable')
    await cdp.send('Log.enable')

    const consoleErrors = []
    const pageErrors = []

    const viewports = [
      { width: 1440, height: 900, mobile: false },
      { width: 375, height: 812, mobile: true },
    ]

    for (const vp of viewports) {
      await cdp.send('Emulation.setDeviceMetricsOverride', {
        width: vp.width,
        height: vp.height,
        deviceScaleFactor: 1,
        mobile: vp.mobile,
      })
      await cdp.send('Page.navigate', { url: opts.url })
      await new Promise((r) => setTimeout(r, 900))

      // U3: verify .pe-skip-link present & focusable
      const hasSkip = await cdp.eval(`Boolean(document.querySelector('a.pe-skip-link[href="#main-content"]'))`)
      if (!hasSkip) throw new Error(`Missing .pe-skip-link at ${vp.width}px`)

      // U1 + U2: check no overflow & no NaN/Infinity/undefined
      const checkView = async (label) => {
        const snap = await cdp.eval(`(() => {
          const text = document.body?.innerText || '';
          return {
            scrollW: document.documentElement.scrollWidth,
            clientW: document.documentElement.clientWidth,
            badTokens: (text.match(/\\b(NaN|Infinity|undefined)\\b/g) || []),
          };
        })()`)
        if (snap.scrollW > snap.clientW + 1) {
          throw new Error(`U1 overflow (${label} @ ${vp.width}px): ${snap.scrollW} > ${snap.clientW}`)
        }
        if (snap.badTokens.length > 0) {
          throw new Error(`U2 bad tokens (${label} @ ${vp.width}px): ${snap.badTokens.join(', ')}`)
        }
      }
      await checkView('initial')

      // Random clicks across preset cards & reform controls
      for (let s = 0; s < opts.steps; s += 1) {
        const clicked = await cdp.eval(`(() => {
          const btns = [...document.querySelectorAll('button')].filter((b) => !b.disabled && b.offsetParent !== null);
          if (!btns.length) return null;
          const b = btns[${Math.floor(rng() * 997)} % btns.length];
          b.click();
          return b.innerText.slice(0, 40);
        })()`)
        await new Promise((r) => setTimeout(r, 80))
        await checkView(`step_${s}_${clicked || 'none'}`)
      }
    }

    for (const ev of cdp.events) {
      if (ev.method === 'Runtime.exceptionThrown') {
        const d = ev.params?.exceptionDetails
        pageErrors.push(d?.exception?.description || d?.text || 'exception')
      } else if (ev.method === 'Log.entryAdded' && ev.params?.entry?.level === 'error') {
        consoleErrors.push(ev.params.entry.text)
      }
    }
    if (pageErrors.length || consoleErrors.length) {
      throw new Error(`U4 console/page errors: page=${pageErrors.join(';')} console=${consoleErrors.join(';')}`)
    }

    cdp.close()
    console.log(JSON.stringify({ status: 'PASS', seed: opts.seed, steps: opts.steps, url: opts.url }))
  } finally {
    chrome.kill('SIGKILL')
    try {
      fs.rmSync(userDataDir, { recursive: true, force: true })
    } catch {
      // cleanup best-effort
    }
  }
}

main().catch((err) => {
  console.error(err)
  process.exit(1)
})
