'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const source = fs.readFileSync(
  path.resolve(__dirname, '..', 'tools', 'aiva-media-worker.js'),
  'utf8'
);

function flush() {
  return new Promise((resolve) => setTimeout(resolve, 0));
}

(async () => {
  let initEvent = null;
  const context = {
    Promise,
    Error,
    Uint8Array,
    Boolean,
    Object,
    console,
  };
  context.self = context;
  context.onmessage = function (event) {
    initEvent = event;
  };
  vm.runInNewContext(source, context, { filename: 'aiva-media-worker.js' });

  const api = context.AivaMedia;
  assert.ok(api);
  assert.strictEqual(api.isSupported(), false);
  assert.strictEqual(api.isActive('circle'), false);
  assert.strictEqual(api.snapshot(), '');

  const port = {
    onmessage: null,
    started: false,
    sent: [],
    start() {
      this.started = true;
    },
    postMessage(message) {
      this.sent.push(message);
    },
  };

  context.onmessage({ data: { aivaMediaPort: port } });
  assert.ok(initEvent, 'previous worker onmessage must still receive init event');
  assert.strictEqual(initEvent.data.aivaMediaPort, port);
  assert.strictEqual(port.started, true);
  assert.strictEqual(typeof port.onmessage, 'function');

  port.onmessage({
    data: {
      type: 'state',
      supported: true,
      active: { voice: false, circle: true },
      snapshot: 'QUJD',
    },
  });
  assert.strictEqual(api.isSupported(), true);
  assert.strictEqual(api.isActive('circle'), true);
  assert.strictEqual(api.isActive('voice'), false);
  assert.strictEqual(api.snapshot(), 'QUJD');

  const startPromise = api.start('voice');
  assert.deepStrictEqual(JSON.parse(JSON.stringify(port.sent.pop())), {
    id: 1,
    method: 'start',
    args: ['voice'],
  });
  port.onmessage({ data: { id: 1, method: 'start', ok: true, value: 'voice' } });
  assert.strictEqual(await startPromise, 'voice');

  const stopPromise = api.stop('voice');
  const stopRequest = port.sent.pop();
  assert.strictEqual(stopRequest.method, 'stop');
  assert.deepStrictEqual(Array.from(stopRequest.args), ['voice']);
  port.onmessage({
    data: {
      id: stopRequest.id,
      method: 'stop',
      ok: true,
      bytes: new Uint8Array([1, 2, 3, 4, 5]),
      mime: 'audio/webm',
      size: 5,
    },
  });
  const stopped = await stopPromise;
  assert.deepStrictEqual(Array.from(stopped.bytes), [1, 2, 3, 4, 5]);
  assert.strictEqual(stopped.mime, 'audio/webm');
  assert.strictEqual(stopped.size, 5);

  api.cancel('circle');
  const cancelRequest = port.sent.pop();
  assert.strictEqual(cancelRequest.method, 'cancel');
  assert.deepStrictEqual(Array.from(cancelRequest.args), ['circle']);
  port.onmessage({ data: { id: cancelRequest.id, method: 'cancel', ok: true } });
  await flush();

  const failPromise = api.start('circle');
  const failRequest = port.sent.pop();
  port.onmessage({
    data: {
      id: failRequest.id,
      method: 'start',
      ok: false,
      code: 'permission',
      error: 'denied',
    },
  });
  await assert.rejects(() => failPromise, (error) => {
    assert.match(error.message, /^permission: denied$/);
    assert.strictEqual(error.aivaCode, 'permission');
    return true;
  });

  const storage = context.AivaStorage;
  assert.ok(storage);
  const setPromise = storage.set('aiva_web_session', '{"token":"t"}');
  const setRequest = port.sent.pop();
  assert.strictEqual(setRequest.method, 'storage_set');
  assert.deepStrictEqual(Array.from(setRequest.args), [
    'aiva_web_session',
    '{"token":"t"}',
  ]);
  port.onmessage({
    data: { id: setRequest.id, method: 'storage_set', ok: true, value: true },
  });
  assert.strictEqual(await setPromise, true);

  const getPromise = storage.get('aiva_web_session');
  const getRequest = port.sent.pop();
  assert.strictEqual(getRequest.method, 'storage_get');
  assert.deepStrictEqual(Array.from(getRequest.args), ['aiva_web_session']);
  port.onmessage({
    data: {
      id: getRequest.id,
      method: 'storage_get',
      ok: true,
      value: '{"token":"t"}',
    },
  });
  assert.strictEqual(await getPromise, '{"token":"t"}');

  const removePromise = storage.remove('aiva_web_session');
  const removeRequest = port.sent.pop();
  assert.strictEqual(removeRequest.method, 'storage_remove');
  assert.deepStrictEqual(Array.from(removeRequest.args), ['aiva_web_session']);
  port.onmessage({
    data: { id: removeRequest.id, method: 'storage_remove', ok: true, value: true },
  });
  assert.strictEqual(await removePromise, true);

  console.log('media worker bridge tests passed');
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
