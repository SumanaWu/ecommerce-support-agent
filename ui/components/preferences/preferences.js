// 数据全部以文本节点写入页面。改动先在本地生效，再通过 do 事件交给后端保存。
const icon = (body) => {
  const box = document.createElement('template');
  box.innerHTML = `<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">${body}</svg>`;
  return box.content.firstChild;
};
// 设置行左边的彩色小图标：[色系, 图形]。
const TILES = {
  detail: ['green', '<path d="M5 7h14M5 12h14M5 17h8"/>'],
  language: ['blue', '<circle cx="12" cy="12" r="8"/><path d="M4 12h16M12 4c-5 5-5 11 0 16M12 4c5 5 5 11 0 16"/>'],
  emoji: ['yellow', '<circle cx="12" cy="12" r="8"/><path d="M9 10v.5M15 10v.5M8.5 14c2 2.6 5 2.6 7 0"/>'],
  tone: ['rose', '<path d="M4 6h16v10h-8l-4 4v-4H4z"/>'],
  format: ['green', '<path d="M9 7h11M9 12h11M9 17h11M4.5 7h.5M4.5 12h.5M4.5 17h.5"/>'],
  shopping_category: ['orange', '<path d="M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z"/>'],
  shopping_brand: ['blue', '<path d="M4 4h8l8 8-8 8-8-8zM8.5 8.5v.1"/>'],
  shopping_budget: ['yellow', '<path d="M4 7h14v12H4zM4 7l10-3v3M14 13h6"/>'],
  contact: ['rose', '<path d="M4 6h16v12H4zM4 7l8 6 8-6"/>'],
  custom: ['orange', '<path d="M5 19l1-4L16 5l3 3L9 18zM14 7l3 3"/>'],
};
const field = (type, value, attributes = {}) => Object.assign(el(type === 'textarea' ? 'textarea' : 'input'), type === 'textarea' ? {} : { type }, { value: value ?? '' }, attributes);

