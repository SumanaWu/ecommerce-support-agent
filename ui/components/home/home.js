// 传送带、图标和头像是本项目自带的 SVG；其余文字一律以文本节点写入。
const drawn = (markup, cls) => {
  const box = el('span', cls);
  box.innerHTML = markup;
  return box;
};
const LOOP = 60000;  // 和 home.css 里 convey 的时长一致
const ARROW = '<svg width="16" height="16" viewBox="0 0 16 16"><path d="M2 8h12M9 3l5 5-5 5"/></svg>';

export default function ({ data, parentElement, setTriggerValue }) {
  const root = parentElement.querySelector('.home');
  const L = data.labels;
  const state = (root._state ||= { started: performance.now(), parts: {} });
  if (!root.firstChild) root.append(...['hello', 'stage', 'rows', 'greet', 'picks'].map((name) => el('div', name)));
  // 只重画变了的部分：等问候时页面会反复刷新，传送带和已经落下的推荐不能跟着重来。
  const part = (name, value, draw) => {
    const stamp = JSON.stringify(value);
    if (state.parts[name] === stamp) return;
    state.parts[name] = stamp;
    draw(root.querySelector('.' + name));
  };

  part('hello', [L.title, L.about], (box) => box.replaceChildren(el('h1', '', L.title), el('p', '', L.about)));
  part('stage', data.belt, (box) => {
    box.innerHTML = data.belt;
    box.querySelector('.moving').style.animationDelay = `-${(performance.now() - state.started) % LOOP}ms`;  // 换打扮时接着走，不跳回起点
    for (const parcel of box.querySelectorAll('.hop')) {
      parcel.onclick = () => { parcel.classList.remove('up'); void parcel.getBoundingClientRect(); parcel.classList.add('up'); };
      parcel.onanimationend = () => parcel.classList.remove('up');
    }
  });
  part('rows', data.rows, (box) => box.replaceChildren(...data.rows.map((row) => button(`row ${row.tone}`, '', () => setTriggerValue('ask', row.ask))
    ).map((node, i) => (node.append(drawn(data.rows[i].icon, 'tile'), el('b', '', data.rows[i].title), el('span', 'q', data.rows[i].ask), drawn(ARROW, 'go')), node))));
  part('greet', [data.said, data.waiting, data.more, L.again], (box) => {
    const say = el('div', 'say' + (data.said ? '' : ' wait'), data.said || el('span', 'dots', el('i'), el('i'), el('i'), el('span', 'hidden', L.wait)));
    say.setAttribute('aria-live', 'polite');
    const again = data.more ? button('again', L.again, () => setTriggerValue('again', Date.now())) : null;
    if (again) again.disabled = data.waiting;
    box.replaceChildren(drawn(data.avatar, 'face'), say, ...(again ? [again] : []));
  });
  part('picks', data.picks, (box) => {
    const cards = data.picks.map((pick, i) => {
      const card = button(`pick ${pick.tone}`, '', () => setTriggerValue('ask', pick.ask), pick.detail ? { title: pick.detail } : {});
      card.style.setProperty('--i', i);
      card.append(drawn(pick.icon, 'pic'), el('span', 'what', el('b', '', pick.name), el('small', '', pick.brand)), el('span', 'price', pick.price), el('span', 'why', el('em', '', pick.why), pick.reason));
      return card;
    });
    // 换一批时旧的先收走，新的再落下。
    const old = [...box.children];
    old.forEach((card) => card.classList.add('leave'));
    setTimeout(() => box.replaceChildren(...cards), old.length ? 260 : 0);
  });
}
