(() => {
  'use strict';

  const root = document.documentElement;
  const topbar = document.getElementById('topbar');
  const video = document.getElementById('space-video');
  const dialog = document.getElementById('ios-dialog');
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

  // Keep the header legible once the page starts scrolling.
  const updateHeader = () => {
    if (topbar) topbar.classList.toggle('is-scrolled', window.scrollY > 18);
  };
  updateHeader();
  window.addEventListener('scroll', updateHeader, { passive: true });

  // The background video is ambient only: pause it for reduced-motion users.
  const syncVideoPreference = () => {
    if (!video) return;
    if (reduceMotion.matches) {
      video.pause();
    } else {
      const playing = video.play();
      if (playing && typeof playing.catch === 'function') playing.catch(() => {});
    }
  };
  syncVideoPreference();
  if (typeof reduceMotion.addEventListener === 'function') {
    reduceMotion.addEventListener('change', syncVideoPreference);
  }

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
