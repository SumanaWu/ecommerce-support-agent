// 数据全部以文本节点写入页面；只有图标是本项目自带的 SVG。
const svg = (view, body, cls, size) => {
  const box = document.createElement('template');
  box.innerHTML = `<svg class="${cls}" viewBox="${view}" width="${size}" height="${size}" aria-hidden="true">${body}</svg>`;
  return box.content.firstChild;
};

// 命中词高亮：按文本切分，不拼接 HTML。
function highlight(text, words) {
  if (!words.length) return [text];
  const pattern = new RegExp(`(${words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'ig');
  return text.split(pattern).filter(Boolean).map((part) => (pattern.lastIndex = 0, words.some((w) => w.toLowerCase() === part.toLowerCase()) ? el('mark', '', part) : part));
}

const pairs = (text) => {
  const clean = text.toLowerCase().replace(/[\s，。？！?!,.、：:]+|怎么|什么|多少|可以|能不能|吗|呢|的|了/g, '');
  return new Set(Array.from({ length: Math.max(0, clean.length - 1) }, (_, i) => clean.slice(i, i + 2)));
};

export default function ({ data, parentElement }) {
  const root = parentElement.querySelector('.library');
  const stamp = JSON.stringify([data.labels, data.texts.length, data.kinds.map((k) => k.groups.length)]);
  if (root.dataset.stamp === stamp) return;
  root.dataset.stamp = stamp;
  const L = data.labels;
  const name = (category) => data.names[category] || category;
  const state = (root._state ||= { kind: data.kinds[0]?.kind, query: '' });
  if (!data.kinds.some((k) => k.kind === state.kind)) state.kind = data.kinds[0]?.kind;
  for (const kind of data.kinds) for (const group of kind.groups) for (const doc of group.docs) {
    doc.text = [doc.id, doc.name, doc.model, group.category, name(group.category), group.department, name(group.department), ...doc.sections.map(([, b]) => data.texts[b])].join(' ').toLowerCase();
    doc.head = [doc.id, doc.name, doc.model, group.category, doc.lead, ...group.shared].join(' ');
  }

  const input = el('input');
  Object.assign(input, { type: 'search', placeholder: L.search, value: state.query, autocomplete: 'off' });
  input.setAttribute('aria-label', L.search);
  const clear = el('button', '', '✕');
  clear.setAttribute('aria-label', L.clear);
  const search = el('div', 'search', svg('0 0 20 20', '<circle cx="8.5" cy="8.5" r="6"/><path d="M13 13l5 5"/>', '', 20), input, clear);
  const kinds = el('div', 'kinds');
  const nav = el('nav', 'nav');
  const list = el('div', 'list');
  nav.setAttribute('aria-label', L.categories);
  root.replaceChildren(el('div', 'top', search, kinds), nav, list);
  const here = el('div', 'here');
  let buttons = [], groups = [], heads = [], jumping = 0;
  // 同一品类共有的话先露两行；放得下就不给按钮，放不下才能展开，展开了能收回。
  state.fit?.disconnect();
  state.fit = new ResizeObserver((entries) => entries.forEach(({ target }) => {
    const box = target.parentElement;
    box.lastChild.hidden = !box.classList.contains('open') && target.scrollHeight <= target.clientHeight + 1;
  }));
  const folded = (text, open) => {
    const body = el('p', '', ...text), box = el('div', `shared${open ? ' open' : ''}`);
    const toggle = el('button', 'fold', open ? L.fold : L.unfold);
    toggle.setAttribute('aria-expanded', String(open));
    toggle.onclick = () => {
      const now = box.classList.toggle('open');
      toggle.textContent = now ? L.fold : L.unfold;
      toggle.setAttribute('aria-expanded', String(now));
    };
    box.append(body, toggle);
    state.fit.observe(body);
    return box;
  };

  const count = (kind) => kind.groups.reduce((n, g) => n + g.docs.length, 0);
  const drawKinds = (hits) => kinds.replaceChildren(...data.kinds.map((kind) => {
    const button = el('button', '', L[kind.kind], el('small', '', String(hits ? hits[kind.kind] : count(kind))));
    button.setAttribute('aria-pressed', kind.kind === state.kind);
    button.onclick = () => { state.kind = kind.kind; draw(); list.scrollTop = 0; };
    return button;
  }));

  // 先找包含全部关键词的条目；整句提问没有完全命中时，按相近程度给出最接近的几条。
  function match(kind) {
    const words = state.query.trim().split(/\s+/).filter(Boolean);
    const lower = words.map((w) => w.toLowerCase());
    const exact = kind.groups.map((g) => ({ ...g, docs: g.docs.filter((d) => lower.every((w) => d.text.includes(w))) })).filter((g) => g.docs.length);
    if (exact.length || !words.length) return { groups: exact, words, close: false };
    const wanted = pairs(state.query);
    const scored = kind.groups.flatMap((g) => g.docs.map((d) => [[...pairs(d.head)].filter((p) => wanted.has(p)).length / (wanted.size || 1), g, d]))
      .filter(([score]) => score >= .3).sort((a, b) => b[0] - a[0]).slice(0, 8);
    const near = [];
    for (const [, group, doc] of scored) {
      const found = near.find((g) => g.category === group.category);
      found ? found.docs.push(doc) : near.push({ ...group, docs: [doc] });
    }
    return { groups: near, words: [...wanted], close: true };
  }

  function row(doc, kind, words) {
    const line = kind.kind === 'product'
      ? [el('span', 'name', ...highlight(doc.name, words)), doc.lead === doc.name ? null : el('span', 'lead', ...highlight(doc.lead, words)), doc.model ? el('span', 'model', ' ', doc.model) : null]
      : highlight(doc.lead, words);
    const button = el('button', '', el('span', 'no', doc.id.replace(/^[A-Z]+-/, '')), el('span', '', ...line.filter(Boolean)), svg('0 0 12 12', '<path d="M2 4l4 4 4-4"/>', 'chev', 12));
    button.title = doc.id;
    button.setAttribute('aria-expanded', 'false');
    const full = el('div', 'full', el('div'));
    const node = el('section', 'row', button, full);
    button.onclick = () => {
      const inner = full.firstChild;
      if (!inner.firstChild) inner.append(el('dl', '', ...doc.sections.flatMap(([t, b]) => [el('dt', '', data.texts[t].replace(doc.id, '').trim() === doc.name ? L.about : data.texts[t]), el('dd', '', ...highlight(data.texts[b], words))]),
        el('dt', '', L.source), el('dd', '', [doc.id, doc.version].filter(Boolean).join(' · '))));
      requestAnimationFrame(() => button.setAttribute('aria-expanded', String(node.classList.toggle('open'))));
    };
    return node;
  }

  function draw(animate = true) {
    const searching = state.query.trim() !== '';
    const results = Object.fromEntries(data.kinds.map((k) => [k.kind, match(k)]));
    const hits = searching ? Object.fromEntries(data.kinds.map((k) => [k.kind, results[k.kind].groups.reduce((n, g) => n + g.docs.length, 0)])) : null;
    if (searching && !hits[state.kind]) state.kind = data.kinds.find((k) => hits[k.kind])?.kind || state.kind;
    if (searching && results[state.kind].close) state.kind = data.kinds.find((k) => !results[k.kind].close)?.kind || state.kind;
    const kind = data.kinds.find((k) => k.kind === state.kind);
    drawKinds(hits);
    search.classList.toggle('on', searching);
    if (!kind) return list.replaceChildren(el('div', 'none', el('b', '', L.empty), L.empty_hint));
    const { groups: shown, words, close } = results[kind.kind];
    buttons = shown.map((group) => {
      const button = el('button', '', data.icons[group.category] ? svg('0 0 48 48', data.icons[group.category], 'icon', 24) : null, el('span', '', name(group.category)), el('i', '', String(group.docs.length)));
      button.onclick = () => { state.shut = null; jumping = Date.now(); const target = groups[buttons.indexOf(button)]; list.scrollTo({ top: target.offsetTop }); mark(buttons.indexOf(button)); };
      return button;
    });
    // 品类很多时按大类收起来，只展开正在看的那一类；搜索时结果不多，全部展开。
    heads = [];
    nav.classList.toggle('all', searching);
    nav.replaceChildren(here, ...shown.flatMap((group, i) => {
      if (!group.department || group.department === shown[i - 1]?.department) return [buttons[i]];
      const head = el('button', 'dept', el('span', '', name(group.department)), el('i', '', String(shown.filter((g) => g.department === group.department).length)));
      head.onclick = () => {
        // 正摊着的大类再点一下就收起。
        if (head.getAttribute('aria-expanded') !== 'true') return buttons[i].click();
        state.shut = group.department;
        mark(buttons.findIndex((b) => b.classList.contains('on')));
      };
      heads.push([group.department, head]);
      return [head, buttons[i]];
    }));
    buttons.forEach((b, i) => { b.dataset.dept = shown[i].department || ''; });
    groups = shown.map((group) => {
      const header = el('header', '', data.icons[group.category] ? svg('0 0 48 48', data.icons[group.category], 'icon', 34) : null, el('h2', '', name(group.category)), el('i', '', fill(L.count, group.docs.length)));
      const text = group.shared.join('');
      const shared = text ? folded([el('b', '', L.shared), ...highlight(text, words)], words.some((w) => text.toLowerCase().includes(w.toLowerCase()))) : null;
      return el('section', 'group', header, shared, ...group.docs.map((doc) => row(doc, kind, words)));
    });
    const common = kind.common.length && !searching ? el('details', 'common', el('summary', '', fill(L.common, count(kind))), ...kind.common.map(([t, b]) => el('p', '', t ? el('b', '', t) : null, b))) : null;
    const found = searching && shown.length ? el('p', 'found', fill(close ? L.close : L.found, hits[kind.kind])) : null;
    const none = shown.length ? null : el('div', 'none', el('b', '', L.none), L.none_hint);
    const page = el('div', (animate ? 'settle' : '') + (searching ? ' sweep' : ''), common, found, none, ...groups);
    list.replaceChildren(page);
    mark(0);
  }

  function mark(index) {
    const button = buttons[index];
    if (button?.dataset.dept !== state.shut) state.shut = null; // 滑到别的大类，收起过的那一类就不用记着了
    const shut = !!state.shut;
    buttons.forEach((b, i) => { b.classList.toggle('on', i === index); b.classList.toggle('folded', !!b.dataset.dept && (shut || b.dataset.dept !== button?.dataset.dept)); });
    heads.forEach(([dept, head]) => head.setAttribute('aria-expanded', !shut && dept === button?.dataset.dept));
    here.style.height = button && !shut ? `${button.offsetHeight}px` : '0';
    if (!button) return;
    here.style.transform = `translateY(${button.offsetTop}px)`;
    const wide = nav.scrollWidth > nav.clientWidth;
    if (wide) nav.scrollTo({ left: button.offsetLeft - nav.clientWidth / 3, behavior: 'smooth' });
    else if (button.offsetTop < nav.scrollTop || button.offsetTop + button.offsetHeight > nav.scrollTop + nav.clientHeight) nav.scrollTo({ top: button.offsetTop - nav.clientHeight / 2, behavior: 'smooth' });
  }

  list.onscroll = () => {
    if (Date.now() - jumping < 700) return;
    const at = list.scrollTop + 60;
    let index = 0;
    groups.forEach((group, i) => { if (group.offsetTop <= at) index = i; });
    if (!buttons[index]?.classList.contains('on')) mark(index);
  };
  let timer;
  input.oninput = () => { clearTimeout(timer); timer = setTimeout(() => { state.query = input.value; draw(); list.scrollTop = 0; }, 90); };
  clear.onclick = () => { input.value = state.query = ''; draw(); list.scrollTop = 0; input.focus(); };
  draw(false);
}
