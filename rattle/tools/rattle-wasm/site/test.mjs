#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// node test.mjs SITE WORK [chrome] [firefox] [webkit]: tries the folder that build.py wrote, in real browsers.
// It serves SITE at /rattle-mpe/ on 127.0.0.1, with two altered copies for a wrong expected value and for Stop.
// Each browser gets a new profile under WORK; screenshots go to WORK/shots. WebKit needs macOS and swiftc.
import { spawn, spawnSync, execFileSync } from 'node:child_process';
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { extname, join, resolve } from 'node:path';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { gunzipSync, gzipSync } from 'node:zlib';

const SITE = resolve(process.argv[2]);
const WORK = resolve(process.argv[3]);
const BROWSERS = process.argv.length > 4 ? process.argv.slice(4) : ['chrome', 'firefox', 'webkit'];
const HERE = fileURLToPath(new URL('.', import.meta.url));
const SHOTS = join(WORK, 'shots');
const DESKTOP = 1280;
const PHONE = 375;
const pause = (ms) => new Promise((done) => setTimeout(done, ms));

mkdirSync(SHOTS, { recursive: true });
const root = mkdtempSync(join(WORK, 'root-'));
for (const at of ['', 'bad', 'loop']) cpSync(SITE, join(root, at, 'rattle-mpe'), { recursive: true });
const list = JSON.parse(readFileSync(join(SITE, 'tests.json')));

// One wrong expected status and one wrong expected output.
const wrong = structuredClone(list);
wrong[0].status += 1;
const printing = wrong.findIndex((test, at) => at > 0 && test.output);
wrong[printing].output = Buffer.from('not what it prints\n').toString('base64');
writeFileSync(join(root, 'bad/rattle-mpe/tests.json'), JSON.stringify(wrong));

// A module whose _start never returns, in place of hello and of the first test.
const endless = Uint8Array.from([0, 97, 115, 109, 1, 0, 0, 0, 1, 5, 1, 96, 0, 1, 127, 3, 2, 1, 0, 5, 3, 1, 0, 1, 7, 19, 2,
  6, 95, 115, 116, 97, 114, 116, 0, 0, 6, 109, 101, 109, 111, 114, 121, 2, 0, 10, 11, 1, 9, 0, 3, 64, 12, 0, 11, 65, 0, 11]);
writeFileSync(join(root, 'loop/rattle-mpe/modules/hello.wasm.gz'), gzipSync(endless));
writeFileSync(join(root, 'loop/rattle-mpe', list[0].module), gzipSync(endless));

const requests = [];
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.gz': 'application/gzip', '.txt': 'text/plain; charset=utf-8',
  '.md': 'text/plain; charset=utf-8' };
const server = createServer((request, response) => {
  let path = decodeURIComponent(new URL(request.url, 'http://x').pathname);
  requests.push(path);
  if (path.endsWith('/')) path += 'index.html';
  const file = join(root, path);
  if (!file.startsWith(root) || !existsSync(file)) {
    response.writeHead(404).end();
    return;
  }
  response.writeHead(200, { 'content-type': TYPES[extname(file)] ?? 'application/octet-stream' }).end(readFileSync(file));
});
await new Promise((done) => server.listen(0, '127.0.0.1', done));
const ORIGIN = `http://127.0.0.1:${server.address().port}`;

// What each example has to show: the same module run by the host files under Node.
function underNode() {
  const page = readFileSync(join(SITE, 'index.html'), 'utf8');
  const unescape = (text) => text.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"')
    .replace(/&#x27;/g, "'").replace(/&amp;/g, '&');
  return page.split('<section class="card example"').slice(1).map((section) => {
    const id = section.match(/id="([^"]+)"/)[1];
    const args = section.match(/class="args" type="text" value="([^"]*)"/);
    const input = section.match(/<textarea class="input"[^>]*>([\s\S]*?)<\/textarea>/);
    const module = join(root, `${id}.wasm`);
    writeFileSync(module, gunzipSync(readFileSync(join(SITE, 'modules', `${id}.wasm.gz`))));
    const words = args ? unescape(args[1]).split(/\s+/).filter(Boolean) : [];
    const run = spawnSync(process.execPath, [join(HERE, '../../../third_party/rattle-wasm/host/node.mjs'), module, ...words],
      { input: input ? unescape(input[1]) : '', timeout: 60000 });
    const errors = run.stderr.toString().replace(/^rattle-wasm: .*\n/gm, '');
    return { id, status: run.status, out: run.stdout.toString() + errors };
  });
}

