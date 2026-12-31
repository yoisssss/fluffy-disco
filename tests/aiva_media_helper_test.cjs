'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');

const source = fs.readFileSync(
  path.resolve(__dirname, '..', 'tools', 'aiva-media.js'),
  'utf8'
);

function makeEnv(options = {}) {
  const requests = [];
  let lastVideo = null;
  let lastCanvas = null;

  function makeTrack(kind) {
    return {
      kind,
      stopped: false,
      stop() {
        this.stopped = true;
      },
    };
  }

  function makeStream(constraints) {
    const tracks = [];
    if (constraints.video) tracks.push(makeTrack('video'));
    if (constraints.audio) tracks.push(makeTrack('audio'));
    return {
      constraints,
      tracks,
      getTracks() {
        return tracks;
      },
    };
  }

  function FakeRecorder(stream, recorderOptions) {
    this.stream = stream;
    this.state = 'inactive';
    this.mimeType =
      (recorderOptions && recorderOptions.mimeType) ||
      (options.defaultMime || 'audio/webm');
    this.ondataavailable = null;
    this.onstop = null;
    this.onerror = null;
    this.startedTimeslice = null;
    FakeRecorder.instances.push(this);
  }
  FakeRecorder.instances = [];
  FakeRecorder.isTypeSupported = (type) => {
    const supported = options.supportedTypes || [
      'audio/webm;codecs=opus',
      'audio/webm',
      'video/webm;codecs=vp8,opus',
      'video/webm',
    ];
    return supported.includes(type);
  };
  FakeRecorder.prototype.start = function (timeslice) {
    this.startedTimeslice = timeslice;
    this.state = 'recording';
    if (options.noInitialChunk) return;
    setTimeout(() => {
      if (this.ondataavailable) {
        this.ondataavailable({ data: new Blob([new Uint8Array([1, 2, 3])]) });
      }
    }, 5);
  };
  FakeRecorder.prototype.stop = function () {
    if (this.state === 'inactive') return;
    this.state = 'inactive';
    setTimeout(() => {
      if (this.ondataavailable) {
        this.ondataavailable({ data: new Blob([new Uint8Array([4, 5])]) });
      }
      if (this.onstop) this.onstop();
    }, 5);
  };

  const mediaDevices = {
    async getUserMedia(constraints) {
      requests.push(constraints);
      if (options.mediaError) throw options.mediaError;
      if (options.deny) {
        const error = new Error('Permission denied');
        error.name = 'NotAllowedError';
        throw error;
      }
      if (options.missing) {
        const error = new Error('Device not found');
        error.name = 'NotFoundError';
        throw error;
      }
      if (options.busy) {
        const error = new Error('Device busy');
        error.name = 'NotReadableError';
        throw error;
      }
      return makeStream(constraints);
    },
  };

  const document = {
    body: {
      appendChild(node) {
        node.parentNode = this;
        if (node.tagName === 'VIDEO') lastVideo = node;
      },
      removeChild(node) {
        if (node.parentNode === this) node.parentNode = null;
      },
    },
    createElement(tag) {
      if (tag === 'video') {
        return {
          tagName: 'VIDEO',
          style: {},
          attrs: {},
          srcObject: null,
          parentNode: null,
          readyState: options.videoReadyState === undefined ? 4 : options.videoReadyState,
          videoWidth: 640,
          videoHeight: 480,
          setAttribute(name, value) {
            this.attrs[name] = value;
          },
          play() {
            return Promise.resolve();
          },
          pause() {},
        };
      }
      if (tag === 'canvas') {
        return {
          width: 0,
          height: 0,
          getContext() {
            return {
              drawImage() {},
            };
          },
          toDataURL() {
            return options.videoReadyState === 0 ? 'data:,' : 'data:image/jpeg;base64,QUJD';
          },
        };
      }
      throw new Error('unexpected element: ' + tag);
    },
  };

  const storageData = options.storageData || {};
  const localStorage = {
    getItem(key) {
      return Object.prototype.hasOwnProperty.call(storageData, key)
        ? storageData[key]
        : null;
    },
    setItem(key, value) {
      storageData[key] = String(value);
    },
    removeItem(key) {
      delete storageData[key];
    },
  };
  const window = {
    isSecureContext: options.secure !== false,
    MediaRecorder: options.noRecorder ? undefined : FakeRecorder,
    localStorage,
    setTimeout,
    clearTimeout,
    setInterval,
    clearInterval,
  };
  const navigator = { mediaDevices: options.noMedia ? undefined : mediaDevices };
  const factory = new Function(
    'window',
    'navigator',
    'document',
    'Blob',
    'Uint8Array',
    'setTimeout',
    'clearTimeout',
    source
  );
  factory(window, navigator, document, Blob, Uint8Array, setTimeout, clearTimeout);
  return {
    api: window.AivaMedia,
    window,
    FakeRecorder,
    requests,
    get lastVideo() {
      return lastVideo;
    },
    lastCanvas() {
      return lastCanvas;
    },
  };
}