// 每种控件都是 (项目, 当前值, 保存)；保存 null 表示恢复默认。
const controls = {
  // 左右开关：没设置时停在中间。
  switch(item, value, save) {
    const [left, right] = item.options;
    const at = value === left[0] ? 'left' : value === right[0] ? 'right' : 'middle';
    const box = el('div', 'switch');
    const pick = (side) => { box.dataset.at = side; paint(); save((side === 'left' ? left : right)[0]); };
    const side = (name, option) => button('side', option[1], () => pick(name));
    const knob = button('track', el('i'), () => pick(box.dataset.at === 'left' ? 'right' : 'left'), { role: 'switch', 'aria-label': item.name });
    const paint = () => {
      knob.setAttribute('aria-checked', box.dataset.at === 'right' ? 'true' : box.dataset.at === 'left' ? 'false' : 'mixed');
    };
    box.dataset.at = at;
    box.append(side('left', left), knob, side('right', right));
    paint();
    return box;
  },
  one(item, value, save) {
    const box = el('div', 'segments');
    const spot = el('i', 'spot');
    const move = (index) => { box.style.setProperty('--at', index); box.classList.toggle('none', index < 0); };
    box.style.setProperty('--n', item.options.length);
    box.append(spot, ...item.options.map(([id, text], index) => button('', text, () => {
      move(index);
      [...box.querySelectorAll('button')].forEach((b, i) => b.setAttribute('aria-pressed', i === index));
      save(id);
    }, { 'aria-pressed': id === value })));
    move(item.options.findIndex(([id]) => id === value));
    return box;
  },
  many(item, value, save, L) {
    const chosen = new Set(value || []);
    const toggle = (id, chip) => {
      chosen.has(id) ? chosen.delete(id) : chosen.add(id);
      chip.setAttribute('aria-pressed', chosen.has(id));
      save(chosen.size ? [...chosen] : null);
    };
    const make = ([id, text]) => {
      const chip = button('chip', text, () => toggle(id, chip), { 'aria-pressed': chosen.has(id), title: text });
      return chip;
    };
    const chips = item.options.map(make);
    // 选项很多时先只露出选中的，点开再挑。
    if (item.options.length <= 8) return el('div', 'chips', chips);
    const box = el('div', 'chips', chips);
    // 展开后排成等宽的格子，格宽按资料库里最长的名字算，换了品类或语言也放得下。
    box.style.setProperty('--w', Math.max(...item.options.slice(0, item.fixed).map(([, text]) => [...text].reduce((n, c) => n + (c > '\u2e7f' ? 1 : .47), 0))));
    const more = button('chip more', '', () => { item.unfolded = !item.unfolded; fold(); }, {});
    // 自己写一个品类：回车或移开焦点就加上；和已有的同名时直接选中那一个。
    const own = button('chip more', L.own, () => {
      const input = field('text', '', { maxLength: 20, ariaLabel: L.own, placeholder: L.ownHint, className: 'chip-input' });
      let over = false; // 回车会移走输入框，随后又触发一次失焦
      const done = (keep) => {
        if (over) return;
        over = true;
        const text = input.value.trim(), at = item.options.findIndex(([id, name]) => [id, name].some((v) => v.toLowerCase() === text.toLowerCase()));
        input.replaceWith(own);
        if (!keep || !text) return;
        if (at < 0) {
          item.options.push([text, text]);
          chips.push(make([text, text]));
          own.before(chips.at(-1));
        }
        const index = at < 0 ? chips.length - 1 : at;
        if (!chosen.has(item.options[index][0])) toggle(item.options[index][0], chips[index]);
        fold();
      };
      input.onkeydown = (e) => { if (e.key === 'Enter') { done(true); own.focus(); } else if (e.key === 'Escape') { done(false); own.focus(); } };
      input.onblur = () => done(true);
      own.replaceWith(input);
      input.focus();
    }, {});
    const fold = () => {
      chips.forEach((c, i) => { c.hidden = !item.unfolded && !chosen.has(item.options[i][0]); });
      own.hidden = !item.unfolded || chosen.size >= item.most;
      box.classList.toggle('grid', !!item.unfolded);
      box.closest('.row')?.classList.toggle('wide', !!item.unfolded); // 直接标在行上，点下去当时就是最终的版面
      more.textContent = item.unfolded ? L.close : L.choose;
      more.setAttribute('aria-expanded', !!item.unfolded);
    };
    box.append(own, more);
    fold();
    return box;
  },
  budget(item, value, save, L) {
    const now = { min: value?.min ?? null, max: value?.max ?? null, currency: value?.currency || '', for: value?.for || '' };
    const top = () => {
      const want = Math.max(1000, (now.max || 0) * 1.5, (now.min || 0) * 2), unit = 10 ** Math.floor(Math.log10(want));
      return Math.ceil(want / unit) * unit;
    };
    let limit = top();
    const range = (label) => field('range', 0, { min: 0, step: 10, ariaLabel: label });
    const number = (label) => field('number', '', { min: 0, placeholder: L.unlimited, ariaLabel: label, inputMode: 'decimal' });
    const low = range(L.lowest), high = range(L.highest), from = number(L.lowest), to = number(L.highest);
    const about = field('text', now.for, { placeholder: L.budgetFor, maxLength: 20, ariaLabel: L.budgetFor });
    const rail = el('div', 'rail', el('i'), low, high);
    const paint = () => {
      for (const r of [low, high]) r.max = limit;
      low.value = now.min ?? 0;
      high.value = now.max ?? limit;
      from.value = now.min ?? '';
      to.value = now.max ?? '';
      rail.style.setProperty('--a', low.value / limit);
      rail.style.setProperty('--b', high.value / limit);
    };
    const commit = () => save(now.min === null && now.max === null ? null : { ...now });
    low.oninput = () => { now.min = Math.min(+low.value, now.max ?? limit) || null; paint(); };
    high.oninput = () => { const v = Math.max(+high.value, now.min ?? 0); now.max = v >= limit ? null : v; paint(); };
    low.onchange = high.onchange = commit;
    const typed = (input, name) => {
      const v = input.value === '' ? null : Math.max(0, +input.value);
      now[name] = v;
      if (now.min !== null && now.max !== null && now.min > now.max) [now.min, now.max] = [now.max, now.min];
      limit = top();
      paint();
      commit();
    };
    from.onchange = () => typed(from, 'min');
    to.onchange = () => typed(to, 'max');
    about.onchange = () => { now.for = about.value.trim(); if (now.min !== null || now.max !== null) commit(); };
    paint();
    return el('div', 'budget', rail, el('div', 'numbers', from, el('span', '', '–'), to, about));
  },
  text(item, value, save) {
    const input = field('text', Array.isArray(value) ? value.join('、') : value, { placeholder: item.hint, maxLength: 60, ariaLabel: item.name });
    input.onchange = () => {
      const text = input.value.trim();
      save(!text ? null : item.list ? text.split(/[、,，;；]/).map((v) => v.trim()).filter(Boolean) : text);
    };
    input.onkeydown = (e) => { if (e.key === 'Enter' && !e.isComposing) input.blur(); };
    return input;
  },
  long(item, value, save) {
    const input = field('textarea', value, { placeholder: item.hint, maxLength: item.limit, rows: 3, ariaLabel: item.name });
    const count = el('small', 'count');
    const paint = () => { count.textContent = `${input.value.length}/${item.limit}`; count.classList.toggle('full', input.value.length >= item.limit); };
    input.oninput = paint;
    input.onchange = () => save(input.value.trim() || null);
    paint();
    return el('div', 'long', input, count);
  },
};

