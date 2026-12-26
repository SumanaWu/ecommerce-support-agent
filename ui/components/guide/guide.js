// 内容来自 docs 里的使用指南；这里只负责怎么看、怎么玩。
const TONES = ['green', 'orange', 'blue', 'yellow', 'rose'];
const still = matchMedia('(prefers-reduced-motion: reduce)');
const picture = (svg) => {
  const box = document.createElement('template');
  box.innerHTML = svg; // 只用于本项目自己的图标
  return box.content.firstElementChild;
};
// `代码` 之外都是普通文字。
const rich = (text) => text.split('`').map((part, i) => (i % 2 ? el('code', '', part) : part));

const views = {
  // 一个包裹沿传送带走过每一站；点哪一站就停在哪一站。
  journey(module, { data, state }) {
    const track = el('div', 'track');
    const detail = el('div', 'detail');
    detail.setAttribute('aria-live', 'polite');
    const stops = module.items.map((item, i) => button('stop', '', () => { clearInterval(state.timer); go(i); }, { 'aria-label': item.title }));
    stops.forEach((stop, i) => stop.append(el('span', `dot ${TONES[i % 5]}`, picture(data.icons[i])), el('span', 'label', module.items[i].title)));
    const go = (at) => {
      state.stop = at;
      track.style.setProperty('--at', at);
      stops.forEach((stop, i) => { stop.classList.toggle('past', i < at); stop.setAttribute('aria-current', i === at ? 'step' : 'false'); });
      const words = el('div', 'words', el('h3', '', module.items[at].title), el('p', '', rich(module.items[at].body)));
      detail.className = `detail ${TONES[at % 5]}`;
      detail.replaceChildren(words);
    };
    track.style.setProperty('--n', stops.length);
    track.append(el('div', 'line'), el('i', 'parcel'), ...stops);
    go(state.stop ?? 0);
    if (!still.matches) state.timer = setInterval(() => go((state.stop + 1) % stops.length), 3600);
    return [track, detail];
  },

  // 一段一段冒出来的示范对话，看完可以把第一句真的发出去。
  scenes(module, { data, state, send }) {
    const screen = el('div', 'screen');
    screen.setAttribute('aria-live', 'polite');
    const play = async (at) => {
      const run = (state.run = {});
      state.scene = at;
      tabs.forEach((tab, i) => tab.setAttribute('aria-pressed', i === at));
      screen.replaceChildren();
      for (const line of module.items[at].lines) {
        const bubble = el('div', `bubble ${line.who}`, picture(data.faces[line.who]), el('p', '', still.matches ? line.text : el('span', 'typing', el('i'), el('i'), el('i'))));
        screen.append(bubble);
        if (still.matches) continue;
        await new Promise((done) => setTimeout(done, line.who === 'user' ? 500 : 900));
        if (state.run !== run) return;
        bubble.querySelector('p').replaceChildren(line.text);
        await new Promise((done) => setTimeout(done, 450));
        if (state.run !== run) return;
      }
    };
    const tabs = module.items.map((item, i) => button('scene', item.title, () => play(i)));
    play(state.scene ?? 0);
    const first = () => module.items[state.scene].lines[0].text;
    return [el('div', 'stage', el('div', 'scenes', tabs), el('div', 'phone', screen,
      el('div', 'bar', button('main', data.labels.send, () => send('say', first())), button('quiet', data.labels.again, () => play(state.scene)))))];
  },

  pages(module, { data, send }) {
    return [el('div', 'pages', module.items.map((item, i) => el('section', TONES[i], el('h3', '', picture(data.pageIcons[i]), item.title), el('ul', '', item.points.map((p) => el('li', '', p))),
      data.pages[i] ? button('open', data.labels.open, () => send('open', data.pages[i])) : null)))];
  },

  // 边输入边筛选；展开一条时其他的收起。
  questions(module, { data, state }) {
    const rows = module.items.map((item) => {
      const row = el('details', '', el('summary', '', item.title), el('p', '', rich(item.body)));
      row.name = 'faq';
      row.text = `${item.title} ${item.body}`.toLowerCase();
      return row;
    });
    const none = el('p', 'none', data.labels.none);
    const search = Object.assign(el('input'), { type: 'search', placeholder: data.labels.search, value: state.query ?? '' });
    search.setAttribute('aria-label', data.labels.search);
    const filter = () => {
      state.query = search.value;
      const words = search.value.toLowerCase().split(/\s+/).filter(Boolean);
      rows.forEach((row) => { row.hidden = !words.every((w) => row.text.includes(w)); });
      none.hidden = rows.some((row) => !row.hidden);
    };
    search.oninput = filter;
    filter();
    return [search, el('div', 'faq', rows, none)];
  },

  // 勾选进度只存在这台电脑的浏览器里。
  scripts(module, { data, state, send }) {
    const store = 'support-guide-progress';
    const done = JSON.parse(localStorage.getItem(store) || '{}');
    const list = el('div', 'list');
    const steps = el('div', 'steps');
    const count = (i) => module.items[i].steps.filter((_, n) => done[`${i}.${n}`]).length;
    const show = () => {
      const at = (state.script ??= 0);
      list.replaceChildren(...module.items.map((item, i) => {
        const tab = button('script', '', () => { state.script = i; show(); }, { 'aria-pressed': i === at });
        const meter = el('span', 'meter', el('i'));
        meter.style.setProperty('--done', count(i) / item.steps.length);
        tab.append(el('b', '', item.title), el('small', '', `${count(i)}/${item.steps.length}`), meter);
        return tab;
      }));
      const item = module.items[at];
      steps.replaceChildren(el('p', 'about', item.body), el('ol', '', item.steps.map((step, n) => {
        const id = `${at}.${n}`;
        const tick = Object.assign(el('input'), { type: 'checkbox', checked: !!done[id] });
        tick.setAttribute('aria-label', fill(data.labels.step, n + 1));
        tick.onchange = () => { done[id] = tick.checked; localStorage.setItem(store, JSON.stringify(done)); show(); steps.querySelectorAll('input')[n].focus(); };
        return el('li', done[id] ? 'done' : '', tick, el('div', '', step.say ? el('b', '', step.say) : null, el('p', '', step.note)), step.say ? button('open', data.labels.send, () => send('say', step.say)) : null);
      })), ...(count(at) === item.steps.length ? [el('p', 'finished', data.labels.finished)] : []));
    };
    show();
    return [el('div', 'stage', list, steps)];
  },
};

