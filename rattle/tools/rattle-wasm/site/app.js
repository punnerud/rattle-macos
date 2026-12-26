// SPDX-License-Identifier: Apache-2.0
// The page: runs the examples and the self-test, each module in a Web Worker of its own.
'use strict';

const encoder = new TextEncoder();
const TEST_SECONDS = 60;

// Starts a module. `done` gets one result, also when it is stopped.
function start(job, output, done, started = () => {}) {
  const worker = new Worker(new URL('worker.js', document.baseURI), { type: 'module' });
  let over = false;
  const end = (result) => {
    if (over) return;
    over = true;
    worker.terminate();
    done(result);
  };
  worker.onmessage = ({ data }) => {
    if (data.type === 'output') output(data.stream, data.bytes);
    else if (data.type === 'started') started();
    else end(data);
  };
  worker.onerror = (event) => {
    event.preventDefault();
    end({ type: 'failed', reason: event.message || 'the worker could not start (the browser needs module workers)' });
  };
  worker.postMessage(job);
  return { stop: () => end({ type: 'stopped' }) };
}

// Some browsers round the clock coarsely, so very short times aren't shown as numbers.
const inSeconds = (ms) => {
  if (ms < 1) return 'under 1 ms';
  return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`;
};

function describe(result) {
  if (result.type === 'stopped') return 'Stopped by you.';
  if (result.type === 'failed') return `Could not run: ${result.reason}`;
  let text = `Ended with status ${result.status}.`;
  if (result.reason !== 'returned' && result.reason !== 'exit') text += ` Reason: ${result.reason}.`;
  text += ` Running time: ${inSeconds(result.time)}.`;
  if (result.cut) text += ' The output was cut at 1 MiB.';
  return text;
}

for (const section of document.querySelectorAll('.example')) {
  const run = section.querySelector('.run');
  const stop = section.querySelector('.stop');
  const status = section.querySelector('.status');
  const out = section.querySelector('.output');
  const args = section.querySelector('.args');
  const input = section.querySelector('.input');
  let running = null;

  run.addEventListener('click', () => {
    if (running) return;
    out.textContent = '';
    status.textContent = 'Running...';
    run.setAttribute('aria-disabled', 'true');
    stop.disabled = false;
    const decoders = [null, new TextDecoder(), new TextDecoder()];
    const show = (stream, text) => {
      if (!text) return;
      const part = document.createElement('span');
      if (stream === 2) part.className = 'error';
      part.textContent = text;
      out.append(part);
    };
    const words = args ? args.value.split(/\s+/).filter(Boolean) : [];
    const job = {
      module: section.dataset.module,
      args: ['program', ...words],
      env: {},
      input: encoder.encode(input ? input.value : ''),
    };
    running = start(job, (stream, bytes) => show(stream, decoders[stream].decode(bytes, { stream: true })), (result) => {
      show(1, decoders[1].decode());
      show(2, decoders[2].decode());
      running = null;
      run.removeAttribute('aria-disabled');
      // A disabled button loses the focus, so give it back to the one that started the run.
      if (document.activeElement === stop) run.focus();
      stop.disabled = true;
      status.textContent = describe(result);
    });
  });
  stop.addEventListener('click', () => running && running.stop());
  run.disabled = false;
}

const fromBase64 = (text) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
const same = (a, b) => a.length === b.length && a.every((value, at) => value === b[at]);

const joined = (chunks) => {
  const all = new Uint8Array(chunks.reduce((sum, chunk) => sum + chunk.length, 0));
  let at = 0;
  for (const chunk of chunks) {
    all.set(chunk, at);
    at += chunk.length;
  }
  return all;
};

const shown = (bytes) => {
  const text = new TextDecoder().decode(bytes);
  return text.length > 600 ? `...${text.slice(-600)}` : text;
};

// Runs one test and gives null if it passed, or else what went wrong.
function check(test, keep) {
  return new Promise((resolve) => {
    const out = [];
    const errors = [];
    let timer = null;
    const job = {
      module: test.module,
      args: ['program', ...test.arguments],
      env: test.variables,
      input: fromBase64(test.input),
    };
    const running = start(job, (stream, bytes) => (stream === 1 ? out : errors).push(bytes), (result) => {
      clearTimeout(timer);
      const got = joined(out);
      const faults = [];
      if (result.type === 'stopped') faults.push(keep.stopping ? 'stopped' : `no end after ${TEST_SECONDS} s`);
      else if (result.type === 'failed') faults.push(result.reason);
      else {
        if (result.status !== test.status) faults.push(`status ${result.status}, expected ${test.status}`);
        if (test.output !== null && !same(got, fromBase64(test.output))) {
          faults.push(`output differs\nexpected:\n${shown(fromBase64(test.output))}\ngot:\n${shown(got)}`);
        }
        if (faults.length && errors.length) faults.push(`standard error:\n${shown(joined(errors))}`);
      }
      resolve(faults.length ? faults.join('; ') : null);
    });
    keep.current = running;
    timer = setTimeout(() => running.stop(), TEST_SECONDS * 1000);
  });
}

const tests = document.querySelector('#selftest');
const runAll = tests.querySelector('.run');
const stopAll = tests.querySelector('.stop');
const summary = tests.querySelector('.status');
const failures = tests.querySelector('#failures');
const progress = tests.querySelector('progress');
const state = { current: null, stopping: false, running: false };

runAll.addEventListener('click', async () => {
  if (state.running) return;
  state.running = true;
  state.stopping = false;
  runAll.setAttribute('aria-disabled', 'true');
  stopAll.disabled = false;
  failures.textContent = '';
  summary.textContent = 'Loading the list of tests...';
  delete summary.dataset.result;
  let passed = 0;
  let failed = 0;
  try {
    const answer = await fetch('tests.json');
    if (!answer.ok) throw new Error(`tests.json: HTTP ${answer.status}`);
    const list = await answer.json();
    progress.max = list.length;
    progress.value = 0;
    progress.hidden = false;
    for (const test of list) {
      if (state.stopping) break;
      summary.textContent = `Running ${passed + failed + 1} of ${list.length}: ${test.name}. Passed ${passed}, failed ${failed}.`;
      const fault = await check(test, state);
      if (state.stopping) break;
      if (fault === null) passed += 1;
      else {
        failed += 1;
        const item = document.createElement('li');
        const name = document.createElement('strong');
        const text = document.createElement('pre');
        name.textContent = test.name;
        text.textContent = fault;
        item.append(name, text);
        failures.append(item);
      }
      progress.value = passed + failed;
    }
    const done = passed + failed === list.length;
    summary.textContent = `${done ? 'Finished' : 'Stopped'}. Passed ${passed}, failed ${failed}, of ${list.length}.`;
    summary.dataset.result = done ? 'finished' : 'stopped';
  } catch (error) {
    summary.textContent = `Could not run the tests: ${error.message}`;
    summary.dataset.result = 'error';
  }
  state.running = false;
  runAll.removeAttribute('aria-disabled');
  if (document.activeElement === stopAll) runAll.focus();
  stopAll.disabled = true;
});
stopAll.addEventListener('click', () => {
  state.stopping = true;
  if (state.current) state.current.stop();
});
runAll.disabled = false;
