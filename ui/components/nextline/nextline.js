export default ({ data, parentElement }) => {
  // 换了一句时 Streamlit 只是再执行一遍，不会先清理上一次，监听和按钮要自己撤
  parentElement.off?.();
  if (!data.text) return;
  const field = () => document.querySelector('[data-testid="stChatInput"] textarea');
  const take = () => {
    const box = field();
    if (!box) return;
    // 输入框归 React 管，要走原生的 setter 它才认这次输入
    Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set.call(box, data.text);
    box.dispatchEvent(new Event('input', { bubbles: true }));
    box.focus();
  };
  // 只在框是空的时候接管 Tab，打了字之后照常用来切换焦点
  const press = (event) => {
    if (event.key !== 'Tab' || event.shiftKey || event.isComposing || event.target !== field() || event.target.value) return;
    event.preventDefault();
    take();
  };
  const chip = button('nextline', [el('kbd', '', 'Tab'), el('span', '', data.label)], take, { 'aria-label': fill(data.hint, data.text) });
  const place = () => {
    const bar = document.querySelector('[data-testid="stChatInput"]');
    if (bar && !bar.contains(chip)) bar.append(chip);
  };
  const watch = new MutationObserver(place);
  watch.observe(document.body, { childList: true, subtree: true });
  place();
  document.addEventListener('keydown', press, true);
  parentElement.off = () => {
    watch.disconnect();
    document.removeEventListener('keydown', press, true);
    chip.remove();
  };
  return parentElement.off;
};
