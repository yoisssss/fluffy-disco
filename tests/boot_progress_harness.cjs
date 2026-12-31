'use strict';

const assert = require('assert');
const fs = require('fs');
const vm = require('vm');

const scriptFile = process.argv[2];
if (!scriptFile) {
  throw new Error('usage: node boot_progress_harness.cjs <script-file>');
}
const source = fs.readFileSync(scriptFile, 'utf8');

function makeElement(id) {
  return {
    id,
    textContent: '',
    style: {},
    attributes: {},
    removed: false,
    parentNode: null,
    classList: {
      classes: new Set(),
      add(name) {
        this.classes.add(name);
      },
    },
    setAttribute(name, value) {
      this.attributes[name] = value;
    },
  };
}

async function run() {
  const elements = {
    'boot-loader': makeElement('boot-loader'),
    'boot-progress': makeElement('boot-progress'),
    'boot-progress-fill': makeElement('boot-progress-fill'),
    'boot-percent': makeElement('boot-percent'),
  };
  const root = {
    removeChild(child) {
      child.removed = true;
      child.parentNode = null;
    },
  };
  elements['boot-loader'].parentNode = root;

  let now = 0;
  let rafQueue = [];
  let timers = [];
  let resources = [];
  let connectResolve;
  let connectReject;
  let connectPromise;
  const listeners = {};
  const window = {
    performance: {
      now: () => now,
      getEntriesByType(type) {
        return type === 'resource' ? resources : [];
      },
    },
    addEventListener(type, callback) {
      (listeners[type] = listeners[type] || []).push(callback);
    },
    jsConnect() {
      connectPromise = new Promise((resolve, reject) => {
        connectResolve = resolve;
        connectReject = reject;
      });
      return connectPromise;
    },
  };
  const document = {
    baseURI: 'https://example.test/fluffy-disco/',
    getElementById(id) {
      return elements[id] || null;
    },
  };
  const context = {
    window,
    document,
    performance: window.performance,
    navigator: { vendor: 'Google Inc.', userAgent: 'Chrome' },
    ImageDecoder: function ImageDecoder() {},
    URL,
    setTimeout(callback, ms) {
      timers.push({ at: now + ms, callback });
    },
    requestAnimationFrame(callback) {
      rafQueue.push(callback);
    },
    console,
  };

  vm.runInNewContext(source, context, { filename: scriptFile });

  function parsePercent(text) {
    assert.match(text, /^\d{1,3},\d{2}%$/);
    return Number(text.replace(',', '.').replace('%', ''));
  }

  function frame(ms) {
    now += ms;
    const queue = rafQueue;
    rafQueue = [];
    for (const callback of queue) callback(now);
    const due = timers.filter((timer) => timer.at <= now);
    timers = timers.filter((timer) => timer.at > now);
    for (const timer of due) timer.callback();
  }

  assert.strictEqual(elements['boot-percent'].textContent, '0,00%');
  let last = 0;
  for (let i = 0; i < 12; i++) {
    frame(100);
    const value = parsePercent(elements['boot-percent'].textContent);
    assert.ok(value >= last, 'progress must never move backwards');
    assert.ok(value > 0, 'time fallback should move progress during engine load');
    last = value;
  }
  assert.ok(last < 50, 'progress should stay in the engine loading phase');
  assert.strictEqual(elements['boot-progress'].attributes['aria-valuenow'] !== undefined, true);
  assert.match(elements['boot-progress-fill'].style.transform, /^scaleX\(0\.\d+\)$/);

  resources = [
    'https://example.test/fluffy-disco/main.dart.js',
    'https://example.test/fluffy-disco/canvaskit/chromium/canvaskit.js',
    'https://example.test/fluffy-disco/canvaskit/chromium/canvaskit.wasm',
    'https://example.test/fluffy-disco/assets/FontManifest.json',
    'https://example.test/fluffy-disco/assets/fonts/MaterialIcons-Regular.otf',
    'https://example.test/fluffy-disco/assets/packages/cupertino_icons/assets/CupertinoIcons.ttf',
    'https://example.test/fluffy-disco/assets/fonts/roboto.woff2',
  ].map((name) => ({ name }));

  for (const callback of listeners['flutter-first-frame'] || []) callback();
  for (let i = 0; i < 60; i++) {
    frame(16);
    const value = parsePercent(elements['boot-percent'].textContent);
    assert.ok(value >= last, 'progress must never move backwards');
    last = value;
  }
  assert.ok(last >= 44 && last < 50, `engine milestone should be near 45-46%, got ${last}`);
  assert.strictEqual(elements['boot-loader'].removed, false);

  const connectResult = window.jsConnect({}, {});
  assert.strictEqual(typeof connectResult.then, 'function');
  for (let i = 0; i < 60; i++) {
    frame(16);
    const value = parsePercent(elements['boot-percent'].textContent);
    assert.ok(value >= last, 'progress must never move backwards');
    last = value;
  }
  assert.ok(last >= 47 && last < 70, `Python phase should advance, got ${last}`);
  assert.strictEqual(elements['boot-loader'].removed, false);

  connectResolve();
  await Promise.resolve();
  await Promise.resolve();
  for (let i = 0; i < 60; i++) {
    frame(16);
    const value = parsePercent(elements['boot-percent'].textContent);
    assert.ok(value >= last, 'progress must never move backwards');
    last = value;
    if (elements['boot-loader'].removed) break;
  }
  assert.strictEqual(elements['boot-loader'].removed, true);
  assert.strictEqual(last, 100);
  assert.strictEqual(elements['boot-percent'].textContent, '100,00%');
  assert.strictEqual(elements['boot-loader'].classList.classes.has('boot-complete'), true);
  assert.strictEqual(connectReject instanceof Function, true);
}

run().then(
  () => {
    console.log('boot progress tests passed');
  },
  (error) => {
    console.error(error);
    process.exit(1);
  }
);
