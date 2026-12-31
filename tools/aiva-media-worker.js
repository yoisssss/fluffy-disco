/* AIVA_MEDIA_WORKER_BRIDGE */
(function () {
  'use strict';
  if (self.AivaMedia) return;

  var port = null;
  var supported = false;
  var active = { voice: false, circle: false };
  var snapshot = '';
  var sequence = 0;
  var pending = {};

  function settle(message) {
    var entry = pending[message.id];
    if (!entry) return;
    delete pending[message.id];
    if (!message.ok) {
      var text = (message.code ? message.code + ': ' : '') + (message.error || 'failed');
      var error = new Error(text);
      if (message.code) error.aivaCode = message.code;
      entry.reject(error);
      return;
    }
    if (message.method === 'stop') {
      var bytes = message.bytes instanceof Uint8Array
        ? message.bytes
        : new Uint8Array(message.bytes || []);
      entry.resolve({
        bytes: bytes,
        mime: message.mime || '',
        size: message.size || bytes.byteLength,
      });
      return;
    }
    entry.resolve(message.value);
  }

  function installPort(nextPort) {
    port = nextPort;
    port.onmessage = function (event) {
      var message = event && event.data;
      if (!message || typeof message !== 'object') return;
      if (message.type === 'state') {
        supported = Boolean(message.supported);
        if (message.active) {
          active = {
            voice: Boolean(message.active.voice),
            circle: Boolean(message.active.circle),
          };
        }
        if (typeof message.snapshot === 'string') snapshot = message.snapshot;
        return;
      }
      settle(message);
    };
    if (typeof port.start === 'function') {
      try {
        port.start();
      } catch (error) {}
    }
  }

  function call(method, args) {
    return new Promise(function (resolve, reject) {
      if (!port) {
        reject(new Error('unsupported: media bridge missing'));
        return;
      }
      var id = ++sequence;
      pending[id] = { resolve: resolve, reject: reject };
      try {
        port.postMessage({ id: id, method: method, args: args || [] });
      } catch (error) {
        delete pending[id];
        reject(error);
      }
    });
  }

  self.AivaMedia = {
    isSupported: function () {
      return supported;
    },
    start: function (kind) {
      return call('start', [kind]);
    },
    stop: function (kind) {
      return call('stop', [kind]);
    },
    cancel: function (kind) {
      call('cancel', [kind]).catch(function () {});
    },
    isActive: function (kind) {
      return Boolean(active[kind]);
    },
    snapshot: function () {
      return snapshot;
    },
  };

  self.AivaStorage = {
    get: function (key) {
      return call('storage_get', [key]);
    },
    set: function (key, value) {
      return call('storage_set', [key, value]);
    },
    remove: function (key) {
      return call('storage_remove', [key]);
    },
  };

  var previousOnMessage = self.onmessage;
  self.onmessage = function (event) {
    var data = event && event.data;
    if (data && data.aivaMediaPort) {
      installPort(data.aivaMediaPort);
    }
    if (typeof previousOnMessage === 'function') {
      return previousOnMessage.call(self, event);
    }
  };
})();