function socket(url) {
  return new Promise((done, fail) => {
    const ws = new WebSocket(url);
    const waiting = new Map();
    const events = [];
    let next = 0;
    ws.onmessage = ({ data }) => {
      const message = JSON.parse(data);
      if (message.id !== undefined && waiting.has(message.id)) {
        const [good, bad] = waiting.get(message.id);
        waiting.delete(message.id);
        if (message.error) bad(new Error(JSON.stringify(message)));
        else good(message.result);
      } else events.forEach((listener) => listener(message));
    };
    ws.onerror = () => fail(new Error(`no socket at ${url}`));
    ws.onopen = () => done({
      events,
      send(method, params = {}, sessionId) {
        next += 1;
        ws.send(JSON.stringify({ id: next, method, params, sessionId }));
        return new Promise((good, bad) => waiting.set(next, [good, bad]));
      },
    });
  });
}

async function chrome() {
  const profile = mkdtempSync(join(WORK, 'chrome-'));
  const program = process.env.CHROME ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
  const child = spawn(program, ['--headless=new', '--no-first-run', '--remote-debugging-port=0', `--user-data-dir=${profile}`,
    '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--disable-background-networking', 'about:blank'],
  { stdio: 'ignore' });
  const portFile = join(profile, 'DevToolsActivePort');
  while (!existsSync(portFile) || !readFileSync(portFile, 'utf8').includes('\n')) await pause(100);
  const [port, path] = readFileSync(portFile, 'utf8').split('\n');
  const ws = await socket(`ws://127.0.0.1:${port}${path}`);
  const errors = [];
  const urls = [];
  const { targetId } = await ws.send('Target.createTarget', { url: 'about:blank' });
  const { sessionId } = await ws.send('Target.attachToTarget', { targetId, flatten: true });
  const watch = async (session) => {
    for (const domain of ['Runtime', 'Log', 'Network']) ws.send(`${domain}.enable`, {}, session).catch(() => {});
    await ws.send('Target.setAutoAttach', { autoAttach: true, waitForDebuggerOnStart: false, flatten: true }, session)
      .catch(() => {});
  };
  ws.events.push(({ method, params }) => {
    if (method === 'Target.attachedToTarget') watch(params.sessionId);
    if (method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(params.exceptionDetails));
    if (method === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(params.type)) errors.push(JSON.stringify(params.args));
    if (method === 'Log.entryAdded' && params.entry.level === 'error') errors.push(params.entry.text);
    if (method === 'Network.requestWillBeSent') urls.push(params.request.url);
  });
  await watch(sessionId);
  await ws.send('Page.enable', {}, sessionId);
  const call = (method, params) => ws.send(method, params, sessionId);
  return {
    version: (await ws.send('Browser.getVersion')).product,
    errors: async () => errors,
    urls,
    async open(url, width, dark) {
      await call('Emulation.setDeviceMetricsOverride', { width, height: 900, deviceScaleFactor: 1, mobile: width < 600 });
      await call('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: dark ? 'dark' : 'light' }] });
      await call('Page.navigate', { url });
      await pause(300);
      while ((await this.eval('document.readyState')) !== 'complete') await pause(100);
    },
    async eval(js) {
      const { result, exceptionDetails } = await call('Runtime.evaluate', { expression: js, awaitPromise: true, returnByValue: true });
      if (exceptionDetails) throw new Error(JSON.stringify(exceptionDetails));
      return result.value;
    },
    async key(name) {
      const [key, code, text] = name === 'Tab' ? ['Tab', 9, ''] : ['Enter', 13, '\r'];
      await call('Input.dispatchKeyEvent', { type: 'keyDown', key, windowsVirtualKeyCode: code, text });
      await call('Input.dispatchKeyEvent', { type: 'keyUp', key, windowsVirtualKeyCode: code });
    },
    async shot(path) {
      const { cssContentSize: size } = await call('Page.getLayoutMetrics');
      const { data } = await call('Page.captureScreenshot', { captureBeyondViewport: true,
        clip: { x: 0, y: 0, width: size.width, height: size.height, scale: 1 } });
      writeFileSync(path, Buffer.from(data, 'base64'));
    },
    close: () => child.kill(),
  };
}

async function firefox() {
  const program = process.env.FIREFOX ?? '/Applications/Firefox.app/Contents/MacOS/firefox';
  let child = null;
  let ws = null;
  let context = null;
  const errors = [];
  const urls = [];
  // The colour scheme is a setting of the new profile, so each one gets its own run.
  async function launch(dark) {
    child?.kill();
    const profile = mkdtempSync(join(WORK, 'firefox-'));
    writeFileSync(join(profile, 'user.js'), [`user_pref("layout.css.prefers-color-scheme.content-override", ${dark ? 0 : 1});`,
      'user_pref("app.update.disabledForTesting", true);', 'user_pref("datareporting.policy.dataSubmissionEnabled", false);',
      ''].join('\n'));
    child = spawn(program, ['--headless', '--no-remote', '--profile', profile, '--remote-debugging-port', '0'],
      { stdio: ['ignore', 'ignore', 'pipe'] });
    const url = await new Promise((done) => {
      createInterface({ input: child.stderr }).on('line', (line) => {
        const found = line.match(/WebDriver BiDi listening on (ws:\S+)/);
        if (found) done(found[1]);
      });
    });
    ws = await socket(`${url}/session`);
    const session = await ws.send('session.new', { capabilities: {} });
    ws.events.push(({ method, params }) => {
      if (method === 'log.entryAdded' && ['error', 'warn'].includes(params.level)) errors.push(params.text);
      if (method === 'network.beforeRequestSent') urls.push(params.request.url);
    });
    await ws.send('session.subscribe', { events: ['log.entryAdded', 'network.beforeRequestSent'] });
    context = (await ws.send('browsingContext.getTree', {})).contexts[0].context;
    return session.capabilities.browserVersion;
  }
  const version = await launch(false);
  let isDark = false;
  const driver = {
    version: `Firefox/${version}`,
    errors: async () => errors,
    urls,
    async open(url, width, dark) {
      if (dark !== isDark) await launch(dark);
      isDark = dark;
      await ws.send('browsingContext.setViewport', { context, viewport: { width, height: 900 } });
      await ws.send('browsingContext.navigate', { context, url, wait: 'complete' });
    },
    async eval(js) {
      const answer = await ws.send('script.evaluate', { expression: `(async () => JSON.stringify(await (${js})))()`,
        target: { context }, awaitPromise: true });
      if (answer.type !== 'success') throw new Error(JSON.stringify(answer));
      return answer.result.value === undefined ? undefined : JSON.parse(answer.result.value);
    },
    // No keys: in headless Firefox a synthetic Enter or Space doesn't press even a plain page's button.
    key: null,
    async shot(path) {
      const { data } = await ws.send('browsingContext.captureScreenshot', { context, origin: 'document' });
      writeFileSync(path, Buffer.from(data, 'base64'));
    },
    close: () => child.kill(),
  };
  return driver;
}

async function webkit() {
  const program = join(WORK, 'webkit-driver');
  execFileSync('swiftc', ['-o', program, join(HERE, 'webkit.swift')]);
  const child = spawn(program, [], { stdio: ['pipe', 'pipe', 'inherit'] });
  const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]();
  const send = async (request) => {
    child.stdin.write(`${JSON.stringify(request)}\n`);
    const { value } = await lines.next();
    const answer = JSON.parse(value);
    if (answer.error) throw new Error(answer.error);
    return answer;
  };
  let errors = [];
  const driver = {
    version: 'WebKit (WKWebView of this macOS)',
    urls: [],
    errors: async () => errors.concat((await driver.eval('window.__errors')) ?? []),
    async open(url, width, dark) {
      if (errors && this.opened) errors = await this.errors();
      await send({ do: 'open', url, width, dark });
      this.opened = true;
    },
    eval: async (js) => JSON.parse((await send({ do: 'eval', js })).value ?? 'null'),
    key: null,
    shot: (path) => send({ do: 'shot', path }),
    close: () => child.kill(),
  };
  return driver;
}

