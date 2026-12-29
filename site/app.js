(() => {
  'use strict';

  // Direct visits to the original GitHub Pages URL are dropped and sent to the
  // official domain. The custom domains are FreeDNS framesets, so inside them
  // the page still runs on yoisssss.github.io; ancestorOrigins/referrer tell us
  // whether the outer page is one of the allowed domains.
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
    // Framed, but the parent origin is unavailable (older mobile browsers):
    // assume the official frameset instead of nesting it inside itself forever.
    return !checked;
  };
  if (hostOf(window.location.href) === GITHUB_PAGES_HOST && !isInsideAllowedFrame()) {
    window.location.replace('http://aiva.jumpingcrab.com/');
    return;
  }

  const root = document.documentElement;
  const topbar = document.getElementById('topbar');
  const video = document.getElementById('space-video');
  const dialog = document.getElementById('ios-dialog');
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

  // External links opened in a new tab must never get window.opener access,
  // including links which scripts add to the page after initial render.
  const hardenExternalLinks = (scope) => {
    (scope || document).querySelectorAll('a[target="_blank"]').forEach((link) => {
      const rel = new Set((link.getAttribute('rel') || '').split(/\s+/).filter(Boolean));
      rel.add('noopener');
      rel.add('noreferrer');
      link.setAttribute('rel', Array.from(rel).join(' '));
    });
  };
  hardenExternalLinks(document);
  if ('MutationObserver' in window) {
    const linkObserver = new MutationObserver(() => hardenExternalLinks(document));
    linkObserver.observe(document.body, { childList: true, subtree: true });
  }

  // Keep the header legible once the page starts scrolling. Throttle to one
  // style update per animation frame so scrolling stays cheap.
  let headerFrame = 0;
  const updateHeader = () => {
    if (topbar) topbar.classList.toggle('is-scrolled', window.scrollY > 18);
  };
  const onScroll = () => {
    if (headerFrame) return;
    headerFrame = requestAnimationFrame(() => {
      headerFrame = 0;
      updateHeader();
    });
  };
  updateHeader();
  window.addEventListener('scroll', onScroll, { passive: true });

  // The background video is decorative: paint the poster first, then start the
  // clip after load so it does not compete with fonts/CSS or block first input.
  const mobileVideoSrc = video ? video.dataset.mobileSrc : '';
  const smallScreen = window.matchMedia('(max-width: 720px)');
  const connection = navigator.connection || navigator.mozConnection || navigator.webkitConnection || {};
  const saveData = Boolean(connection.saveData) || /(^|-)2g$/.test(connection.effectiveType || '');
  let videoStarted = false;
  let videoTimer = 0;

  const playVideo = () => {
    if (!video) return;
    const playing = video.play();
    if (playing && typeof playing.catch === 'function') playing.catch(() => {});
  };

  const loadVideo = () => {
    videoTimer = 0;
    if (!video || videoStarted || reduceMotion.matches || saveData) return;
    if (document.visibilityState === 'hidden') return;
    videoStarted = true;
    const source = smallScreen.matches && mobileVideoSrc ? mobileVideoSrc : video.dataset.src;
    if (source) video.src = source;
    video.load();
    if (video.readyState >= 2) playVideo();
    else video.addEventListener('canplay', playVideo, { once: true });
  };

  const scheduleVideo = () => {
    if (!video || videoStarted || videoTimer || reduceMotion.matches || saveData) return;
    if (document.visibilityState === 'hidden') return;
    if ('requestIdleCallback' in window) {
      videoTimer = window.requestIdleCallback(loadVideo, { timeout: 600 });
    } else {
      videoTimer = window.setTimeout(loadVideo, 200);
    }
  };

  const cancelScheduledVideo = () => {
    if (!videoTimer) return;
    if ('cancelIdleCallback' in window) window.cancelIdleCallback(videoTimer);
    else clearTimeout(videoTimer);
    videoTimer = 0;
  };

  if (document.readyState === 'complete') scheduleVideo();
  else window.addEventListener('load', scheduleVideo, { once: true });

  const syncVideoPreference = () => {
    if (!video) return;
    if (reduceMotion.matches || saveData) {
      cancelScheduledVideo();
      video.pause();
    } else if (videoStarted) {
      playVideo();
    } else {
      scheduleVideo();
    }
  };
  if (typeof reduceMotion.addEventListener === 'function') {
    reduceMotion.addEventListener('change', syncVideoPreference);
  }
  document.addEventListener('visibilitychange', () => {
    if (!video) return;
    if (document.hidden) {
      video.pause();
    } else if (!reduceMotion.matches && !saveData) {
      if (videoStarted) playVideo();
      else scheduleVideo();
    }
  });
  window.addEventListener('pagehide', () => {
    if (video) video.pause();
  });

  // iOS release warning dialog.
  const openers = document.querySelectorAll('[data-ios-open]');
  const closers = document.querySelectorAll('[data-ios-close]');
  let lastTrigger = null;

  const openDialog = (trigger) => {
    if (!dialog) return;
    lastTrigger = trigger || null;
    if (typeof dialog.showModal === 'function') {
      if (!dialog.open) dialog.showModal();
    } else {
      dialog.setAttribute('open', '');
      dialog.setAttribute('role', 'dialog');
      dialog.setAttribute('aria-modal', 'true');
      const firstClose = dialog.querySelector('[data-ios-close]');
      if (firstClose) firstClose.focus();
    }
    root.classList.add('modal-open');
  };

  const closeDialog = () => {
    if (!dialog) return;
    const trigger = lastTrigger;
    lastTrigger = null;
    if (typeof dialog.close === 'function') {
      if (dialog.open) dialog.close();
    } else {
      dialog.removeAttribute('open');
      root.classList.remove('modal-open');
    }
    if (trigger && typeof trigger.focus === 'function') trigger.focus();
  };

  openers.forEach((opener) => {
    opener.addEventListener('click', (event) => {
      if (!dialog) return;
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      openDialog(opener);
    });
  });
  closers.forEach((button) => button.addEventListener('click', closeDialog));

  if (dialog) {
    dialog.addEventListener('close', () => root.classList.remove('modal-open'));
    dialog.addEventListener('cancel', () => root.classList.remove('modal-open'));
    dialog.addEventListener('click', (event) => {
      if (event.target === dialog) closeDialog();
    });
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && dialog.hasAttribute('open')) closeDialog();
    });
  }

  // Reveal sections as they enter the viewport. Content stays visible if
  // scripts fail: the initial hidden state is only applied after setup.
  const revealItems = document.querySelectorAll('.reveal');
  if (revealItems.length) {
    if ('IntersectionObserver' in window && !reduceMotion.matches) {
      root.classList.add('reveal-ready');
      const observer = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (entry.isIntersecting) {
              entry.target.classList.add('is-visible');
              observer.unobserve(entry.target);
            }
          });
        },
        { threshold: 0.12, rootMargin: '0px 0px -6% 0px' }
      );
      revealItems.forEach((item) => observer.observe(item));
      if (typeof reduceMotion.addEventListener === 'function') {
        reduceMotion.addEventListener(
          'change',
          (event) => {
            if (!event.matches) return;
            observer.disconnect();
            root.classList.remove('reveal-ready');
            revealItems.forEach((item) => item.classList.add('is-visible'));
          },
          { once: true }
        );
      }
    } else {
      revealItems.forEach((item) => item.classList.add('is-visible'));
    }
  }
})();
