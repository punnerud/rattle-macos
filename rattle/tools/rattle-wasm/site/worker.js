// SPDX-License-Identifier: Apache-2.0
// Runs one module and reports its output. The host files are those of third_party/rattle-wasm (Apache-2.0).
import { createHost, run } from './host/host.mjs';

// A program that prints without end must not fill the page's memory.
const MOST_OUTPUT = 1 << 20;

onmessage = async ({ data }) => {
  const { module: path, args, env, input } = data;
  let sent = 0;
  let cut = false;
  const print = (stream) => (chunk) => {
    const room = MOST_OUTPUT - sent;
    if (chunk.length > room) cut = true;
    if (room <= 0) return;
    const bytes = chunk.slice(0, room);
    sent += bytes.length;
    postMessage({ type: 'output', stream, bytes });
  };
  let read = 0;
  const sleeping = (nanos) => {
    // A worker of a page without cross-origin isolation can't block, so it waits in a loop.
    const end = performance.now() + Number(nanos) / 1e6;
    while (performance.now() < end);
  };
  const io = {
    stdout: print(1),
    stderr: print(2),
    read(limit) {
      const taken = input.slice(read, read + limit);
      read += taken.length;
      return taken;
    },
    pending: () => input.length - read,
    waitInput: () => true,
    realtime: () => BigInt(Date.now()) * 1000000n,
    monotonic: () => BigInt(Math.round(performance.now() * 1e6)),
    sleep: sleeping,
    random: (target) => {
      for (let at = 0; at < target.length; at += 65536) crypto.getRandomValues(target.subarray(at, at + 65536));
    },
    size: () => null,
  };
  try {
    const answer = await fetch(path);
    if (!answer.ok) throw new Error(`${path}: HTTP ${answer.status}`);
    let bytes = new Uint8Array(await answer.arrayBuffer());
    // The modules are stored compressed. A server may already have unpacked them on the way.
    if (bytes[0] === 0x1f && bytes[1] === 0x8b) {
      const unpacked = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
      bytes = new Uint8Array(await new Response(unpacked).arrayBuffer());
    }
    const module = await WebAssembly.compile(bytes);
    const host = createHost(io, { args, env });
    const instance = await WebAssembly.instantiate(module, host.imports(module));
    postMessage({ type: 'started' });
    const before = performance.now();
    const outcome = run(instance, host);
    const time = performance.now() - before;
    postMessage({ type: 'done', status: outcome.status, reason: outcome.reason, time, cut });
  } catch (error) {
    postMessage({ type: 'failed', reason: String(error), cut });
  }
};
