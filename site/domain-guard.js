(() => {
  'use strict';

  // Direct visits to the GitHub Pages landing are sent to the official domain.
  // The custom domains are FreeDNS framesets, so inside them the page still
  // runs on yoisssss.github.io; ancestorOrigins/referrer tell us whether the
  // outer page is one of the allowed domains.
  const GITHUB_PAGES_HOST = 'yoisssss.github.io';
  const ALLOWED_FRAME_HOSTS = ['aiva.strangled.net', 'aiva.jumpingcrab.com'];
  const hostOf = (value) => {
    try {
      return new URL(value).hostname.toLowerCase();
    } catch (error) {
      return '';
    }
  };
  const isInsideAllowedFrame = () => {
    if (window.top === window.self) return false;
    let checked = false;
    try {
      const ancestors = window.location.ancestorOrigins || [];
      if (ancestors.length) {
        checked = true;
        if (Array.from(ancestors).some((origin) => ALLOWED_FRAME_HOSTS.includes(hostOf(origin)))) {
          return true;
        }
      }
    } catch (error) {}
    if (!checked) {
      const referrerHost = document.referrer ? hostOf(document.referrer) : '';
      if (referrerHost) return ALLOWED_FRAME_HOSTS.includes(referrerHost);
    }
    return !checked;
  };
  if (hostOf(window.location.href) === GITHUB_PAGES_HOST && !isInsideAllowedFrame()) {
    window.location.replace('http://aiva.jumpingcrab.com/');
  }
})();
