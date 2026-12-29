// The front page's working parts. Every number is the tool's own demo data, and the page reads whole without this file.
(function () {
  var $ = function (s, r) { return (r || document).querySelector(s); }, $$ = function (s, r) { return [].slice.call((r || document).querySelectorAll(s)); };
  var fill = function (i) { i.style.setProperty('--v', (i.value - i.min) / (i.max - i.min) * 100 + '%'); };

  // Ballast: savings of 68,200, paid out as a monthly salary. The road ends when they do.
  var pay = $('#road-in');
  if (pay) {
    var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
    var road = function () {
      var n = Math.floor(68200 / pay.value), m = 10 + n, y = 2026 + Math.floor(m / 12), sum = Number(pay.value).toLocaleString('en-US');
      // the horizon is at 60 and the foot of the picture at 250: a longer road ends nearer the horizon
      var top = 60 + 118 * Math.pow(1 - Math.min(1, (n - 11) / 26), 1.25), t = (top - 60) / 190, l = 246 - 196 * t, r = 274 + 196 * t;
      $('#road-tar').setAttribute('d', 'M' + l + ' ' + top + 'H' + r + 'L470 250H50Z');
      $('#road-lane').setAttribute('d', 'M260 250V' + (top + 6));
      $('#road-end').innerHTML = '<path d="M' + (l - 8) + ' ' + top + 'H' + (r + 8) + '"/><path class="flag" d="M' + (r + 14) + ' ' + top + 'v-32l24 8-24 8"/>';
      $('#road-n').textContent = n + ' salaries'; $('#road-to').textContent = MONTHS[m % 12] + ' ' + y; $('#road-pay').textContent = sum;
      pay.setAttribute('aria-valuetext', sum + ' USD a month, ' + n + ' salaries left'); fill(pay);
    };
    pay.addEventListener('input', road); road();
  }

  // Evalbench: the cheapest model that clears the bar. When two cost the same, the one that is right more often.
  var bar = $('#ev-in');
  if (bar) {
    var MODELS = [['Atlas 70B', 21, 0], ['Vega 8B', 15, 0], ['Orion Mini', 22, .12], ['Lyra Flash', 20, .68], ['Nimbus Pro', 24, 3.03]];
    var WHY = {
      'Atlas 70B': 'It gets <b>21 of 24</b> right with <b>no API bill</b>. <b>Nimbus Pro</b> gets all 24, for <b>$3.03</b> per 1,000 answers.',
      'Orion Mini': 'It gets <b>22 of 24</b> right for <b>$0.12</b> per 1,000 answers. <b>Nimbus Pro</b> gets all 24, at <b>26×</b> the price.',
      'Nimbus Pro': 'It gets <b>all 24</b> right for <b>$3.03</b> per 1,000 answers. Nothing scores higher.'
    };
    var judge = function () {
      var p = +bar.value, need = Math.ceil(p * 24 / 100 - 1e-9), pick = MODELS.filter(function (m) { return m[1] >= need; }).sort(function (a, b) { return a[2] - b[2] || b[1] - a[1]; })[0][0];
      $('#ev-pct').textContent = $('#ev-tag').textContent = p + '%'; $('#ev-need').textContent = need + ' of 24 right';
      if ($('#ev-name').textContent !== pick + '.') { $('#ev-name').textContent = pick + '.'; $('#ev-why').innerHTML = WHY[pick]; }
      $('#ev-plot').style.setProperty('--bar', (100 - p) / 60 * 100 + '%');
      $$('#ev-plot .dot').forEach(function (d) { d.classList.toggle('under', d.dataset.r < need); d.classList.toggle('pick', d.textContent === pick); });
      bar.setAttribute('aria-valuetext', p + '%, ' + need + ' of 24 right'); fill(bar);
    };
    bar.addEventListener('input', judge); judge();
  }

  // Holdfast: change the machine, and the facts that no longer hold are struck through.
  var led = $('#ledger');
  if (led) {
    var ONES = ['', 'One fact is', '2 facts are', '3 facts are', '4 facts are', '5 facts are', '6 facts are'];
    var btns = $$('[data-t]', led), facts = $$('[data-f]', led);
    var prove = function () {
      var off = {}; btns.forEach(function (b) { off[b.dataset.t] = b.getAttribute('aria-pressed') === 'true'; b.textContent = off[b.dataset.t] ? b.dataset.b : b.dataset.a; });
      var n = 0; facts.forEach(function (f) { var no = off[f.dataset.f]; n += no ? 1 : 0; f.classList.toggle('broken', no); $('span', f).textContent = no ? f.dataset.no : f.dataset.ok; });
      led.classList.toggle('whole', !n); $('#led-h').textContent = n ? ONES[n] + ' no longer true.' : 'Every check that ran holds.';
      $('#led-note').textContent = off.api ? 'No longer true. Nothing in the file says so.' : 'Still true today. The file has no way to know.';
      $('#led-ans').textContent = (off.api ? 'BROKEN  ' : 'HOLDS  ') + 'The API listens on port 8080'; $('#led-proof').textContent = off.api ? 'localhost:8080 does not accept connections.' : 'Proof: localhost:8080 accepts connections.';
    };
    btns.forEach(function (b) { b.addEventListener('click', function () { b.setAttribute('aria-pressed', b.getAttribute('aria-pressed') !== 'true'); prove(); }); });
  }

  // A pair of buttons where one is chosen: Seaward's two servers, Vesper's two days.
  var pair = function (box, fn) {
    if (!box) return; var bs = $$('.seg button', box);
    bs.forEach(function (b) { b.addEventListener('click', function () { bs.forEach(function (x) { x.setAttribute('aria-pressed', x === b); }); fn(b.dataset.v); }); });
  };
  pair($('#chart'), function (v) {
    $$('#chart .lanes li').forEach(function (l) { l.className = l.dataset[v]; $('.fact', l).textContent = l.dataset['t' + v]; });
    $('#chart-say').innerHTML = v === 'a' ? '7 ports can be reached from outside. <em>ufw allows only 4 of them.</em>' : '4 ports can be reached from outside, all allowed by ufw.';
  });
  pair($('#ves-view'), function (v) {
    $$('#ves-view [data-s]').forEach(function (d) { d.hidden = d.dataset.s !== v; });
    $('#ves-say').textContent = v === 'calm' ? 'Nothing needs you: the page says so in three words, then shows how it knows.' : 'Something is down: the page opens with its name, for how long, and what was done.';
  });

  // Four tools, one terminal.
  var tabs = $$('#terms [role=tab]');
  if (tabs.length) {
    var show = function (i, focus) {
      tabs.forEach(function (t, n) { t.setAttribute('aria-selected', n === i); t.tabIndex = n === i ? 0 : -1; document.getElementById(t.getAttribute('aria-controls')).classList.toggle('on', n === i); });
      if (focus) tabs[i].focus();
    };
    tabs.forEach(function (t, i) {
      t.addEventListener('click', function () { show(i); });
      t.addEventListener('keydown', function (e) { var d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0; if (d) { e.preventDefault(); show((i + d + tabs.length) % tabs.length, true); } });
    });
    show(0);
  }

  // A link to one fix opens it, and a link to one of the four tools shows its tab.
  var arrive = function () {
    var id = decodeURIComponent(location.hash.slice(1)), el = id && document.getElementById(id); if (!el) return;
    if (el.tagName === 'DETAILS') el.open = true;
    if (el.classList.contains('tp')) tabs.forEach(function (t, i) { if (t.getAttribute('aria-controls') === id) show(i); });
    if (el.tagName === 'DETAILS' || el.classList.contains('tp')) el.scrollIntoView();
  };
  addEventListener('hashchange', arrive); arrive();
})();