const ring = (count, need) => {
  const box = el('div', 'ring', el('b', '', `${count}/${need}`));
  box.style.setProperty('--part', count / need);
  return box;
};

export default function ({ data, parentElement, setTriggerValue }) {
  const root = parentElement.querySelector('.prefs');
  const L = data.labels;
  const state = (root._state ||= { rows: {}, open: null, event: data.events[0]?.id, seen: null });
  if (state.who !== data.who) Object.assign(state, { rows: {}, open: null, event: data.events[0]?.id, seen: null, who: data.who });
  const send = (action, more = {}) => setTriggerValue('do', { action, ...more });
  const items = Object.fromEntries(data.items.map((i) => [i.key, i]));

  // 设置：值没变的行保持原样，开关的动画不会被打断。
  const row = (item) => {
    const mark = JSON.stringify([item.value, item.name, item.options]);
    const old = state.rows[item.key];
    if (old?.mark === mark) return old.node;
    const entry = (state.rows[item.key] = { mark, item });
    item.unfolded = old?.item.unfolded; // 选项变了要重建这一行，展开着的继续展开
    const reset = button('reset', L.reset, () => send('forget', { key: item.key }));
    const save = (value) => {
      entry.mark = JSON.stringify([value, item.name, item.options]);
      reset.hidden = value === null;
      send(value === null ? 'forget' : 'set', { key: item.key, value });
    };
    reset.hidden = item.value === null;
    const other = item.other ? el('em', 'other', item.text) : null;
    entry.node = el('li', `row${item.type === 'long' ? ' tall' : ''}${item.unfolded ? ' wide' : ''}`, el('span', `tile ${TILES[item.key][0]}`, icon(TILES[item.key][1])), el('div', 'name', el('b', '', item.name), el('span', '', item.about)), el('div', 'control', controls[item.type](item, item.value, save, L), other), reset);
    return entry.node;
  };
  const settings = el('ul', 'settings', data.items.map(row));

  // 记忆卡片。点“修改”时就地换成同一种控件。
  const fresh = (id) => state.seen && !state.seen.has(id);
  const card = (id, cls, key, body, actions, value, save) => {
    const box = el('article', `card ${cls}${fresh(id) ? ' fresh' : ''}`, body);
    if (state.open === id) box.append(el('div', 'editor', controls[items[key].type](items[key], value, (v) => { state.open = null; v === null ? draw() : save(v); }, L)));
    box.append(el('div', 'actions', actions, button('link', state.open === id ? L.close : L.edit, () => { state.open = state.open === id ? null : id; draw(); })));
    return box;
  };
  const words = (name, text, ...rest) => el('div', 'words', el('span', 'what', name), el('b', '', text), ...rest);
  const quote = (text) => text && el('p', 'quote', `“${text}”`);
  const wish = (n) => card(`n${n.id}`, 'wish', n.key, words(n.name, n.text, quote(n.quote), el('small', '', L.onlyNow)),
    [button('small-main', L.always, () => send('keep', { id: n.id })), button('link', L.drop, () => send('drop', { id: n.id }))], n.value, (value) => send('edit', { id: n.id, value }));
  const habit = (n) => card(`n${n.id}`, 'habit', n.key, el('div', 'watch', ring(n.count, n.need), words(n.name, n.text,
    el('ul', 'quotes', n.notes.map((q) => el('li', '', el('time', '', q.day), `“${q.quote}”`))),
    el('small', '', n.current ? fill(L.differs, n.current) : fill(L.left, n.need - n.count, n.days)))),
    [button('small-main', n.current ? L.replace : L.now, () => send('keep', { id: n.id })), button('link', L.drop, () => send('drop', { id: n.id }))], n.value, (value) => send('edit', { id: n.id, value }));
  const kept = (n) => card(`k${n.key}`, 'kept', n.key, words(n.name, n.text, quote(n.quote), el('small', '', n.source)),
    [button('link', L.forget, () => send('forget', { key: n.key }))], n.value, (value) => send('set', { key: n.key, value }));
  const empty = (text) => el('p', 'empty', text);
  const column = (cls, title, about, cards, none) => el('section', cls, el('h3', '', title, cards.length ? el('i', '', String(cards.length)) : null), el('p', 'about', about), cards.length ? cards : empty(none));

  // 画像：点一下就地换成输入框，回车或移开焦点保存。
  const trait = (t) => {
    const box = el('li', '');
    const show = button('trait', [el('span', 'what', t.name), el('b', t.text ? '' : 'none', t.text || L.unknown), t.quote ? el('span', 'quote', `“${t.quote}”`) : null], () => {
      const input = field('text', t.value ?? '', { maxLength: 60, ariaLabel: t.name });
      let over = false;
      const done = (keep) => {
        if (over) return;
        over = true;
        input.replaceWith(show);
        if (keep && input.value.trim() && input.value.trim() !== String(t.value ?? '')) send('trait', { key: t.key, value: input.value });
      };
      input.onkeydown = (e) => { if (e.key === 'Enter') done(true); else if (e.key === 'Escape') { done(false); show.focus(); } };
      input.onblur = () => done(true);
      show.replaceWith(input);
      input.focus();
    });
    box.append(show);
    return box;
  };

  const panel = el('div', 'panel');
  const draw = () => {
    const c = data.context;
    panel.replaceChildren(
      el('div', 'flow', column('short', L.short, L.shortAbout, [...data.wishes.map(wish), ...data.habits.map(habit)], L.shortNone),
        el('div', 'belt', el('i')), column('lasting', L.long, L.longAbout, data.kept.map(kept), L.longNone)),
      el('section', 'portrait', el('h3', '', L.portrait), el('p', 'about', L.portraitAbout), el('ul', '', data.portrait.map(trait))),
      el('section', 'context', el('h3', '', L.context), el('p', 'about', L.contextAbout),
        el('div', 'window', ...Array.from({ length: c.size }, (_, i) => el('i', i < c.recent ? 'on' : '')), el('span', '', fill(L.window, c.recent, c.size))),
        c.facts.length ? el('ul', 'facts', c.facts.map((f) => el('li', '', f))) : null,
        c.turns ? button('reset', L.clear, () => send('clear')) : null),
      data.events.length ? el('details', 'history', el('summary', '', L.history), el('ol', '', data.events.map((e) => el('li', '', el('time', '', e.time), el('span', '', e.text), button('link', L.undo, () => send('undo', { id: e.id })))))) : '');
    const history = panel.querySelector('.history');
    if (history) { history.open = !!state.history; history.ontoggle = () => { state.history = history.open; }; }
  };
  draw();
  state.seen = new Set([...data.wishes, ...data.habits].map((n) => `n${n.id}`).concat(data.kept.map((n) => `k${n.key}`)));

  // 刚改过的一项可以立刻撤销。
  const latest = data.events[0];
  let snack = null;
  if (latest && latest.id !== state.event && latest.action !== 'undo') {
    snack = el('div', 'snack', el('span', '', latest.text), button('link', L.undo, () => send('undo', { id: latest.id })));
    snack.setAttribute('role', 'status');
    setTimeout(() => snack.remove(), 6000);
  }
  state.event = latest?.id;
  root.replaceChildren(settings, el('h2', '', L.memory), panel, ...(snack ? [snack] : []));
}