const until = async (browser, js, seconds) => {
  const end = Date.now() + seconds * 1000;
  for (;;) {
    const value = await browser.eval(js);
    if (value) return value;
    if (Date.now() > end) throw new Error(`not after ${seconds} s: ${js}`);
    await pause(100);
  }
};

const EXAMPLE = (at) => `document.querySelectorAll('.example')[${at}]`;
const ENDED = (at) => `(() => { const s = ${EXAMPLE(at)}, t = s.querySelector('.status').textContent;
  return t && t !== 'Running...' ? { status: t, out: s.querySelector('.output').textContent } : null; })()`;
const RESULT = `(() => { const s = document.querySelector('#selftest .status');
  return s.dataset.result ? { text: s.textContent, failures: [...document.querySelectorAll('#failures li')].map((l) => l.textContent) }
    : null; })()`;
const NARROW = 'document.documentElement.scrollWidth <= document.documentElement.clientWidth';

async function tryOut(name, browser, expected) {
  const faults = [];
  const check = (good, text) => {
    console.log(`  ${good ? 'ok  ' : 'FAIL'} ${text}`);
    if (!good) faults.push(text);
  };
  console.log(`${name}: ${browser.version}`);
  const page = `${ORIGIN}/rattle-mpe/`;

  await browser.open(page, DESKTOP, false);
  await until(browser, `!${EXAMPLE(0)}.querySelector('.run').disabled`, 20);
  for (const [at, want] of expected.entries()) {
    await browser.eval(`${EXAMPLE(at)}.querySelector('.run').click()`);
    const got = await until(browser, ENDED(at), 60);
    const right = got.out === want.out && got.status.startsWith(`Ended with status ${want.status}.`);
    check(right, `example ${want.id}: ${got.status}`);
    if (!right) console.log({ wanted: want.out, got: got.out });
  }

  await browser.eval(`document.querySelector('#selftest .run').click()`);
  const all = await until(browser, RESULT, 600);
  check(all.text === `Finished. Passed ${list.length}, failed 0, of ${list.length}.`, `self-test: ${all.text}`);
  for (const failure of all.failures) console.log(failure);
  await browser.shot(join(SHOTS, `${name}-desktop-light.png`));

  if (browser.key) {
    await browser.open(page, DESKTOP, false);
    await until(browser, `!${EXAMPLE(0)}.querySelector('.run').disabled`, 20);
    let found = false;
    for (let presses = 0; presses < 30 && !found; presses += 1) {
      await browser.key('Tab');
      found = await browser.eval(`document.activeElement.matches('.example .run')`);
    }
    if (found) await browser.key('Enter');
    const got = found ? await until(browser, ENDED(0), 60) : null;
    check(got?.status.startsWith('Ended with status 0.'), 'keyboard: Tab to a Run button and Enter runs it');
  }

  for (const [width, dark, label] of [[PHONE, false, 'phone-light'], [PHONE, true, 'phone-dark'], [DESKTOP, true, 'desktop-dark']]) {
    await browser.open(page, width, dark);
    await until(browser, `!${EXAMPLE(0)}.querySelector('.run').disabled`, 20);
    for (const at of [0, 3]) {
      await browser.eval(`${EXAMPLE(at)}.querySelector('.run').click()`);
      await until(browser, ENDED(at), 60);
    }
    check(await browser.eval(NARROW), `${label}: no sideways scrolling`);
    const scheme = await browser.eval(`matchMedia('(prefers-color-scheme: dark)').matches`);
    check(scheme === dark, `${label}: the colour scheme is ${scheme ? 'dark' : 'light'}`);
    await browser.shot(join(SHOTS, `${name}-${label}.png`));
  }

  await browser.open(`${ORIGIN}/bad/rattle-mpe/`, DESKTOP, false);
  await until(browser, `!document.querySelector('#selftest .run').disabled`, 20);
  await browser.eval(`document.querySelector('#selftest .run').click()`);
  const bad = await until(browser, RESULT, 600);
  check(bad.text === `Finished. Passed ${list.length - 2}, failed 2, of ${list.length}.` && bad.failures.length === 2,
    `wrong expected values: ${bad.text}`);

  await browser.open(`${ORIGIN}/loop/rattle-mpe/`, DESKTOP, false);
  await until(browser, `!${EXAMPLE(0)}.querySelector('.run').disabled`, 20);
  await browser.eval(`${EXAMPLE(0)}.querySelector('.run').click()`);
  await pause(1000);
  check(await browser.eval(`${EXAMPLE(0)}.querySelector('.status').textContent === 'Running...'`), 'an endless program runs on');
  await browser.eval(`${EXAMPLE(0)}.querySelector('.stop').click()`);
  check((await until(browser, ENDED(0), 10)).status === 'Stopped by you.', 'Stop ends it');
  await browser.eval(`document.querySelector('#selftest .run').click()`);
  await pause(1000);
  await browser.eval(`document.querySelector('#selftest .stop').click()`);
  const stopped = await until(browser, RESULT, 10);
  check(stopped.text === `Stopped. Passed 0, failed 0, of ${list.length}.`, `Stop in the self-test: ${stopped.text}`);

  const errors = await browser.errors();
  check(errors.length === 0, `no console errors ${errors.slice(0, 5).join(' | ')}`);
  const outside = browser.urls.filter((url) => !url.startsWith(`${ORIGIN}/`) && !url.startsWith('data:')
    && !url.startsWith('about:') && !url.startsWith('chrome:'));
  check(outside.length === 0, `no request outside the server ${outside.slice(0, 5).join(' ')}`);
  return faults;
}

const expected = underNode();
const faults = [];
for (const name of BROWSERS) {
  const browser = await { chrome, firefox, webkit }[name]();
  try {
    faults.push(...(await tryOut(name, browser, expected)).map((text) => `${name}: ${text}`));
  } catch (error) {
    console.log(`  FAIL ${error.stack}`);
    faults.push(`${name}: ${error.message}`);
  } finally {
    browser.close();
  }
}
const stray = requests.filter((path) => !/^\/(bad\/|loop\/)?rattle-mpe\//.test(path));
if (stray.length) faults.push(`requests outside the folder: ${stray.join(' ')}`);
console.log(`${faults.length} faults${faults.length ? `:\n${faults.join('\n')}` : ''}`);
server.close();
process.exit(faults.length ? 1 : 0);
