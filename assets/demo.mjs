import { compareWeights, returnWindow } from './rules.mjs';

const get = (id) => document.getElementById(id);
const projectIds = ['aftercare', 'auditor'];
const kinds = { draft: '复核草稿', calendar: '日期核算', extract: '原文核对', clarify: '追问', abstain: '无法确认', review: '待复核' };
let demoData;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function showProject(scroll) {
  const hash = location.hash.slice(1);
  const selected = projectIds.includes(hash) ? hash : 'aftercare';
  for (const id of projectIds) {
    get(id).hidden = id !== selected;
    if (id === selected) get(`${id}-tab`).setAttribute('aria-current', 'true');
    else get(`${id}-tab`).removeAttribute('aria-current');
  }
  if (scroll && projectIds.includes(hash)) get('projects').scrollIntoView();
}

function answerCard(label, view) {
  const card = element('article', undefined, 'answer');
  card.append(element('h3', label), element('span', kinds[view.kind] ?? view.kind, 'status'));
  card.append(element('p', view.answer, 'summary'));
  const metadata = [view.plan ? `规划：${view.plan}` : '', view.keys.length ? `候选文档：${view.keys.join(' · ')}` : '本次回放没有检索候选'].filter(Boolean);
  for (const line of metadata) card.append(element('p', line, 'meta'));
  if (view.refs.length) {
    const evidence = element('details');
    evidence.append(element('summary', `查看 ${view.refs.length} 处引用原文`));
    for (const [id, from, to, text] of view.refs) {
      const quote = element('blockquote');
      quote.append(element('code', `${id}  ${from}–${to}`), element('p', text));
      evidence.append(quote);
    }
    card.append(evidence);
  }
  return card;
}

function showCase() {
  const selected = demoData.cases.find((item) => item.id === get('case-select').value);
  if (!selected) return;
  get('case-question').textContent = selected.question;
  get('case-comparison').replaceChildren(answerCard('普通 RAG', selected.views.plain), answerCard('Agentic RAG', selected.views.agent));
}

function showImage() {
  const selected = demoData.images.find((item) => item.id === get('image-select').value);
  if (!selected) return;
  const image = get('sample-image');
  image.src = selected.image;
  image.alt = `合成克重卡，印刷内容为 ${selected.printed}`;
  image.hidden = false;
  const describe = (reading) => reading === 'unknown' ? '待复核' : `${reading} g`;
  const values = element('dl');
  for (const [label, value] of [['旧版读数', describe(selected.before)], ['V4 建议', describe(selected.new)]]) {
    const cell = element('div');
    cell.append(element('dt', label), element('dd', value));
    values.append(cell);
  }
  get('image-facts').replaceChildren(
    element('p', selected.title, 'eyebrow'),
    element('h3', `材料印刷内容 ${selected.printed}`),
    values,
    element('p', `多角度记录：${selected.views.join(' / ')}`, 'meta'),
  );
}

function result(node, tone, title, description) {
  node.className = `result ${tone}`;
  node.replaceChildren(element('strong', title), element('p', description));
}

function showCalendar() {
  const view = returnWindow(Object.fromEntries(new FormData(get('calendar-form'))));
  const node = get('calendar-result');
  if (view.status === 'review') {
    result(node, 'warn', '需要补充信息', view.reason);
    return;
  }
  const valid = view.status === 'inside';
  result(node, valid ? 'good' : 'warn', valid ? '在退货时间窗口内' : '已超出退货时间窗口',
    `按付款日选用 ${view.policy}。签收至申请相隔 ${view.elapsed} 个自然日，政策上限 ${view.limit} 天。`);
  if (demoData) {
    const details = element('details');
    details.append(element('summary', `查看 ${view.policy} 模拟条款`), element('blockquote', demoData.policies[view.policy]));
    node.append(details);
  }
}

function showRule() {
  const view = compareWeights(Object.fromEntries(new FormData(get('rule-form'))));
  const titles = { pass: '通过重量一致性检查', reject: '未通过重量一致性检查', review: '需要复核' };
  const calculation = view.reason ?? `正面 ${view.front} g，背面 ${view.back} g；差值 ${view.difference} g，允许差值 ${view.limit} g。`;
  result(get('rule-result'), view.status === 'pass' ? 'good' : 'warn', titles[view.status], calculation);
}

function formHandler(id, render) {
  const form = get(id);
  form.addEventListener('submit', (event) => {
    event.preventDefault();
    render();
  });
  form.addEventListener('change', render);
}

function addOptions(id, data) {
  const select = get(id);
  for (const entry of data) select.add(new Option(entry.title, entry.id));
  select.disabled = false;
}

for (const anchor of document.querySelectorAll('a[href="#aftercare"], a[href="#auditor"]')) {
  anchor.addEventListener('click', () => {
    if (location.hash === anchor.hash) showProject(true);
  });
}
for (const button of document.querySelectorAll('[data-weight]')) {
  button.addEventListener('click', () => {
    const form = get('rule-form').elements;
    form.front.value = '100';
    form.frontUnit.value = 'g';
    form.backUnit.value = 'kg';
    form.back.value = { equal: '0.099', over: '0.098', missing: '' }[button.dataset.weight];
    showRule();
  });
}

formHandler('calendar-form', showCalendar);
formHandler('rule-form', showRule);
get('case-select').addEventListener('change', showCase);
get('image-select').addEventListener('change', showImage);
window.addEventListener('hashchange', () => showProject(true));
showProject(true);
showCalendar();
showRule();

try {
  const response = await fetch(new URL('./data.json', import.meta.url));
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  demoData = await response.json();
  addOptions('case-select', demoData.cases);
  addOptions('image-select', demoData.images);
  showCase();
  showImage();
  showCalendar();
} catch {
  get('demo-error').hidden = false;
}
