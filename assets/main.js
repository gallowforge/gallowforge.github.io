(function () {
  var root = document.documentElement;
  var calm = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  root.classList.add('js');

  // Theme switcher: System / Light / Dark
  var KEY = 'portfolio:theme';
  var COLOR = { light: '#f8f9fb', dark: '#06070a' };
  var sys = window.matchMedia ? matchMedia('(prefers-color-scheme: light)') : null;
  var seg = document.querySelector('[data-theme-seg]');
  var modeBtns = seg ? [].slice.call(seg.querySelectorAll('[data-mode]')) : [];
  var metaScheme = document.querySelector('meta[name="color-scheme"]');
  var metaColors = [].slice.call(document.querySelectorAll('meta[name="theme-color"]'));
  metaColors.forEach(function (m) {
    if (!m.hasAttribute('data-media')) m.setAttribute('data-media', m.getAttribute('media') || '');
  });

  var kept = function () {
    try {
      var t = localStorage.getItem(KEY);
      return t === 'light' || t === 'dark' ? t : 'system';
    } catch (e) { return 'system'; }
  };
  var mode = kept();

  var apply = function () {
    var theme = mode === 'system' ? (sys && sys.matches ? 'light' : 'dark') : mode;
    root.setAttribute('data-theme', theme);
    root.setAttribute('data-theme-mode', mode);
    if (metaScheme) metaScheme.content = mode === 'system' ? 'dark light' : mode;
    metaColors.forEach(function (m) {
      var media = m.getAttribute('data-media');
      if (mode === 'system') {
        if (media) m.setAttribute('media', media);
        m.content = /light/.test(media) ? COLOR.light : COLOR.dark;
      } else {
        m.removeAttribute('media');
        m.content = COLOR[mode];
      }
    });
    modeBtns.forEach(function (b) {
      var on = b.dataset.mode === mode;
      b.setAttribute('aria-checked', on ? 'true' : 'false');
      b.tabIndex = on ? 0 : -1;
    });
  };

  var choose = function (next, focus) {
    mode = next;
    try {
      if (mode === 'system') localStorage.removeItem(KEY);
      else localStorage.setItem(KEY, mode);
    } catch (e) {}
    apply();
    if (focus) modeBtns.forEach(function (b) { if (b.dataset.mode === mode) b.focus(); });
  };

  apply();
  if (sys) {
    var onSys = function () { if (mode === 'system') apply(); };
    if (sys.addEventListener) sys.addEventListener('change', onSys);
    else if (sys.addListener) sys.addListener(onSys);
  }
  window.addEventListener('storage', function (e) {
    if (e.key === KEY || e.key === null) { mode = kept(); apply(); }
  });
  modeBtns.forEach(function (b, i) {
    b.addEventListener('click', function () { choose(b.dataset.mode, false); });
    b.addEventListener('keydown', function (e) {
      var step = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 0;
      var to = e.key === 'Home' ? 0 : e.key === 'End' ? modeBtns.length - 1 : step ? (i + step + modeBtns.length) % modeBtns.length : -1;
      if (to < 0) return;
      e.preventDefault();
      choose(modeBtns[to].dataset.mode, true);
    });
  });

  // Copy email buttons
  document.querySelectorAll('[data-copy]').forEach(function (b) {
    var label = b.textContent;
    b.addEventListener('click', function () {
      var done = function () {
        b.classList.add('ok');
        b.textContent = 'Copied';
        setTimeout(function () { b.classList.remove('ok'); b.textContent = label; }, 1600);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(b.dataset.copy).then(done);
      }
    });
  });

  // Scroll reveal
  var rise = document.querySelectorAll('[data-rise]');
  if (calm || !('IntersectionObserver' in window)) {
    rise.forEach(function (el) { el.classList.add('is-in'); });
  } else {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) { en.target.classList.add('is-in'); io.unobserve(en.target); }
      });
    }, { rootMargin: '0px 0px -6% 0px' });
    rise.forEach(function (el) { io.observe(el); });
  }

  // Nav scroll spy
  var links = [].slice.call(document.querySelectorAll('[data-spy]'));
  if (links.length && 'IntersectionObserver' in window) {
    var spy = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        links.forEach(function (a) { a.classList.toggle('is-on', a.dataset.spy === en.target.id); });
      });
    }, { rootMargin: '-40% 0px -52% 0px' });
    links.forEach(function (a) {
      var s = document.getElementById(a.dataset.spy);
      if (s) spy.observe(s);
    });
  }
})();
