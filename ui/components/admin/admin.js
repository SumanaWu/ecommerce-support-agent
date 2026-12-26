// 数据全部以文本节点写入页面；图标由页面从 ui/art.py 传来。
const picture = (svg) => {
  const box = document.createElement('template');
  box.innerHTML = svg; // 只用于本项目自己的图标
  return box.content.firstElementChild;
};
const field = (value, attributes) => Object.assign(el('input'), { type: 'text', value }, attributes);

const parts = {
  portrait(root, data, state, send) {
    const L = data.labels;
    // 画像：点一下就地换成输入框，回车或移开焦点保存。
    const trait = (t, tone) => {
      const box = el('li', 'trait', el('span', `tile ${tone}`, picture(t.icon)));
      const show = button('edit', [el('span', 'what', t.name), el('b', t.text ? '' : 'none', t.text || L.unknown), t.quote ? el('span', 'quote', `“${t.quote}”`) : null], () => {
        const input = field(t.value ?? '', { maxLength: 60, ariaLabel: t.name });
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
    const latest = data.events[0];
    const history = data.events.length ? el('details', 'history', el('summary', '', L.history), el('ol', '', data.events.map((e) => el('li', '', el('time', '', e.time), el('span', '', e.text), button('link', L.undo, () => send('undo', { id: e.id })))))) : null;
    if (history) { history.open = !!state.history; history.ontoggle = () => { state.history = history.open; }; }
    let snack = null;
    if (latest && 'event' in state && latest.id !== state.event && latest.action !== 'undo') {
      snack = el('div', 'snack', el('span', '', latest.text), button('link', L.undo, () => send('undo', { id: latest.id })));
      snack.setAttribute('role', 'status');
      setTimeout(() => snack.remove(), 6000);
    }
    state.event = latest?.id;
    root.replaceChildren(...[el('h2', '', L.portrait), el('p', 'lead', L.portraitAbout), el('section', 'board people', data.groups.map((g) => el('div', 'lane', el('span', 'when', g.name), el('ul', 'stops', g.traits.map((t) => trait(t, g.tone))))), history), snack].filter(Boolean));
  },

  // 骨架只建一次，之后每秒只改状态和数字，动画不会被打断。
  live(root, data, state) {
    const L = data.labels, shape = JSON.stringify([L, data.lanes.map((l) => l.nodes.map((n) => n.id)), data.limits.map((l) => l.name)]);
    if (state.shape !== shape) {
      Object.assign(state, { shape, nodes: {}, meters: {}, pick: state.pick ?? 'lead' });
      const node = (n) => {
        const time = el('span', 'time');
        const box = button('node', [el('span', `tile ${n.tone}`, picture(n.icon)), el('span', 'label', el('b', '', n.name), time)], () => { state.pick = n.id; state.paint(); });
        state.nodes[n.id] = { box, time };
        return box;
      };
      state.word = el('p', 'now');
      state.word.setAttribute('role', 'status');
      state.detail = el('div', 'detail');
      const lane = (l) => el('div', `lane ${l.kind}`, el('span', 'when', l.name), el('div', 'stops', l.nodes.flatMap((n, i) => (i && l.kind === 'main' ? [el('div', 'link-belt', el('i')), node(n)] : [node(n)]))));
      const limit = (l, i) => {
        const value = el('b', 'value'), bar = el('div', 'meter', el('i'));
        state.meters[i] = { value, bar };
        return el('li', 'row', el('span', `tile ${l.tone}`, picture(l.icon)), el('div', 'name', el('b', '', l.name), el('span', '', l.about)), l.switches ? el('div', 'switches', l.switches.map(([name, on]) => el('span', on ? 'on' : 'off', `${name} ${on ? L.on : L.off}`))) : el('div', 'gauge', l.most ? bar : null, value));
      };
      state.numbers = el('dl', 'numbers');
      state.table = el('div', 'table');
      root.replaceChildren(el('h2', '', L.flow), el('p', 'lead', L.flowAbout), el('section', 'board', state.word, data.lanes.map(lane), state.detail),
        el('h2', '', L.limits), el('p', 'lead', L.limitsAbout), el('ul', 'settings', data.limits.map(limit)),
        el('h2', '', L.recent), el('p', 'lead', L.recentAbout), el('section', 'board', state.numbers, state.table));
    }
    state.paint = () => {
      state.word.textContent = data.status;
      state.word.dataset.state = data.state;
      for (const l of data.lanes) l.nodes.forEach((n, i) => {
        const { box, time } = state.nodes[n.id];
        box.dataset.state = n.state;
        box.setAttribute('aria-pressed', state.pick === n.id);
        time.textContent = n.time;
        if (l.kind === 'main' && i) box.previousElementSibling.dataset.state = n.state;
        if (state.pick === n.id) state.detail.replaceChildren(el('b', '', n.name), el('p', '', n.about), n.facts.length ? el('ul', '', n.facts.map((f) => el('li', '', f))) : '');
      });
      data.limits.forEach((l, i) => {
        const { value, bar } = state.meters[i];
        value.textContent = l.value;
        if (l.most) bar.style.setProperty('--part', Math.min(1, l.used / l.most));
      });
      const book = JSON.stringify([data.numbers, data.agents]);
      if (state.book === book && state.table.isConnected && state.table.hasChildNodes()) return;
      state.book = book;
      state.numbers.replaceChildren(...data.numbers.map(([name, value]) => el('div', '', el('dt', '', name), el('dd', '', value))));
      state.table.replaceChildren(data.agents.length ? el('table', '', el('thead', '', el('tr', '', L.columns.map((c) => el('th', '', c)))), el('tbody', '', data.agents.map((r) => el('tr', '', r.map((c) => el('td', '', c)))))) : el('p', 'empty', L.none));
    };
    state.paint();
  },
};

export default function ({ data, parentElement, setTriggerValue }) {
  const root = parentElement.querySelector('.admin');
  const state = root._state?.who === data.who ? root._state : (root._state = { who: data.who });
  parts[data.part](root, data, state, (action, more = {}) => setTriggerValue('do', { action, ...more }));
}
