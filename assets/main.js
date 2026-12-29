// The page works without any of this. Each block adds one thing and fails quietly.
(function () {
  var root = document.documentElement;
  var calm = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  root.classList.add('js');

  // Theme: System (the default, follows the device live), Light or Dark. Light and Dark are kept on this device;
  // System keeps nothing. The control is a radio group: click a mode, or use the arrow keys.
  var KEY = 'portfolio:theme';
  var COLOR = { light: '#f6f7f9', dark: '#07090c' };
  var sys = window.matchMedia ? matchMedia('(prefers-color-scheme: light)') : null;
  var seg = document.querySelector('[data-theme-seg]');
  var modeBtns = seg ? [].slice.call(seg.querySelectorAll('[data-mode]')) : [];
  var metaScheme = document.querySelector('meta[name="color-scheme"]');
  var metaColors = [].slice.call(document.querySelectorAll('meta[name="theme-color"]'));
  metaColors.forEach(function (m) { if (!m.hasAttribute('data-media')) m.setAttribute('data-media', m.getAttribute('media') || ''); });
  var kept = function () { try { var t = localStorage.getItem(KEY); return t === 'light' || t === 'dark' ? t : 'system'; } catch (e) { return 'system'; } };
  var mode = kept();
  var apply = function (swap) {
    var theme = mode === 'system' ? (sys && sys.matches ? 'light' : 'dark') : mode;
    if (swap) root.classList.add('theme-swap');
    root.setAttribute('data-theme', theme);
    root.setAttribute('data-theme-mode', mode);
    if (metaScheme) metaScheme.content = mode === 'system' ? 'light dark' : mode;
    metaColors.forEach(function (m) {
      var media = m.getAttribute('data-media');
      if (mode === 'system') { if (media) m.setAttribute('media', media); m.content = /light/.test(media) ? COLOR.light : COLOR.dark; }
      else { m.removeAttribute('media'); m.content = COLOR[mode]; }
    });
    modeBtns.forEach(function (b) {
      var on = b.dataset.mode === mode;
      b.setAttribute('aria-checked', on ? 'true' : 'false');
      b.tabIndex = on ? 0 : -1;
    });
    if (seg) seg.setAttribute('title', 'Theme: ' + (mode === 'system' ? 'System (now ' + theme + ')' : mode === 'light' ? 'Light' : 'Dark'));
    if (swap) { void root.offsetWidth; requestAnimationFrame(function () { root.classList.remove('theme-swap'); }); }
  };
  var choose = function (next, focus) {
    mode = next;
    try { if (mode === 'system') localStorage.removeItem(KEY); else localStorage.setItem(KEY, mode); } catch (e) {}
    apply(true);
    if (focus) modeBtns.forEach(function (b) { if (b.dataset.mode === mode) b.focus(); });
  };
  apply(false);
  if (sys) {
    var onSys = function () { if (mode === 'system') apply(true); };
    if (sys.addEventListener) sys.addEventListener('change', onSys); else if (sys.addListener) sys.addListener(onSys);
  }
  // Another tab changed the choice: follow it.
  window.addEventListener('storage', function (e) { if (e.key === KEY || e.key === null) { mode = kept(); apply(true); } });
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

  // An old anchor that no longer exists on this page lands on the work section.
  if (location.hash.length > 1 && !document.getElementById(location.hash.slice(1))) {
    var to = location.hash === '#tools' ? '#toolkit' : '#build';
    try { history.replaceState(null, '', to); } catch (e) {}
    var target = document.querySelector(to);
    if (target) target.scrollIntoView();
  }

  // Copy the address. If the clipboard is refused, select it so it can be copied by hand.
  document.querySelectorAll('[data-copy]').forEach(function (b) {
    var label = b.textContent;
    b.addEventListener('click', function () {
      var done = function () {
        b.classList.add('ok'); b.textContent = 'Copied';
        setTimeout(function () { b.classList.remove('ok'); b.textContent = label; }, 1600);
      };
      var pick = function () {
        var a = b.parentNode.querySelector('a');
        if (!a) return;
        var r = document.createRange(); r.selectNodeContents(a);
        var s = getSelection(); s.removeAllRanges(); s.addRange(r);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(b.dataset.copy).then(done, pick);
      else pick();
    });
  });

  // On a narrow screen the links and the theme sit behind one button.
  var menu = document.getElementById('menu'), menuBtn = document.querySelector('.menu-btn');
  if (menu && menuBtn) {
    var open = function (on) { menu.classList.toggle('is-open', on); menuBtn.setAttribute('aria-expanded', on ? 'true' : 'false'); };
    menuBtn.addEventListener('click', function () { open(menuBtn.getAttribute('aria-expanded') !== 'true'); });
    menu.addEventListener('click', function (e) { if (e.target.closest('a')) open(false); });
    document.addEventListener('click', function (e) { if (!menu.contains(e.target) && !menuBtn.contains(e.target)) open(false); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && menu.classList.contains('is-open')) { open(false); menuBtn.focus(); } });
  }

  // The stack assembles once, then leans gently toward the pointer.
  var stack = document.getElementById('stack');
  if (stack) {
    if (calm) stack.classList.add('is-in');
    else requestAnimationFrame(function () { setTimeout(function () { stack.classList.add('is-in'); }, 120); });
    var scene = stack.closest('.scene');
    if (!calm && scene && window.matchMedia('(hover: hover) and (pointer: fine)').matches) {
      scene.addEventListener('pointermove', function (e) {
        var r = scene.getBoundingClientRect();
        var x = (e.clientX - r.left) / r.width - .5, y = (e.clientY - r.top) / r.height - .5;
        stack.style.setProperty('--tx', (-y * 6).toFixed(2) + 'deg');
        stack.style.setProperty('--ty', (x * 6).toFixed(2) + 'deg');
      });
      scene.addEventListener('pointerleave', function () { stack.style.removeProperty('--tx'); stack.style.removeProperty('--ty'); });
    }
  }

  // Rows rise into place as they arrive.
  var rise = document.querySelectorAll('[data-rise]');
  if (calm || !('IntersectionObserver' in window)) rise.forEach(function (el) { el.classList.add('is-in'); });
  else {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { if (en.isIntersecting) { en.target.classList.add('is-in'); io.unobserve(en.target); } });
    }, { rootMargin: '0px 0px -8% 0px' });
    rise.forEach(function (el) { io.observe(el); });
  }

  // The bar marks the section on screen.
  var links = [].slice.call(document.querySelectorAll('[data-spy]'));
  if (links.length && 'IntersectionObserver' in window) {
    var spy = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        links.forEach(function (a) { a.classList.toggle('is-on', a.dataset.spy === en.target.id); });
      });
    }, { rootMargin: '-45% 0px -50% 0px' });
    links.forEach(function (a) { var s = document.getElementById(a.dataset.spy); if (s) spy.observe(s); });
  }

  // The clip plays, without sound, only while it is on screen. Its button always wins; with reduced motion it waits for it.
  document.querySelectorAll('video[data-loop]').forEach(function (v) {
    var btn = v.parentNode.querySelector('.film-btn'), held = calm;
    var show = function () { v.parentNode.classList.toggle('is-playing', !v.paused); if (btn) btn.setAttribute('aria-label', v.paused ? 'Play the clip' : 'Pause the clip'); };
    var play = function () { var p = v.play(); if (p && p.catch) p.catch(function () {}); };
    v.muted = true;
    v.addEventListener('play', show); v.addEventListener('pause', show);
    if (btn) btn.addEventListener('click', function () { held = !v.paused; if (held) v.pause(); else play(); });
    if ('IntersectionObserver' in window) new IntersectionObserver(function (en) {
      if (!en[0].isIntersecting) v.pause(); else if (!held) play();
    }, { threshold: .35 }).observe(v);
  });
})();

/* A row of pictures: two buttons that move it by what fits on screen. Without this script the row still scrolls. */
document.querySelectorAll("[data-posters]").forEach(function (box) {
  var row = box.querySelector("ul"), nav = box.parentNode.querySelector(".posters-nav");
  if (!row || !nav) return;
  var buttons = nav.querySelectorAll("button"), calm = matchMedia("(prefers-reduced-motion: reduce)");
  function mark() {
    var room = row.scrollWidth - row.clientWidth;
    nav.hidden = room < 8;
    buttons[0].disabled = row.scrollLeft < 8;
    buttons[1].disabled = row.scrollLeft > room - 8;
  }
  buttons.forEach(function (b) {
    b.addEventListener("click", function () {
      row.scrollBy({ left: b.dataset.step * row.clientWidth * 0.75, behavior: calm.matches ? "auto" : "smooth" });
    });
  });
  row.addEventListener("scroll", mark, { passive: true });
  addEventListener("resize", mark);
  mark();
});
