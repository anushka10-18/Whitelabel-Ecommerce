/* Search-as-you-type dropdown for the header search bar. */
(function () {
  'use strict';
  const wrap = document.getElementById('auraSearch');
  if (!wrap) return;
  const form = wrap.querySelector('form');
  const input = form.querySelector('input[name="q"]');
  const catSelect = form.querySelector('select[name="category"]');
  const box = document.getElementById('auraSuggest');
  const url = wrap.dataset.suggestUrl;
  const RECENT_KEY = 'store_recent_searches';
  const cache = new Map();
  let timer = null, controller = null, items = [], active = -1, lastQuery = '';

  // ---- recent searches (per browser, optional) ----
  function readRecent() {
    try { return JSON.parse(localStorage.getItem(RECENT_KEY) || '[]').filter(x => typeof x === 'string'); }
    catch (e) { return []; }
  }
  function saveRecent(q) {
    q = (q || '').trim();
    if (q.length < 2) return;
    const list = [q].concat(readRecent().filter(x => x.toLowerCase() !== q.toLowerCase())).slice(0, 6);
    try { localStorage.setItem(RECENT_KEY, JSON.stringify(list)); } catch (e) {}
  }
  function clearRecent() { try { localStorage.removeItem(RECENT_KEY); } catch (e) {} }

  // ---- helpers ----
  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  // Bold the part of `text` that matches any typed word (built with text nodes – no HTML injection).
  function highlight(text, query) {
    const frag = document.createDocumentFragment();
    const words = query.toLowerCase().split(/\s+/).filter(w => w.length > 0);
    if (!words.length) { frag.appendChild(document.createTextNode(text)); return frag; }
    const escaped = words.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
    const re = new RegExp('(' + escaped.join('|') + ')', 'ig');
    let last = 0, m;
    while ((m = re.exec(text)) !== null) {
      if (m.index > last) frag.appendChild(document.createTextNode(text.slice(last, m.index)));
      frag.appendChild(el('mark', null, m[0]));
      last = m.index + m[0].length;
      if (m[0].length === 0) re.lastIndex++;
    }
    if (last < text.length) frag.appendChild(document.createTextNode(text.slice(last)));
    return frag;
  }
  function searchUrl(q) {
    const p = new URLSearchParams({ q: q });
    if (catSelect && catSelect.value) p.set('category', catSelect.value);
    return form.action + '?' + p.toString() + '#products-section';
  }
  function money(v) { return '₹' + Number(v).toLocaleString('en-IN', { maximumFractionDigits: 2 }); }

  // ---- open / close ----
  function open() {
    box.hidden = false;
    input.setAttribute('aria-expanded', 'true');
    wrap.classList.add('is-open');
  }
  function close() {
    box.hidden = true;
    input.setAttribute('aria-expanded', 'false');
    wrap.classList.remove('is-open');
    setActive(-1);
  }
  function setActive(i) {
    items.forEach(n => n.classList.remove('active'));
    active = i;
    if (i >= 0 && items[i]) {
      items[i].classList.add('active');
      items[i].scrollIntoView({ block: 'nearest' });
      input.setAttribute('aria-activedescendant', items[i].id);
    } else {
      input.removeAttribute('aria-activedescendant');
    }
  }
  function addItem(parent, link) {
    link.id = 'sg-item-' + items.length;
    link.setAttribute('role', 'option');
    link.classList.add('sg-item');
    items.push(link);
    parent.appendChild(link);
    return link;
  }
  function section(title, extra) {
    const s = el('div', 'sg-section');
    const h = el('div', 'sg-heading', title);
    if (extra) h.appendChild(extra);
    s.appendChild(h);
    box.appendChild(s);
    return s;
  }

  // ---- renderers ----
  function renderRecent() {
    const recent = readRecent();
    box.replaceChildren(); items = []; active = -1;
    if (!recent.length) { close(); return; }
    const clear = el('button', 'sg-clear', 'Clear');
    clear.type = 'button';
    clear.addEventListener('mousedown', e => { e.preventDefault(); clearRecent(); close(); });
    const s = section('Recent searches', clear);
    recent.forEach(q => {
      const a = el('a', 'sg-keyword');
      a.href = searchUrl(q);
      a.appendChild(el('i', 'fa-solid fa-clock-rotate-left sg-icon'));
      a.appendChild(el('span', null, q));
      a.dataset.query = q;
      addItem(s, a);
    });
    open();
  }

  function render(data, q) {
    box.replaceChildren(); items = []; active = -1;
    const nothing = !data.keywords.length && !data.products.length && !data.categories.length && !data.brands.length;
    if (nothing) {
      const s = el('div', 'sg-empty');
      s.appendChild(el('i', 'fa-solid fa-magnifying-glass me-2'));
      s.appendChild(document.createTextNode('No matches for “' + q + '”. Try a different word.'));
      box.appendChild(s);
      open();
      return;
    }

    if (data.keywords.length) {
      const s = el('div', 'sg-section');
      box.appendChild(s);
      data.keywords.forEach(k => {
        const a = el('a', 'sg-keyword');
        a.href = k.url;
        a.dataset.query = k.text;
        a.appendChild(el('i', 'fa-solid fa-magnifying-glass sg-icon'));
        const span = el('span');
        span.appendChild(highlight(k.text, q));
        a.appendChild(span);
        addItem(s, a);
      });
    }

    if (data.categories.length) {
      const s = section('Categories');
      data.categories.forEach(c => {
        const a = el('a', 'sg-keyword');
        a.href = c.url;
        a.appendChild(el('i', 'fa-solid fa-layer-group sg-icon'));
        const span = el('span');
        span.appendChild(highlight(c.text, q));
        a.appendChild(span);
        if (c.count) a.appendChild(el('span', 'sg-count', String(c.count)));
        addItem(s, a);
      });
    }

    if (data.products.length) {
      const s = section('Products');
      data.products.forEach(p => {
        const a = el('a', 'sg-product');
        a.href = p.url;
        const thumb = el('span', 'sg-thumb');
        if (p.image) {
          const img = el('img');
          img.src = p.image; img.alt = ''; img.loading = 'lazy';
          img.onerror = () => { img.remove(); thumb.appendChild(el('i', 'fa-regular fa-image')); };
          thumb.appendChild(img);
        } else {
          thumb.appendChild(el('i', 'fa-regular fa-image'));
        }
        a.appendChild(thumb);
        const body = el('span', 'sg-body');
        const title = el('span', 'sg-title');
        title.appendChild(highlight(p.title, q));
        body.appendChild(title);
        const meta = el('span', 'sg-meta');
        if (p.category) meta.appendChild(el('span', null, p.category));
        if (!p.in_stock) meta.appendChild(el('span', 'sg-oos', 'Out of stock'));
        body.appendChild(meta);
        a.appendChild(body);
        const price = el('span', 'sg-price');
        price.appendChild(el('strong', null, money(p.price)));
        if (p.mrp && Number(p.mrp) > Number(p.price)) price.appendChild(el('s', null, money(p.mrp)));
        a.appendChild(price);
        addItem(s, a);
      });
    }

    if (data.brands.length) {
      const s = section('Brands');
      const row = el('div', 'sg-chips');
      s.appendChild(row);
      data.brands.forEach(b => {
        const a = el('a', 'sg-chip', b.text);
        a.href = b.url;
        addItem(row, a);
      });
    }

    if (data.total > 0) {
      const a = el('a', 'sg-all');
      a.href = data.all_url;
      a.appendChild(document.createTextNode('See all ' + data.total + ' result' + (data.total === 1 ? '' : 's') + ' for “' + q + '”'));
      a.appendChild(el('i', 'fa-solid fa-arrow-right ms-2'));
      a.dataset.query = q;
      addItem(box, a);
    }
    open();
  }

  // ---- fetching ----
  function fetchSuggestions() {
    const q = input.value.trim();
    lastQuery = q;
    if (q.length < 2) { renderRecent(); return; }
    const key = q.toLowerCase() + '|' + (catSelect ? catSelect.value : '');
    if (cache.has(key)) { render(cache.get(key), q); return; }
    if (controller) controller.abort();
    controller = new AbortController();
    const params = new URLSearchParams({ q: q });
    if (catSelect && catSelect.value) params.set('category', catSelect.value);
    wrap.classList.add('is-loading');
    fetch(url + '?' + params.toString(), { signal: controller.signal, headers: { 'Accept': 'application/json' } })
      .then(r => (r.ok ? r.json() : Promise.reject(r.status)))
      .then(data => {
        cache.set(key, data);
        if (input.value.trim() === q && document.activeElement === input) render(data, q);
      })
      .catch(err => { if (err && err.name === 'AbortError') return; close(); })
      .finally(() => wrap.classList.remove('is-loading'));
  }
  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(fetchSuggestions, 180);
  }

  // ---- events ----
  input.addEventListener('input', schedule);
  input.addEventListener('focus', () => { if (input.value.trim().length >= 2) fetchSuggestions(); else renderRecent(); });
  if (catSelect) catSelect.addEventListener('change', () => { if (input.value.trim().length >= 2) { input.focus(); fetchSuggestions(); } });

  input.addEventListener('keydown', e => {
    if (box.hidden) {
      if (e.key === 'ArrowDown') { e.preventDefault(); fetchSuggestions(); }
      return;
    }
    if (e.key === 'ArrowDown') { e.preventDefault(); setActive(active + 1 >= items.length ? 0 : active + 1); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setActive(active <= 0 ? items.length - 1 : active - 1); }
    else if (e.key === 'Escape') { close(); }
    else if (e.key === 'Enter' && active >= 0 && items[active]) {
      e.preventDefault();
      const it = items[active];
      saveRecent(it.dataset.query || input.value);
      window.location.href = it.href;
    }
  });

  // Clicking an item: remember the search term (mousedown keeps focus so the box doesn't vanish first).
  box.addEventListener('mousedown', e => {
    if (e.target.closest('a')) e.preventDefault();
  });
  box.addEventListener('click', e => {
    const a = e.target.closest('a');
    if (!a) return;
    e.preventDefault();
    saveRecent(a.dataset.query || input.value);
    window.location.href = a.href;
  });

  form.addEventListener('submit', () => { saveRecent(input.value); close(); });
  document.addEventListener('click', e => { if (!wrap.contains(e.target)) close(); });
  input.addEventListener('blur', () => setTimeout(() => { if (!wrap.contains(document.activeElement)) close(); }, 150));
})();
