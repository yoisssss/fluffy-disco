'use strict';

const assert = require('assert');
const fs = require('fs');
const vm = require('vm');

const [guardFile, mode] = process.argv.slice(2);
if (!guardFile || (mode !== 'app' && mode !== 'site')) {
  throw new Error('usage: node domain_guard_harness.cjs <guard-file> <app|site>');
}

const source = fs.readFileSync(guardFile, 'utf8');

function check(name, options, expected) {
  let replaced = null;
  const window = {
    location: {
      href: options.href,
      pathname: new URL(options.href).pathname,
      ancestorOrigins: options.ancestors || [],
      replace(value) {
        replaced = value;
      },
    },
  };
  window.self = window;
  window.top = options.topSelf === false ? {} : window;
  const document = { referrer: options.referrer || '' };
  window.document = document;
  vm.runInNewContext(source, { window, document, URL }, { filename: guardFile });
  assert.strictEqual(
    replaced,
    expected,
    `${name}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(replaced)}`
  );
}

if (mode === 'app') {
  check('direct root', { href: 'https://yoisssss.github.io/fluffy-disco/' }, 'https://aiva-4fv.pages.dev/');
  check(
    'direct landing',
    { href: 'https://yoisssss.github.io/fluffy-disco/site/' },
    'https://aiva-4fv.pages.dev/site/'
  );
  check(
    'strangled frame',
    {
      href: 'https://yoisssss.github.io/fluffy-disco/',
      topSelf: false,
      ancestors: ['http://aiva.strangled.net'],
    },
    null
  );
  check(
    'jumpingcrab frame',
    {
      href: 'https://yoisssss.github.io/fluffy-disco/site/',
      topSelf: false,
      ancestors: ['http://aiva.jumpingcrab.com'],
    },
    null
  );
  check(
    'referrer allowed frame',
    {
      href: 'https://yoisssss.github.io/fluffy-disco/',
      topSelf: false,
      referrer: 'http://aiva.strangled.net/',
    },
    null
  );
  check(
    'old browser frame fallback',
    { href: 'https://yoisssss.github.io/fluffy-disco/', topSelf: false },
    null
  );
  check('other host', { href: 'http://aiva.strangled.net/' }, null);
  check(
    'unknown frame',
    {
      href: 'https://yoisssss.github.io/fluffy-disco/',
      topSelf: false,
      ancestors: ['https://evil.example'],
    },
    'https://aiva-4fv.pages.dev/'
  );
} else {
  check(
    'direct landing',
    { href: 'https://yoisssss.github.io/fluffy-disco/site/' },
    'https://aiva-4fv.pages.dev/site/'
  );
  check(
    'strangled frame',
    {
      href: 'https://yoisssss.github.io/fluffy-disco/site/',
      topSelf: false,
      ancestors: ['http://aiva.strangled.net'],
    },
    null
  );
  check(
    'jumpingcrab frame',
    {
      href: 'https://yoisssss.github.io/fluffy-disco/site/',
      topSelf: false,
      ancestors: ['http://aiva.jumpingcrab.com'],
    },
    null
  );
  check(
    'referrer allowed frame',
    {
      href: 'https://yoisssss.github.io/fluffy-disco/site/',
      topSelf: false,
      referrer: 'http://aiva.jumpingcrab.com/',
    },
    null
  );
  check(
    'old browser frame fallback',
    { href: 'https://yoisssss.github.io/fluffy-disco/site/', topSelf: false },
    null
  );
  check('other host', { href: 'http://aiva.strangled.net/' }, null);
  check(
    'unknown frame',
    {
      href: 'https://yoisssss.github.io/fluffy-disco/site/',
      topSelf: false,
      ancestors: ['https://evil.example'],
    },
    'https://aiva-4fv.pages.dev/site/'
  );
}

console.log(`domain guard tests passed: ${mode}`);
