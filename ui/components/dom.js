// 各组件共用：文字一律以文本节点写入页面。
const el = (tag, cls, ...children) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
};
const button = (cls, text, onclick, attributes = {}) => {
  const node = el('button', cls, text);
  node.type = 'button';
  node.onclick = onclick;
  for (const [k, v] of Object.entries(attributes)) node.setAttribute(k, v);
  return node;
};
const fill = (text, ...values) => values.reduce((out, v, i) => out.replace(`{${i}}`, v), text);
