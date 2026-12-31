'use strict';

(function () {
  var AUDIO_MIME_TYPES = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/mp4;codecs=mp4a.40.2',
    'audio/mp4',
    'audio/ogg;codecs=opus',
    'audio/ogg',
  ];
  var VIDEO_MIME_TYPES = [
    'video/webm;codecs=vp9,opus',
    'video/webm;codecs=vp8,opus',
    'video/webm',
    'video/mp4;codecs=avc1.42E01E,mp4a.40.2',
    'video/mp4',
  ];
  var FALLBACK_MIME = {
    voice: 'audio/webm',
    circle: 'video/webm',
  };
  var session = null;
  var previewCanvas = null;

  function secureContextAvailable() {
    return Boolean(
      window.isSecureContext &&
      navigator.mediaDevices &&
      typeof navigator.mediaDevices.getUserMedia === 'function' &&
      typeof window.MediaRecorder === 'function'
    );
  }

  function makeError(code, detail) {
    var suffix = detail ? ': ' + detail : '';
    var error = new Error(code + suffix);
    error.aivaCode = code;
    return error;
  }

  function describeError(error) {
    return (error && (error.message || error.name)) || 'unknown';
  }

  function classifyMediaError(error) {
    var name = error && error.name;
    if (!secureContextAvailable()) return 'insecure';
    if (name === 'NotAllowedError' || name === 'SecurityError' || name === 'PermissionDeniedError') {
      return 'permission';
    }
    if (name === 'NotFoundError' || name === 'DevicesNotFoundError' || name === 'OverconstrainedError') {
      return 'notfound';
    }
    if (name === 'NotReadableError' || name === 'TrackStartError' || name === 'AbortError') {
      return 'busy';
    }
    if (name === 'NotSupportedError' || name === 'TypeError') return 'unsupported';
    return 'failed';
  }

  function normalizeMime(value, kind) {
    var base = String(value || '').split(';')[0].trim().toLowerCase();
    if (base) return base;
    return FALLBACK_MIME[kind] || '';
  }

  function pickMime(kind) {
    var candidates = kind === 'circle' ? VIDEO_MIME_TYPES : AUDIO_MIME_TYPES;
    for (var i = 0; i < candidates.length; i += 1) {
      try {
        if (window.MediaRecorder.isTypeSupported(candidates[i])) return candidates[i];
      } catch (error) {}
    }
    return '';
  }

  function detachPreview(current) {
    var video = current && current.video;
    if (!video) return;
    try {
      video.pause();
    } catch (error) {}
    try {
      video.srcObject = null;
    } catch (error) {}
    try {
      if (video.parentNode) video.parentNode.removeChild(video);
    } catch (error) {}
    current.video = null;
  }

  function stopStream(stream) {
    if (!stream) return;
    try {
      var tracks = stream.getTracks();
      for (var i = 0; i < tracks.length; i += 1) {
        try {
          tracks[i].stop();
        } catch (error) {}
      }
    } catch (error) {}
  }

  function clearRecorderHandlers(recorder) {
    if (!recorder) return;
    try {
      recorder.ondataavailable = null;
      recorder.onstop = null;
      recorder.onerror = null;
    } catch (error) {}
  }

  function readBlobBytes(blob) {
    if (typeof blob.arrayBuffer === 'function') return blob.arrayBuffer();
    return new Promise(function (resolve, reject) {
      var reader = new FileReader();
      reader.onload = function () {
        resolve(reader.result);
      };
      reader.onerror = function () {
        reject(reader.error || new Error('blob read failed'));
      };
      reader.readAsArrayBuffer(blob);
    });
  }

  function disposeSession(current, stopRecorder) {
    if (!current) return;
    detachPreview(current);
    stopStream(current.stream);
    if (stopRecorder && current.recorder && current.recorder.state !== 'inactive') {
      try {
        current.recorder.stop();
      } catch (error) {}
    }
    clearRecorderHandlers(current.recorder);
  }

  function attachPreview(current) {
    var video = document.createElement('video');
    video.muted = true;
    video.defaultMuted = true;
    video.playsInline = true;
    video.setAttribute('playsinline', '');
    video.setAttribute('aria-hidden', 'true');
    video.style.cssText = 'position:fixed;left:0;top:0;width:2px;height:2px;opacity:0.01;pointer-events:none;';
    video.srcObject = current.stream;
    try {
      if (document.body) document.body.appendChild(video);
    } catch (error) {}
    current.video = video;
    try {
      var started = video.play();
      if (started && typeof started.catch === 'function') started.catch(function () {});
    } catch (error) {}
  }

  async function start(kind) {
    if (kind !== 'voice' && kind !== 'circle') {
      throw makeError('unsupported', 'unknown kind');
    }
    cancel();
    if (!secureContextAvailable()) {
      throw makeError('insecure', 'secure context required');
    }
    var constraints = kind === 'circle'
      ? {
          audio: { echoCancellation: true, noiseSuppression: true },
          video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 640 } },
        }
      : { audio: { echoCancellation: true, noiseSuppression: true } };
    var stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia(constraints);
    } catch (error) {
      throw makeError(classifyMediaError(error), describeError(error));
    }
    var current = {
      kind: kind,
      stream: stream,
      recorder: null,
      chunks: [],
      mime: '',
      stopping: null,
      error: null,
      video: null,
    };
    try {
      var selectedMime = pickMime(kind);
      var options = selectedMime ? { mimeType: selectedMime } : {};
      try {
        current.recorder = new window.MediaRecorder(stream, options);
      } catch (firstError) {
        if (!selectedMime) throw firstError;
        current.recorder = new window.MediaRecorder(stream);
      }
      current.mime = normalizeMime(current.recorder.mimeType || selectedMime, kind);
      current.recorder.ondataavailable = function (event) {
        if (event && event.data && event.data.size > 0) current.chunks.push(event.data);
      };
      current.recorder.onerror = function (event) {
        current.error = (event && event.error) || new Error('recorder failed');
      };
      current.recorder.start(200);
    } catch (error) {
      detachPreview(current);
      stopStream(stream);
      clearRecorderHandlers(current.recorder);
      var code = classifyMediaError(error);
      if (code === 'failed') code = 'unsupported';
      throw makeError(code, describeError(error));
    }
    if (kind === 'circle') attachPreview(current);
    session = current;
    return kind;
  }

  function stop(kind) {
    var current = session;
    if (!current || current.kind !== kind) {
      return Promise.reject(makeError('nosession', 'no active recording'));
    }
    if (current.stopping) return current.stopping;
    current.stopping = new Promise(function (resolve, reject) {
      var settled = false;
      function finish() {
        if (settled) return;
        settled = true;
        try {
          var chunks = current.chunks.slice();
          var mime = normalizeMime(
            (current.recorder && current.recorder.mimeType) || current.mime,
            current.kind
          );
          detachPreview(current);
          stopStream(current.stream);
          clearRecorderHandlers(current.recorder);
          if (session === current) session = null;
          if (current.error) {
            reject(makeError('failed', describeError(current.error)));
            return;
          }
          if (!chunks.length) {
            reject(makeError('empty', 'recording is empty'));
            return;
          }
          var blob = new Blob(chunks, { type: mime });
          if (!blob.size) {
            reject(makeError('empty', 'recording is empty'));
            return;
          }
          readBlobBytes(blob).then(
            function (buffer) {
              resolve({ bytes: new Uint8Array(buffer), mime: mime, size: buffer.byteLength });
            },
            function (error) {
              reject(makeError('failed', describeError(error)));
            }
          );
        } catch (error) {
          reject(makeError('failed', describeError(error)));
        }
      }
      var recorder = current.recorder;
      if (!recorder || recorder.state === 'inactive') {
        finish();
        return;
      }
      var timer = window.setTimeout(function () {
        if (!settled) finish();
      }, 2500);
      recorder.onstop = function () {
        window.clearTimeout(timer);
        finish();
      };
      try {
        recorder.stop();
      } catch (error) {
        current.error = current.error || error;
        window.clearTimeout(timer);
        finish();
      }
    });
    return current.stopping;
  }

  function cancel(kind) {
    var current = session;
    if (!current) return;
    if (kind && current.kind !== kind) return;
    session = null;
    disposeSession(current, true);
  }

  function isActive(kind) {
    return Boolean(
      session &&
      session.kind === kind &&
      session.recorder &&
      session.recorder.state === 'recording'
    );
  }

  function snapshot() {
    var current = session;
    if (!current || current.kind !== 'circle') return '';
    var video = current.video;
    if (!video || video.readyState < 2 || !video.videoWidth || !video.videoHeight) return '';
    try {
      if (!previewCanvas) previewCanvas = document.createElement('canvas');
      var size = 256;
      previewCanvas.width = size;
      previewCanvas.height = size;
      var ctx = previewCanvas.getContext('2d');
      if (!ctx) return '';
      var side = Math.min(video.videoWidth, video.videoHeight);
      var sx = (video.videoWidth - side) / 2;
      var sy = (video.videoHeight - side) / 2;
      ctx.drawImage(video, sx, sy, side, side, 0, 0, size, size);
      var dataUrl = previewCanvas.toDataURL('image/jpeg', 0.72);
      var comma = dataUrl.indexOf(',');
      return comma >= 0 ? dataUrl.slice(comma + 1) : '';
    } catch (error) {
      return '';
    }
  }

  function storageGet(key) {
    if (!window.localStorage) throw new Error('localStorage unavailable');
    var value = window.localStorage.getItem(String(key));
    return value === null || value === undefined ? null : String(value);
  }

  function storageSet(key, value) {
    if (!window.localStorage) throw new Error('localStorage unavailable');
    window.localStorage.setItem(String(key), String(value));
    return true;
  }

  function storageRemove(key) {
    if (!window.localStorage) throw new Error('localStorage unavailable');
    window.localStorage.removeItem(String(key));
    return true;
  }

  function attachPort(port) {
    if (!port || typeof port.postMessage !== 'function') return;
    var snapshotTimer = null;
    function activeState() {
      return { voice: isActive('voice'), circle: isActive('circle') };
    }
    function sendState() {
      var active = activeState();
      var message = {
        type: 'state',
        supported: secureContextAvailable(),
        active: active,
      };
      if (active.circle) message.snapshot = snapshot();
      try {
        port.postMessage(message);
      } catch (error) {}
    }
    function ensureSnapshotTimer() {
      if (snapshotTimer !== null || typeof window.setInterval !== 'function') return;
      snapshotTimer = window.setInterval(sendState, 150);
    }
    function stopSnapshotTimerIfIdle() {
      if (snapshotTimer === null) return;
      if (isActive('circle')) return;
      if (typeof window.clearInterval === 'function') {
        window.clearInterval(snapshotTimer);
      }
      snapshotTimer = null;
    }
    function reply(id, method, payload, transfer) {
      var message = { id: id, method: method, ok: true };
      for (var key in payload) {
        if (Object.prototype.hasOwnProperty.call(payload, key)) {
          message[key] = payload[key];
        }
      }
      try {
        if (transfer && transfer.length) port.postMessage(message, transfer);
        else port.postMessage(message);
      } catch (error) {
        try {
          port.postMessage({
            id: id,
            method: method,
            ok: false,
            error: describeError(error),
          });
        } catch (ignored) {}
      }
    }
    function fail(id, method, error) {
      var message = {
        id: id,
        method: method,
        ok: false,
        error: describeError(error),
      };
      if (error && error.aivaCode) message.code = error.aivaCode;
      try {
        port.postMessage(message);
      } catch (ignored) {}
    }
    port.onmessage = function (event) {
      var request = event && event.data;
      if (!request || typeof request !== 'object') return;
      var id = request.id;
      var method = request.method;
      var args = Array.isArray(request.args) ? request.args : [];
      if (method === 'start' || method === 'stop') {
        var promise = method === 'start' ? start(args[0]) : stop(args[0]);
        promise.then(
          function (value) {
            if (method === 'stop') {
              reply(
                id,
                method,
                {
                  bytes: value.bytes,
                  mime: value.mime,
                  size: value.size,
                },
                value.bytes && value.bytes.buffer ? [value.bytes.buffer] : null
              );
            } else {
              reply(id, method, { value: value });
              if (args[0] === 'circle') ensureSnapshotTimer();
            }
            sendState();
            if (method === 'stop') stopSnapshotTimerIfIdle();
          },
          function (error) {
            fail(id, method, error);
            sendState();
          }
        );
        return;
      }
      if (method === 'cancel') {
        cancel(args[0]);
        sendState();
        stopSnapshotTimerIfIdle();
        reply(id, method, {});
        return;
      }
      if (method === 'storage_get') {
        try {
          reply(id, method, { value: storageGet(args[0]) });
        } catch (error) {
          fail(id, method, makeError('storage', describeError(error)));
        }
        return;
      }
      if (method === 'storage_set') {
        try {
          reply(id, method, { value: storageSet(args[0], args[1]) });
        } catch (error) {
          fail(id, method, makeError('storage', describeError(error)));
        }
        return;
      }
      if (method === 'storage_remove') {
        try {
          reply(id, method, { value: storageRemove(args[0]) });
        } catch (error) {
          fail(id, method, makeError('storage', describeError(error)));
        }
      }
    };
    sendState();
  }

  window.AivaMedia = {
    isSupported: secureContextAvailable,
    start: start,
    stop: stop,
    cancel: cancel,
    isActive: isActive,
    snapshot: snapshot,
    attachPort: attachPort,
  };

  window.AivaStorage = {
    get: function (key) {
      return Promise.resolve().then(function () {
        return storageGet(key);
      });
    },
    set: function (key, value) {
      return Promise.resolve().then(function () {
        return storageSet(key, value);
      });
    },
    remove: function (key) {
      return Promise.resolve().then(function () {
        return storageRemove(key);
      });
    },
  };

  var NativeWorker = window.Worker;
  if (typeof NativeWorker === 'function' && typeof window.MessageChannel === 'function') {
    var BridgedWorker = function (url, options) {
      var worker = new NativeWorker(url, options);
      if (/python-worker\.js(?:[?#]|$)/.test(String(url))) {
        var channel = new window.MessageChannel();
        attachPort(channel.port1);
        var nativePostMessage = worker.postMessage.bind(worker);
        var bridgeAttached = false;
        worker.postMessage = function (message, transfer) {
          if (!bridgeAttached && message && typeof message === 'object') {
            bridgeAttached = true;
            message.aivaMediaPort = channel.port2;
            var transferList = Array.isArray(transfer) ? transfer.slice() : [];
            transferList.push(channel.port2);
            return nativePostMessage(message, transferList);
          }
          return nativePostMessage(message, transfer);
        };
      }
      return worker;
    };
    BridgedWorker.prototype = NativeWorker.prototype;
    try {
      window.Worker = BridgedWorker;
    } catch (error) {}
  }
})();