const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

(async () => {
  {
    const env = makeEnv();
    assert.strictEqual(env.api.isSupported(), true);
    assert.strictEqual(env.api.isActive('voice'), false);
    await env.api.start('voice');
    assert.strictEqual(env.api.isActive('voice'), true);
    assert.strictEqual(env.FakeRecorder.instances.length, 1);
    assert.strictEqual(env.FakeRecorder.instances[0].startedTimeslice, 200);
    assert.deepStrictEqual(env.requests[0], {
      audio: { echoCancellation: true, noiseSuppression: true },
    });
    await delay(20);
    const voice = await env.api.stop('voice');
    assert.deepStrictEqual(Array.from(voice.bytes), [1, 2, 3, 4, 5]);
    assert.strictEqual(voice.size, 5);
    assert.strictEqual(voice.mime, 'audio/webm');
    assert.strictEqual(env.api.isActive('voice'), false);
    assert.strictEqual(env.FakeRecorder.instances[0].stream.tracks[0].stopped, true);
    await assert.rejects(() => env.api.stop('voice'), /nosession/);
  }

  {
    const env = makeEnv();
    await env.api.start('circle');
    assert.strictEqual(env.api.isActive('circle'), true);
    assert.ok(env.requests[0].video);
    assert.strictEqual(env.requests[0].video.facingMode, 'user');
    assert.ok(env.requests[0].audio);
    assert.ok(env.lastVideo);
    assert.strictEqual(env.lastVideo.attrs.playsinline, '');
    assert.strictEqual(env.api.snapshot(), 'QUJD');
    await delay(20);
    const circle = await env.api.stop('circle');
    assert.deepStrictEqual(Array.from(circle.bytes), [1, 2, 3, 4, 5]);
    assert.strictEqual(circle.mime, 'video/webm');
    assert.strictEqual(env.api.snapshot(), '');
    assert.strictEqual(env.lastVideo.parentNode, null);
    assert.strictEqual(env.FakeRecorder.instances[0].stream.tracks[1].stopped, true);
  }

  {
    const env = makeEnv({ videoReadyState: 0 });
    await env.api.start('circle');
    assert.strictEqual(env.api.snapshot(), '');
    env.api.cancel('circle');
    assert.strictEqual(env.api.isActive('circle'), false);
    assert.strictEqual(env.FakeRecorder.instances[0].stream.tracks[1].stopped, true);
  }

  {
    const env = makeEnv();
    await env.api.start('voice');
    const first = env.FakeRecorder.instances[0];
    await env.api.start('circle');
    assert.strictEqual(env.FakeRecorder.instances.length, 2);
    assert.strictEqual(first.stream.tracks[0].stopped, true);
    assert.strictEqual(env.api.isActive('voice'), false);
    assert.strictEqual(env.api.isActive('circle'), true);
    env.api.cancel('voice');
    assert.strictEqual(env.api.isActive('circle'), true);
    env.api.cancel();
    assert.strictEqual(env.api.isActive('circle'), false);
  }

  {
    const env = makeEnv({ secure: false });
    assert.strictEqual(env.api.isSupported(), false);
    await assert.rejects(() => env.api.start('voice'), /insecure/);
  }
  {
    const env = makeEnv({ noMedia: true });
    assert.strictEqual(env.api.isSupported(), false);
  }
  {
    const env = makeEnv({ noRecorder: true });
    assert.strictEqual(env.api.isSupported(), false);
  }
  {
    const env = makeEnv({ deny: true });
    assert.strictEqual(env.api.isSupported(), true);
    await assert.rejects(() => env.api.start('voice'), /permission/);
    assert.strictEqual(env.api.isActive('voice'), false);
  }
  {
    const env = makeEnv({ missing: true });
    await assert.rejects(() => env.api.start('circle'), /notfound/);
  }
  {
    const env = makeEnv({ busy: true });
    await assert.rejects(() => env.api.start('voice'), /busy/);
  }

  {
    const env = makeEnv({
      supportedTypes: ['audio/mp4;codecs=mp4a.40.2', 'video/mp4'],
      defaultMime: 'video/mp4',
    });
    await env.api.start('voice');
    assert.strictEqual(env.requests[0].video, undefined);
    await env.api.start('circle');
    assert.deepStrictEqual(env.requests[1].audio, {
      echoCancellation: true,
      noiseSuppression: true,
    });
    await delay(20);
    const circle = await env.api.stop('circle');
    assert.strictEqual(circle.mime, 'video/mp4');
    assert.strictEqual(circle.mime, env.FakeRecorder.instances[1].mimeType);
  }

  {
    const env = makeEnv({ noInitialChunk: true });
    await env.api.start('voice');
    const recorder = env.FakeRecorder.instances[0];
    recorder.stop = function () {
      this.state = 'inactive';
      setTimeout(() => {
        if (this.onstop) this.onstop();
      }, 5);
    };
    await assert.rejects(() => env.api.stop('voice'), /empty/);
  }

  {
    const env = makeEnv();
    await env.api.start('voice');
    const recorder = env.FakeRecorder.instances[0];
    recorder.stop = function () {
      this.state = 'inactive';
      if (this.onerror) this.onerror({ error: new Error('encode failed') });
      if (this.onstop) this.onstop();
    };
    await assert.rejects(() => env.api.stop('voice'), /failed/);
  }

  {
    const env = makeEnv();
    const received = [];
    const port = {
      onmessage: null,
      postMessage(message) {
        received.push(message);
      },
    };
    env.api.attachPort(port);
    assert.strictEqual(received.length, 1);
    assert.strictEqual(received[0].type, 'state');
    assert.strictEqual(received[0].supported, true);
    assert.strictEqual(received[0].active.voice, false);
    assert.strictEqual(received[0].active.circle, false);

    port.onmessage({ data: { id: 7, method: 'start', args: ['voice'] } });
    await delay(20);
    let reply = received.find((message) => message.id === 7);
    assert.ok(reply && reply.ok);
    assert.strictEqual(reply.value, 'voice');
    assert.ok(
      received.some(
        (message) => message.type === 'state' && message.active.voice === true
      )
    );

    port.onmessage({ data: { id: 8, method: 'stop', args: ['voice'] } });
    await delay(30);
    reply = received.find((message) => message.id === 8);
    assert.ok(reply && reply.ok);
    assert.deepStrictEqual(Array.from(reply.bytes), [1, 2, 3, 4, 5]);
    assert.strictEqual(reply.mime, 'audio/webm');
    assert.strictEqual(reply.size, 5);
    assert.ok(
      received.some(
        (message) => message.type === 'state' && message.active.voice === false
      )
    );

    port.onmessage({ data: { id: 9, method: 'cancel', args: ['circle'] } });
    await delay(10);
    assert.ok(received.find((message) => message.id === 9 && message.ok));

    port.onmessage({
      data: { id: 10, method: 'storage_set', args: ['aiva_web_session', '{"token":"t"}'] },
    });
    await delay(10);
    assert.ok(received.find((message) => message.id === 10 && message.ok));
    assert.strictEqual(env.window.localStorage.getItem('aiva_web_session'), '{"token":"t"}');

    port.onmessage({
      data: { id: 11, method: 'storage_get', args: ['aiva_web_session'] },
    });
    await delay(10);
    reply = received.find((message) => message.id === 11);
    assert.ok(reply && reply.ok);
    assert.strictEqual(reply.value, '{"token":"t"}');

    port.onmessage({
      data: { id: 12, method: 'storage_remove', args: ['aiva_web_session'] },
    });
    await delay(10);
    assert.ok(received.find((message) => message.id === 12 && message.ok));

    port.onmessage({
      data: { id: 13, method: 'storage_get', args: ['aiva_web_session'] },
    });
    await delay(10);
    reply = received.find((message) => message.id === 13);
    assert.ok(reply && reply.ok);
    assert.strictEqual(reply.value, null);
  }

  {
    const sharedStorage = {};
    const first = makeEnv({ storageData: sharedStorage });
    assert.ok(first.window.AivaStorage);
    assert.strictEqual(await first.window.AivaStorage.get('aiva_web_session'), null);
    await first.window.AivaStorage.set('aiva_web_session', '{"token":"persisted"}');
    const reloaded = makeEnv({ storageData: sharedStorage });
    assert.strictEqual(
      await reloaded.window.AivaStorage.get('aiva_web_session'),
      '{"token":"persisted"}'
    );
    await reloaded.window.AivaStorage.remove('aiva_web_session');
    assert.strictEqual(
      await reloaded.window.AivaStorage.get('aiva_web_session'),
      null
    );
  }

  console.log('aiva-media.js helper tests passed');
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
