(function () {
  // A small label beside a mark. The same numbers stand in the table under each figure.
  var tip = document.createElement('div');
  tip.className = 'tip'; tip.setAttribute('aria-hidden', 'true'); document.body.appendChild(tip);
  document.addEventListener('pointermove', function (e) {
    var t = e.target.closest && e.target.closest('[data-t]');
    if (!t) { tip.classList.remove('on'); return; }
    if (tip.textContent !== t.dataset.t) tip.textContent = t.dataset.t;
    var w = tip.offsetWidth, h = tip.offsetHeight, x = e.clientX + 14, y = e.clientY - h - 12;
    if (x + w > innerWidth - 8) x = Math.max(8, e.clientX - w - 14);
    if (y < 8) y = e.clientY + 18;
    tip.style.transform = 'translate(' + x + 'px,' + y + 'px)';
    tip.classList.add('on');
  });
  document.addEventListener('scroll', function () { tip.classList.remove('on'); }, { passive: true });
  // How far the reader is. The line runs from the title to the end of the text.
  var bar = document.querySelector('.read i'), art = document.querySelector('article'), due = false;
  var read = function () {
    due = false;
    var r = art.getBoundingClientRect(), room = r.height - innerHeight;
    bar.style.transform = 'scaleX(' + (room > 0 ? Math.min(1, Math.max(0, -r.top / room)) : 1) + ')';
  };
  var ask = function () { if (!due) { due = true; requestAnimationFrame(read); } };
  addEventListener('scroll', ask, { passive: true }); addEventListener('resize', ask); read();
  // A side note opens under its line where there is no margin for it.
  document.querySelectorAll('.nr a').forEach(function (a) {
    var note = document.getElementById(a.hash.slice(1));
    a.setAttribute('role', 'button'); a.setAttribute('aria-expanded', 'false'); a.setAttribute('aria-controls', note.id);
    a.addEventListener('click', function (e) { e.preventDefault(); a.setAttribute('aria-expanded', note.classList.toggle('open')); });
    a.addEventListener('keydown', function (e) { if (e.key === ' ') { e.preventDefault(); a.click(); } });
  });
  // A reference opens where it is cited. Without this the link goes to the list, as it always did.
  var peek = document.createElement('div');
  if (peek.showPopover) {
    peek.className = 'peek'; peek.setAttribute('popover', 'auto'); peek.setAttribute('role', 'dialog'); peek.setAttribute('aria-label', 'Reference'); peek.tabIndex = -1;
    document.body.appendChild(peek);
    document.addEventListener('click', function (e) {
      var a = e.target.closest && e.target.closest('.citation a[href^="#ref-"]');
      if (!a || e.metaKey || e.ctrlKey || e.shiftKey) return;
      var entry = document.getElementById(a.hash.slice(1));
      if (!entry) return;
      e.preventDefault();
      peek.textContent = '';
      [].forEach.call(entry.childNodes, function (n) { peek.appendChild(n.cloneNode(true)); });
      var go = document.createElement('a'); go.href = a.hash; go.className = 'go'; go.textContent = 'Go to the list'; peek.appendChild(go);
      go.addEventListener('click', function () { peek.hidePopover(); });
      peek.showPopover();
      var r = a.getBoundingClientRect(), w = peek.offsetWidth, h = peek.offsetHeight;
      peek.style.left = Math.max(12, Math.min(r.left - 20, document.documentElement.clientWidth - w - 12)) + 'px';
      peek.style.top = (r.bottom + h + 16 > innerHeight && r.top > h + 16 ? r.top - h - 8 : r.bottom + 8) + 'px';
      peek.at = scrollY;
      peek.focus({ preventScroll: true });
    });
    // It leaves with its line: a reader who scrolls on has read it.
    addEventListener('scroll', function () { if (peek.matches(':popover-open') && Math.abs(scrollY - peek.at) > 60) peek.hidePopover(); }, { passive: true });
  }
  // The reading glass of a signature figure: every mark is a recorded case, and opens.
  document.querySelectorAll('.explore').forEach(function (fig) {
    var glass = fig.querySelector('.glass'), plot = fig.querySelector('.plot'), data = JSON.parse(glass.querySelector('script').textContent);
    var q = function (s) { return glass.querySelector(s); }, range = q('input'), select = q('select'), step = glass.querySelectorAll('.step button');
    var marks = {}, order = [], live = [], pinned = data.first, now = -1;
    plot.querySelectorAll('.m').forEach(function (g) {
      var i = +g.dataset.i;
      if (!marks[i]) { marks[i] = []; order.push(i); }
      marks[i].push(g);
    });
    var half = function (box, lines, end) { box.querySelector('pre').textContent = (lines || []).join('\n'); box.querySelector('b').textContent = end || ''; };
    var show = function (i) {
      if (i === now) return;
      if (marks[now]) marks[now].forEach(function (g) { g.classList.remove('on'); });
      now = i;
      marks[i].forEach(function (g) { g.classList.add('on'); });
      var c = data.cases[i];
      q('.c-head').textContent = c.head; q('.c-sub').textContent = c.sub || '';
      half(q('.said'), c.said, c.said_end); half(q('.got'), c.got, c.got_end);
      if (c.look) half(q('.look'), c.look, c.look_end);
      glass.classList.toggle('false', c.state === data.count);
      glass.classList.toggle('missed', !!c.then && c.then === data.missed);
      range.value = live.indexOf(i);
      range.setAttribute('aria-valuetext', (live.indexOf(i) + 1) + ' of ' + live.length + ': ' + c.head + (c.sub ? ', ' + c.sub : '') + '. ' + data.states[c.state] + '.');
    };
    var pin = function (i) { pinned = i; fig.classList.add('live'); show(i); };
    var filter = function () {
      var f = select.value, k = 0;
      live = order.filter(function (i) { return !f || data.cases[i].facet === f; });
      order.forEach(function (i) {
        var on = !f || data.cases[i].facet === f;
        if (on && data.cases[i].state === data.count) k++;
        marks[i].forEach(function (g) { g.classList.toggle('off', !on); });
      });
      range.max = live.length - 1;
      q('.tally').textContent = data.tally.replace('{k}', k).replace('{n}', live.length);
      if (live.indexOf(pinned) < 0) pinned = live[0];
      now = marks[now] ? (marks[now].forEach(function (g) { g.classList.remove('on'); }), -1) : -1;
      show(pinned);
    };
    // The mark nearest to the pointer, in the units of the drawing that is on screen.
    var near = function (e) {
      var svg = [].filter.call(plot.children, function (s) { return s.getBoundingClientRect().width; })[0], r = svg.getBoundingClientRect(), k = svg.viewBox.baseVal.width / r.width;
      var x = (e.clientX - r.left) * k, y = (e.clientY - r.top) * k, best = -1, far = 26;
      svg.querySelectorAll('.m:not(.off)').forEach(function (g) {
        var p = g.pts || (g.pts = g.dataset.p.split(' ').map(Number)), j, d;
        for (j = 0; j < Math.max(2, p.length - 2); j += 2) {
          var ax = p[j], ay = p[j + 1], bx = p.length > 2 ? p[j + 2] : ax, by = p.length > 2 ? p[j + 3] : ay, l = (bx - ax) * (bx - ax) + (by - ay) * (by - ay);
          var t = l ? Math.max(0, Math.min(1, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / l)) : 0;
          d = Math.hypot(x - ax - t * (bx - ax), y - ay - t * (by - ay));
          if (d < far) { far = d; best = +g.dataset.i; }
        }
      });
      return best;
    };
    var held = false;
    plot.addEventListener('pointerdown', function (e) { var i = near(e); held = true; if (i >= 0) pin(i); });
    plot.addEventListener('pointermove', function (e) {
      if (e.pointerType !== 'mouse' && !held) return;
      var i = near(e);
      if (i >= 0) (held ? pin : show)(i);
    });
    ['pointerup', 'pointercancel', 'pointerleave'].forEach(function (n) { plot.addEventListener(n, function () { held = false; if (n === 'pointerleave') show(pinned); }); });
    range.addEventListener('input', function () { pin(live[+range.value]); });
    [-1, 1].forEach(function (d, j) { step[j].addEventListener('click', function () { pin(live[(live.indexOf(pinned) + d + live.length) % live.length]); }); });
    select.addEventListener('change', filter);
    q('.shut').addEventListener('click', function () { fig.classList.remove('live'); });
    filter();
  });
  // Commands are copied as they stand, without the name of the block.
  if (navigator.clipboard) document.querySelectorAll('.shell').forEach(function (s) {
    var b = s.querySelector('button'), name = s.querySelector('span').textContent, wait;
    b.hidden = false; b.setAttribute('aria-label', 'Copy: ' + (name || 'commands'));
    b.addEventListener('click', function () {
      navigator.clipboard.writeText(s.querySelector('code').textContent).then(function () { b.textContent = 'Copied'; }, function () { b.textContent = 'Not copied'; })
        .then(function () { clearTimeout(wait); wait = setTimeout(function () { b.textContent = 'Copy'; }, 1800); });
    });
  });
  // The contents mark the section on screen.
  var links = [].slice.call(document.querySelectorAll('.toc a'));
  if (links.length && 'IntersectionObserver' in window) {
    var seen = new IntersectionObserver(function (es) {
      es.forEach(function (en) {
        if (!en.isIntersecting) return;
        links.forEach(function (a) { if (a.hash === '#' + en.target.id) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current'); });
      });
    }, { rootMargin: '-90px 0px -70% 0px' });
    links.forEach(function (a) { var h = document.getElementById(a.hash.slice(1)); if (h) seen.observe(h); });
  }
})();
(function(){
document.querySelectorAll('.cut').forEach(function(box){
  var d=JSON.parse(box.querySelector('script').textContent),q=function(s){return box.querySelector(s)},fig=box.closest('figure'),plot=fig.querySelector('.plot');
  var fmt=function(n){return n.toLocaleString('en-US')},rk=q('.r-k'),w=q('.cut-w');
  if(box.dataset.kind==='text'){
    var show=function(){var k=+rk.value,c=d.cuts[k-1],t=d.text;
      q('.cut-t').textContent='';q('.cut-t').append(t.slice(0,k),document.createElement('u'));var i=document.createElement('i');i.textContent=t.slice(k);q('.cut-t').append(i);
      q('.cut-c').textContent=c[0].map(function(r){return r[1]+(r[0]?'   (failed)':'')}).join('\n')||'none';
      q('.cut-f').textContent=c[3]?c[3].join('\n'):'the home folder is gone';
      w.innerHTML='';var b=document.createElement(c[4]==='h'?'b':'span');b.textContent=c[1]?'Reported: '+(c[2]||'nothing, but the status is '+c[1]):c[4]==='h'?'Nothing is reported. A part has run.':'Nothing is reported.';w.append(b);
      rk.setAttribute('aria-valuetext','byte '+k+' of '+t.length+'. '+w.textContent)};
    rk.max=d.text.length;rk.value=d.first;rk.addEventListener('input',show);show();return}
  var rs=q('.r-s'),mark=document.createElement('span'),bar=q('.cut-bar'),cur=-1;mark.className='aim-m';plot.classList.add('aim');plot.appendChild(mark);
  var col={n:'quiet',q:'quiet',w:'surface',e:'trace',h:'alert'};
  var place=function(){var svg=[].filter.call(plot.querySelectorAll('svg'),function(s){return s.getBoundingClientRect().width})[0];if(!svg)return;
    var m=svg.classList.contains('w')?'w':'n',r=svg.getBoundingClientRect(),o=plot.getBoundingClientRect(),z=r.width/svg.viewBox.baseVal.width;return{m:m,r:r,o:o,z:z}};
  var draw=function(){var i=+rs.value,row=d.rows[i];if(i!==cur){cur=i;rk.max=row[1]-1;if(+rk.value>row[1]-1)rk.value=row[1]-1;
      bar.innerHTML=row[3].map(function(u){return '<rect x="'+((u[1]-1)/(row[1]-1)*1000)+'" width="'+Math.max(.6,(u[2]-u[1]+1)/(row[1]-1)*1000)+'" height="26" style="fill:var(--k-'+col[u[0]]+')"/>'}).join('')+'<rect class="c" width="3" height="26" style="fill:var(--ink)"/>'}
    var k=+rk.value,u=row[3].find(function(u){return u[1]<=k&&k<=u[2]});
    bar.querySelector('.c').setAttribute('x',(k-1)/(row[1]-1)*997);
    w.innerHTML='';var b=document.createElement(u[0]==='h'?'b':'span');b.textContent=d.words[u[0]]+(u[0]==='h'?(row[4].some(function(v){return v[0]<=k&&k<=v[1]})?d.words.narrow:d.words.wide):'');w.append(b);
    q('.cut-r').textContent='Script '+(i+1)+' of '+d.rows.length+', told to '+row[2]+'. Cut after byte '+fmt(k)+' of '+fmt(row[1])+'. The same for every cut from '+fmt(u[1])+' to '+fmt(u[2])+'.';
    rs.setAttribute('aria-valuetext','script '+(i+1)+' of '+d.rows.length);rk.setAttribute('aria-valuetext','byte '+k+'. '+w.textContent);
    var p=place(),j=0,n=i;if(!p)return;while(n>=d.at[p.m][j][2]){n-=d.at[p.m][j][2];j++}var g=d.at[p.m][j];
    mark.style.left=(p.r.left-p.o.left+(k-1)/(row[1]-1)*g[3]*p.z-1.5)+'px';mark.style.top=(p.r.top-p.o.top+(g[0]+n*g[1])*p.z-7)+'px';mark.style.height=(g[1]*p.z+14)+'px'};
  var aim=function(e){var p=place(),x=(e.clientX-p.r.left)/p.z,y=(e.clientY-p.r.top)/p.z,i=0;for(var j=0;j<d.at[p.m].length;j++){var g=d.at[p.m][j];
      if(y>=g[0]&&y<g[0]+g[1]*g[2]&&x>=0&&x<=g[3]){i+=Math.floor((y-g[0])/g[1]);rs.value=i;cur=-1;rk.max=d.rows[i][1]-1;rk.value=1+Math.round(x/g[3]*(d.rows[i][1]-2));draw();return}i+=g[2]}};
  var held=false;plot.addEventListener('pointerdown',function(e){held=true;aim(e)});plot.addEventListener('pointermove',function(e){if(e.pointerType==='mouse'||held)aim(e)});
  ['pointerup','pointercancel','pointerleave'].forEach(function(n){plot.addEventListener(n,function(){held=false})});
  rs.max=d.rows.length-1;rs.value=d.first[0];rk.max=d.rows[d.first[0]][1]-1;rk.value=d.first[1];rs.addEventListener('input',draw);rk.addEventListener('input',draw);addEventListener('resize',draw);draw();if(document.fonts)document.fonts.ready.then(draw);
});})();
// Copy the citation. If the clipboard is refused, it is selected, so that it can be copied by hand.
document.querySelectorAll('[data-cite]').forEach(function (b) {
  var box = document.getElementById(b.dataset.cite), say = b.parentNode.querySelector('[role=status]'), label = b.textContent, due;
  var tell = function (text, word) {
    clearTimeout(due); say.textContent = text; b.textContent = word;
    due = setTimeout(function () { say.textContent = ''; b.textContent = label; }, 4000);
  };
  b.addEventListener('click', function () {
    var pick = function () {
      var r = document.createRange(), s = getSelection(); r.selectNodeContents(box); s.removeAllRanges(); s.addRange(r);
      tell('It is selected. Copy it with your keyboard.', label);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(box.textContent).then(function () { tell('The citation is on your clipboard.', 'Copied'); }, pick);
    else pick();
  });
});