export default function ({ data, parentElement, setTriggerValue }) {
  const root = parentElement.querySelector('.guide');
  const state = (root._state ||= { at: Number(sessionStorage.getItem('support-guide-at')) || 0 });
  const send = (action, value) => setTriggerValue('do', { action, value });
  const tabs = el('div', 'tabs');
  const body = el('div', 'body');
  const show = (at) => {
    clearInterval(state.timer);
    state.run = null;
    state.at = at;
    sessionStorage.setItem('support-guide-at', at);
    [...tabs.children].forEach((tab, i) => { tab.setAttribute('aria-selected', i === at); tab.tabIndex = i === at ? 0 : -1; });
    const module = data.modules[at];
    body.replaceChildren(...(module.about ? [el('p', 'about', module.about)] : []), ...views[module.view](module, { data, state, send }));
  };
  tabs.setAttribute('role', 'tablist');
  tabs.append(...data.modules.map((module, i) => {
    const tab = button(`tab ${TONES[i]}`, '', () => show(i), { role: 'tab' });
    tab.append(picture(data.moduleIcons[i]), el('span', '', module.title));
    return tab;
  }));
  tabs.onkeydown = (e) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (step) { show((state.at + step + data.modules.length) % data.modules.length); tabs.children[state.at].focus(); }
  };
  body.setAttribute('role', 'tabpanel');
  root.replaceChildren(tabs, body, el('p', 'foot', el('b', '', data.note.title), rich(data.note.about)));
  show(Math.min(state.at, data.modules.length - 1));
  return () => { clearInterval(state.timer); state.run = null; };
}
