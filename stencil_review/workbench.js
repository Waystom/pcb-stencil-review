'use strict';
const $ = (id) => document.getElementById(id);
const local = document.documentElement.dataset.app === 'true';
// A pristine copy produces a standalone document even after an import or a search.
const template = document.documentElement.cloneNode(true);
template.querySelector('#data').textContent = '';
const node = (tag, text, name) => {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (name) el.className = name;
  return el;
};
function svg(tag, attrs, text) {
  const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  if (text !== undefined) el.textContent = text;
  return el;
}
function icon(id) {
  const el = svg('svg', { 'aria-hidden': 'true' });
  el.append(svg('use', { href: '#' + id }));
  return el;
}
function button(label, action, name) {
  const el = node('button', label, name);
  el.type = 'button';
  el.onclick = action;
  return el;
}
const press = (el, value) => el.setAttribute('aria-pressed', !!value);
const fmt = (n) => String(+n.toFixed(4));
const sign = (n) => (n > 0 ? '+' : '') + fmt(n);
const size = (bounds) => [bounds[2] - bounds[0], bounds[3] - bounds[1]];
const pair = (xy) => xy.map(fmt).join(' × ');
const position = (xy) => xy.map(fmt).join(', ');
const sides = (c, v) => [c.old_group || v.before[c.before], c.new_group || v.after[c.after]];
const boards = (s) =>
  s
    .replace(/^simulated-factory\.json$/, '模拟制作稿 · A')
    .replace(/^coupon-([ABS])\.json$/i, 'Coupon $1')
    .replace(/^geometry-([AB])\.json$/, '异形样例 $1')
    .replace(/\.eprj3$/i, '');
let result,
  key,
  view,
  selected,
  mode,
  filtered,
  first,
  second,
  currentSample = 'board';
let related, linksLabel;
let layers, labels, extents, origin, scale, fitScale, drag;
const canvas = $('board');

function boundsOf(items) {
  const box = [Infinity, Infinity, -Infinity, -Infinity];
  for (const o of items)
    if (o) {
      const b = o.bounds;
      for (let i = 0; i < 4; i++) box[i] = (i < 2 ? Math.min : Math.max)(box[i], b[i]);
    }
  return box;
}
function metric(c) {
  const [a, b] = sides(c, view);
  if (!a || !b) return '中心 (' + position((a || b).center) + ') mm';
  if (c.kind === 'reshaped' && c.area_delta === 0) return '轮廓改变 · 面积相同';
  const parts = [];
  if (c.delta.some(Boolean)) parts.push('ΔX ' + sign(c.delta[0]) + '  ΔY ' + sign(c.delta[1]) + ' mm');
  if (c.before_ids.length + c.after_ids.length > 2)
    parts.push(c.before_ids.length + ' → ' + c.after_ids.length + ' 窗');
  if (c.area_percent !== null && (c.area_percent || !parts.length))
    parts.push('面积 ' + sign(c.area_percent) + '%');
  return parts.join(' · ');
}
function switchTo(next) {
  $('toast').hidden = true;
  key = next;
  view = result[key];
  first = key === 'production' ? '制作稿' : '旧版';
  second = key === 'history' ? '制作稿' : '新版';
  related = new Map();
  for (const link of key === 'production' ? [] : result.links) {
    if (!related.has(link[key])) related.set(link[key], []);
    related.get(link[key]).push(link[key === 'design' ? 'history' : 'design']);
  }
  linksLabel = key === 'design' ? '历史调整' : '本次改动';
  $('history').hidden = !result.history;
  $('production').hidden = !result.production;
  $('simulation').hidden = !result.history || !boards(result.history.files[1]).includes('模拟制作稿');
  for (const id of ['design', 'history', 'production']) {
    press($(id), id === key);
    $(id).querySelector('b').textContent = result[id]?.changes.length ?? 0;
  }
  const [a, b] = view.files.map(boards);
  $('title').replaceChildren(a, node('span', '→'), b);
  $('title').title = view.files.join(' → ');
  document.querySelector('[data-view=old]').textContent = first;
  document.querySelector('[data-view=new]').textContent = second;
  $('total').textContent = view.changes.length;
  $('numbers').replaceChildren(
    '开口 ',
    node('b', view.before.length),
    ' → ',
    node('b', view.after.length),
    '　不变 ',
    node('b', view.unchanged),
    '　待核归属 ',
    node('b', view.changes.filter((c) => c.manual).length),
  );
  $('basis').textContent =
    view.basis +
    (view.offset.some(Boolean) ? ' · 平移 (' + position(view.offset) + ') mm' : ' · 无偏移');
  if (view.input_offsets) {
    $('basis').textContent =
      '旧版坐标系 · 制作稿 (' +
      position(view.input_offsets[0]) +
      ') ／ 新版 (' +
      position(view.input_offsets[1]) +
      ') mm';
  }
  $('basis').title =
    (view.input_bases ? view.input_bases.join(' / ') + ' · ' : '') + $('basis').textContent;
  $('dimensions').textContent = view.bounds ? pair(size(view.bounds)) + ' mm' : '单位 mm';
  $('query').value = '';
  $('kind').replaceChildren(
    new Option('全部差异', 'all'),
    new Option('未复核', 'pending'),
    new Option('待核归属', 'manual'),
  );
  if (related.size) $('kind').add(new Option('关联' + linksLabel + ' (' + related.size + ')', 'linked'));
  for (const [type, title] of new Map(view.changes.map((c) => [c.kind, c.title]))) {
    $('kind').add(new Option(title, type));
  }
  $('disclaimer').textContent =
    ([a, b].some((n) => n.includes('模拟制作稿')) ? '制作稿为模拟数据。' : '') +
    '结果供工艺复核使用，钢网能否复用请由工艺人员确认。';
  mode = key === 'production' ? 'diff' : 'both';
  selected = -1;
  extents = boundsOf([
    ...view.before,
    ...view.after,
    { bounds: view.bounds || [Infinity, Infinity, -Infinity, -Infinity] },
  ]);
  showRows();
  $('rows').scrollTop = 0;
  renderBoard();
}

// Replacing the SVG groups also drops their transform. Always restore a viewport.
function renderBoard({ keepViewport = false } = {}) {
  for (const el of document.querySelectorAll('[data-view]')) press(el, el.dataset.view === mode);
  for (const el of document.querySelectorAll('[data-side]'))
    el.hidden = !['both', 'diff'].includes(mode) && el.dataset.side !== mode;
  const diff = mode === 'diff';
  $('areaBar').hidden = !diff;
  $('unchanged').hidden = diff;
  $('first').textContent = (diff ? '仅' : '') + first;
  $('second').textContent = (diff ? '仅' : '') + second;
  const focus = view.changes[selected];
  const amount = (value) => (value > 0 && value < 0.0001 ? '<0.0001' : fmt(value));
  const oldArea = amount(focus ? focus.before_only.area : view.before_only_area);
  const newArea = amount(focus ? focus.after_only.area : view.after_only_area);
  $('areaBar').replaceChildren(
    node('span', focus ? '当前项' : '全板'),
    node('b', '仅' + first + ' ' + oldArea),
    node('b', '仅' + second + ' ' + newArea),
    'mm²',
  );
  canvas.classList.toggle('difference', diff);
  layers = svg('g', {});
  labels = svg('g', {});
  canvas.replaceChildren(layers, labels);
  if (view.outline) layers.append(svg('path', { d: view.outline, class: 'outline' }));
  for (const [side, items, ids] of [
    ['old', view.before, 'before_ids'],
    ['new', view.after, 'after_ids'],
  ]) {
    const index = new Map();
    view.changes.forEach((c, i) => c[ids].forEach((j) => index.set(j, i)));
    items.forEach((o, j) => {
      const i = index.get(j);
      if (i === undefined ? side === 'new' : !diff && mode !== 'both' && mode !== side) return;
      let style = diff ? 'context-shape' : i === undefined ? 'fixed' : side;
      if (selected >= 0 && selected !== i) style += ' faint';
      const el = svg('path', { d: o.path, class: style });
      if (i !== undefined) el.dataset.index = i;
      const title = i !== undefined ? view.changes[i].label : o.ref ? o.ref + '.' + o.pin : '未变开口';
      el.append(svg('title', {}, title + '  ' + fmt(o.area) + ' mm²'));
      layers.append(el);
    });
  }
  if (diff)
    view.changes.forEach((c, i) => {
      for (const [side, region, label] of [
        ['old', c.before_only, first],
        ['new', c.after_only, second],
      ]) {
        if (!region.path) continue;
        const path = svg('path', {
          d: region.path,
          class: side + (selected >= 0 && i !== selected ? ' faint' : ''),
        });
        path.dataset.index = i;
        path.append(svg('title', {}, c.label + ' · 仅' + label + ' ' + amount(region.area) + ' mm²'));
        layers.append(path);
      }
    });
  if (keepViewport) draw();
  else resetZoom();
}
function frame(box, localView) {
  const [w, h] = size(box);
  const W = canvas.clientWidth,
    H = canvas.clientHeight;
  const freeW = Math.max(W * 0.55, W - 100),
    freeH = Math.max(H * 0.5, H - 97);
  const z = Math.min(freeW / Math.max(w, 0.000001), freeH / Math.max(h, 0.000001));
  if (!localView) fitScale = z;
  origin = [(box[0] + box[2]) / 2, -(box[1] + box[3]) / 2];
  scale = localView ? Math.max(fitScale, z * 0.72) : z;
  draw();
}
function resetZoom() {
  frame(extents, false);
  if (selected >= 0) frame(boundsOf(sides(view.changes[selected], view)), true);
}
function draw() {
  const W = canvas.clientWidth,
    H = canvas.clientHeight;
  const x = W / 2 - origin[0] * scale,
    y = H / 2 - origin[1] * scale;
  layers.setAttribute('transform', 'translate(' + x + ' ' + y + ') scale(' + scale + ')');
  $('zoom').textContent = Math.round((scale / fitScale) * 100) + '%';
  const unit = 10 ** Math.floor(Math.log10(78 / scale));
  const mm = [5, 2, 1].find((v) => v * unit * scale <= 78) * unit;
  $('scale').textContent = +mm.toPrecision(3) + ' mm';
  $('scale').style.width = mm * scale + 'px';
  labels.replaceChildren();
  if (selected >= 0 || view.changes.length > 24) return;
  // Keep callouts out of the paste geometry. Fall back to a plain path on dense boards.
  const project = (b) => [x + b[0] * scale, y - b[3] * scale, x + b[2] * scale, y - b[1] * scale];
  const used = [...view.before, ...view.after].map((o) => project(o.bounds));
  view.changes.forEach((c, i) => {
    if (c.manual || (mode === 'old' && !c.before_ids.length) || (mode === 'new' && !c.after_ids.length))
      return;
    const [l, t, r, b] = project(boundsOf(sides(c, view)));
    const cx = (l + r) / 2,
      cy = (t + b) / 2,
      w = 16 + c.label.length * 7,
      h = 20;
    if (cx < 0 || cy < 0 || cx > W || cy > H || w > 130) return;
    const options = [
      [cx - w / 2, t - 36],
      [cx - w / 2, b + 16],
      [r + 18, cy - 10],
      [l - w - 18, cy - 10],
      [l - w, t - 31],
      [r, t - 31],
      [r + 18, t - 27],
      [r + 18, b + 7],
      [l - w - 18, t - 27],
      [l - w - 18, b + 7],
    ];
    for (const [u, v] of options) {
      if (
        u < 8 ||
        v < 35 ||
        u + w > W - 8 ||
        v + h > H - 32 ||
        used.some((z) => u < z[2] + 3 && u + w > z[0] - 3 && v < z[3] + 3 && v + h > z[1] - 3)
      )
        continue;
      used.push([u, v, u + w, v + h]);
      const color = c.kind === 'removed' || mode === 'old' ? '#ffc36c' : '#82eed4';
      const g = svg('g', { 'data-index': i, cursor: 'pointer' });
      g.append(
        svg('line', {
          x1: Math.min(r, Math.max(l, u + w / 2)),
          y1: Math.min(b, Math.max(t, v + h / 2)),
          x2: u + w / 2,
          y2: v + h / 2,
          stroke: color,
          opacity: '.72',
        }),
        svg('rect', {
          x: u,
          y: v,
          width: w,
          height: h,
          rx: 4,
          fill: '#173244',
          stroke: color,
          'stroke-opacity': '.48',
        }),
        svg(
          'text',
          {
            x: u + w / 2,
            y: v + 14,
            'text-anchor': 'middle',
            'font-family': 'monospace',
            'font-size': 12,
            fill: color,
          },
          c.label,
        ),
      );
      labels.append(g);
      break;
    }
  });
}
function zoom(factor, x = 0, y = 0) {
  const next = Math.max(
    fitScale * 0.4,
    Math.min(Math.max(500, scale / fitScale) * fitScale, scale * factor),
  );
  origin[0] += x * (1 / scale - 1 / next);
  origin[1] += y * (1 / scale - 1 / next);
  scale = next;
  draw();
}
canvas.addEventListener(
  'wheel',
  (e) => {
    e.preventDefault();
    const r = canvas.getBoundingClientRect();
    zoom(
      e.deltaY < 0 ? 1.18 : 1 / 1.18,
      e.clientX - r.left - r.width / 2,
      e.clientY - r.top - r.height / 2,
    );
  },
  { passive: false },
);
canvas.onpointerdown = (e) => {
  if (e.button || drag) return;
  drag = {
    id: e.pointerId,
    x: e.clientX,
    y: e.clientY,
    origin: origin.slice(),
    index: e.target.closest('[data-index]')?.dataset.index,
  };
  canvas.setPointerCapture(e.pointerId);
};
canvas.onpointermove = (e) => {
  if (e.pointerId !== drag?.id) return;
  const x = e.clientX - drag.x,
    y = e.clientY - drag.y;
  if (Math.hypot(x, y) > 4) drag.moved = true;
  if (drag.moved) {
    origin = [drag.origin[0] - x / scale, drag.origin[1] - y / scale];
    draw();
  }
};
canvas.onpointerup = (e) => {
  if (e.pointerId !== drag?.id) return;
  if (!drag.moved && drag.index !== undefined) {
    if (!filtered.includes(+drag.index)) {
      $('kind').value = 'all';
      $('query').value = '';
    }
    choose(+drag.index);
  }
  drag = null;
};
canvas.onlostpointercapture = () => (drag = null);
$('minus').onclick = () => zoom(1 / 1.3);
$('plus').onclick = () => zoom(1.3);
$('zoom').onclick = resetZoom;
$('fitAll').onclick = () => choose(-1);
for (const el of document.querySelectorAll('[data-view]'))
  el.onclick = () => {
    mode = el.dataset.view;
    renderBoard({ keepViewport: true });
    describe();
  };

// Checklist state belongs to each separate comparison, never to a global pad ID.
function toggle(i, advance = false) {
  const c = view.changes[i];
  c.reviewed = !c.reviewed;
  const next = filtered
    .slice(filtered.indexOf(i) + 1)
    .concat(filtered.slice(0, filtered.indexOf(i)))
    .find((j) => !view.changes[j].reviewed);
  if (advance && c.reviewed && next !== undefined) choose(next);
  else if ($('kind').value === 'pending' && selected === i && c.reviewed) choose(-1);
  else showRows();
}
function describe() {
  const c = view.changes[selected],
    panel = $('detail');
  panel.hidden = !c;
  $('foot').hidden = !!c;
  $('explain').hidden = !c;
  if (!c) return;
  const [a, b] = sides(c, view);
  const absent = (mode === 'old' && !a) || (mode === 'new' && !b);
  $('explain').textContent = c.label + ' · ' + (absent ? '此版本无开口' : metric(c));
  const head = node('div', undefined, 'heading');
  const close = button('', () => choose(-1), 'quiet');
  close.ariaLabel = '关闭详情';
  close.append(icon('close'));
  head.append(
    node('h3', c.label),
    node('span', c.title, 'chip'),
    node('div', undefined, 'spacer'),
    close,
  );
  panel.replaceChildren(head);
  if (c.manual) panel.append(node('p', c.manual + '，请人工核实归属。', 'note'));
  const table = node('table');
  const row = (label, v, w, tag = 'td') => {
    const tr = node('tr');
    tr.append(node('th', label), node(tag, v), node(tag, w));
    table.append(tr);
  };
  const stat = (name, convert) => row(name, ...[a, b].map((o) => (o ? convert(o) : '—')));
  row('开口数据', first, second, 'th');
  row('数量', c.before_ids.length, c.after_ids.length);
  stat('宽 × 高 mm', (o) => pair(size(o.bounds)));
  stat('中心 mm', (o) => position(o.center));
  stat('面积 mm²', (o) => fmt(o.area));
  if (mode === 'diff') row('独有 mm²', fmt(c.before_only.area), fmt(c.after_only.area));
  const actions = node('div', undefined, 'actions');
  actions.append(
    button('下一项', () => step(1)),
    button(c.reviewed ? '撤销复核' : '标为已复核', () => toggle(selected, true), 'primary'),
  );
  panel.append(table);
  if (related.has(selected)) {
    const other = key === 'design' ? 'history' : 'design';
    for (const j of related.get(selected)) {
      const otherChange = result[other].changes[j];
      const area = otherChange.area_percent === null ? '' : ' ' + sign(otherChange.area_percent) + '%';
      const link = button(
        linksLabel + ' · ' + otherChange.title + area + '　查看 ↗',
        () => {
          switchTo(other);
          choose(j);
        },
        'related',
      );
      link.title = '两项涉及相同旧版开口，点此切换对照组';
      panel.append(link);
    }
  }
  const note = node('input', undefined, 'noteField');
  note.placeholder = '添加复核备注（随报告导出）';
  note.maxLength = 400;
  note.setAttribute('aria-label', '复核备注');
  note.value = c.note;
  note.oninput = () => {
    c.note = note.value;
  };
  panel.append(note, actions);
  panel.scrollTop = 0;
}
function showRows() {
  const query = $('query').value.trim().toUpperCase(),
    kind = $('kind').value;
  const reviewed = view.changes.filter((c) => c.reviewed).length,
    total = view.changes.length;
  $('progress').textContent = total ? '已复核 ' + reviewed + ' / ' + total : '无需逐项复核';
  $('fill').style.width = (total ? (reviewed / total) * 100 : 100) + '%';
  const rows = $('rows');
  const list = document.createDocumentFragment();
  filtered = [];
  view.changes.forEach((c, i) => {
    if (!c.label.toUpperCase().includes(query)) return;
    if (
      !(
        kind === 'all' ||
        (kind === 'linked' && related.has(i)) ||
        c.kind === kind ||
        (kind === 'manual' && c.manual) ||
        (kind === 'pending' && !c.reviewed)
      )
    )
      return;
    filtered.push(i);
    const row = node('div', undefined, 'row' + (i === selected ? ' active' : ''));
    const done = button('', () => toggle(i), 'mark');
    const circle = node('span');
    circle.append(icon('check'));
    done.append(circle);
    done.setAttribute('aria-label', c.label + (c.reviewed ? ' 撤销复核' : ' 标为已复核'));
    done.title = c.reviewed ? '撤销复核' : '标为已复核';
    press(done, c.reviewed);
    const target = button('', () => choose(i), 'target');
    press(target, i === selected);
    const text = metric(c);
    target.append(
      node('b', c.label),
      node('span', c.title, c.kind),
      node('small', (c.manual ? '待核 · ' : '') + text, c.manual ? 'warn' : ''),
    );
    if (related.has(i)) target.querySelector('b').append(node('em', linksLabel));
    target.title = c.label + ' · ' + text;
    row.append(done, target, icon('arrow'));
    list.append(row);
  });
  if (!filtered.length) {
    const empty = node('div', undefined, 'empty');
    empty.append(
      node('b', total ? '没有符合条件的差异' : '未发现开口变化'),
      total ? '试试其他位号或筛选条件' : view.unchanged + ' 个开口在对齐后完全重合',
    );
    if (!total && key === 'design' && result.production?.changes.length) {
      empty.append(
        button(
          '制作稿对新版仍有 ' + result.production.changes.length + ' 项差异　↗',
          () => switchTo('production'),
          'check-production',
        ),
      );
    }
    list.append(empty);
  }
  rows.replaceChildren(list);
  $('foot').textContent =
    total && total === reviewed
      ? '本组已逐项复核，可导出清单'
      : total
        ? '选择一项查看局部叠图与尺寸'
        : '已完成几何比较';
  describe();
}
function choose(i) {
  selected = i;
  if (i >= 0 && mode !== 'diff') mode = 'both';
  showRows();
  renderBoard();
  const row = $('rows').querySelector('.active');
  if (row) {
    const top = row.getBoundingClientRect().top - $('rows').getBoundingClientRect().top;
    if (top < 0 || top + row.offsetHeight > $('rows').clientHeight) $('rows').scrollTop += top;
  }
}
function step(delta) {
  if (!filtered.length) return;
  const current = selected < 0 ? (delta > 0 ? -1 : 0) : filtered.indexOf(selected);
  choose(filtered[(current + delta + filtered.length) % filtered.length]);
}
$('query').oninput = $('kind').onchange = () => choose(-1);
$('design').onclick = () => switchTo('design');
$('history').onclick = () => switchTo('history');
$('production').onclick = () => switchTo('production');
$('how').onclick = () => $('guide').showModal();
for (const el of document.querySelectorAll('.dismiss')) el.onclick = () => el.closest('dialog').close();
function menu(show) {
  $('formats').hidden = !show;
  $('save').setAttribute('aria-expanded', String(show));
}
$('save').onclick = () => menu($('formats').hidden);
document.addEventListener('click', (e) => {
  if (!e.target.closest('.dropdown')) menu(false);
});
document.addEventListener('keydown', (e) => {
  if (document.querySelector('dialog[open]')) return;
  if (e.key === 'Escape' && !$('formats').hidden) return menu(false);
  if (['INPUT', 'SELECT'].includes(e.target.tagName)) return;
  if (e.key === 'Escape') choose(-1);
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    step(e.key === 'ArrowDown' ? 1 : -1);
  }
});

function csv() {
  const grid = [
    [
      '分组',
      '旧版',
      '对比版',
      '焊盘',
      '差异',
      '原开口数',
      '现开口数',
      '旧面积 mm²',
      '新面积 mm²',
      '面积变化 %',
      'ΔX mm',
      'ΔY mm',
      '人工核实原因',
      '已复核',
      '复核备注',
      '对照组关联项',
      '仅起始层 mm²',
      '仅对比层 mm²',
    ],
  ];
  for (const [label, v] of [
    ['本次改版', result.design],
    ['历史制作', result.history],
    ['制作稿 → 新版', result.production],
  ])
    if (v) {
      if (!v.changes.length)
        grid.push([label, ...v.files, '', '未发现开口变化', ...Array(11).fill(''), 0, 0]);
      const id = v === result.design ? 'design' : 'history',
        other = id === 'design' ? 'history' : 'design';
      const pairs = new Map();
      for (const x of v === result.production ? [] : result.links) {
        if (!pairs.has(x[id])) pairs.set(x[id], []);
        pairs.get(x[id]).push(result[other].changes[x[other]].label);
      }
      for (const [i, c] of v.changes.entries()) {
        const refs = pairs.get(i) || [];
        const [a, b] = sides(c, v);
        grid.push([
          label,
          ...v.files,
          c.label,
          c.title,
          c.before_ids.length,
          c.after_ids.length,
          a?.area,
          b?.area,
          c.area_percent,
          ...(c.delta || [null, null]),
          c.manual,
          c.reviewed ? '是' : '否',
          c.note,
          refs.join('、'),
          c.before_only.area,
          c.after_only.area,
        ]);
      }
    }
  function quote(value) {
    let s = String(value ?? '');
    if (typeof value === 'string' && /^\s*[=+\-@\t\r\n]/.test(s)) s = "'" + s;
    return '"' + s.replace(/"/g, '""') + '"';
  }
  return '\uFEFF' + grid.map((row) => row.map(quote).join(',')).join('\r\n') + '\r\n';
}
function download(format) {
  menu(false);
  let body;
  if (format === 'html') {
    const page = template.cloneNode(true);
    page.dataset.app = 'false';
    page.querySelector('#data').textContent = JSON.stringify(result).replace(/</g, '\\u003c');
    body = '<!doctype html>\n' + page.outerHTML;
  } else body = format === 'csv' ? csv() : JSON.stringify(result, null, 2);
  const mime = { html: 'text/html', csv: 'text/csv', json: 'application/json' };
  const a = node('a');
  a.href = URL.createObjectURL(new Blob([body], { type: mime[format] + ';charset=utf-8' }));
  a.download = 'stencil-review.' + format;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}
for (const el of document.querySelectorAll('[data-format]'))
  el.onclick = () => download(el.dataset.format);

let toastTimer;
function toast(text) {
  clearTimeout(toastTimer);
  $('toast').textContent = text;
  $('toast').hidden = false;
  toastTimer = setTimeout(() => ($('toast').hidden = true), 4200);
}
function importError(text = '') {
  $('error').hidden = !text;
  $('error').textContent = text;
}
const uploads = { old: [], new: [], history: [] };
function slot(id, label) {
  const wrap = node('div', undefined, 'slot');
  const info = node('div'),
    names = node('small');
  info.append(node('b', label), names);
  const clear = button('清空', () => set([]), 'quiet');
  wrap.append(info, clear);
  function set(files) {
    if ($('run').disabled) return;
    $('origin').checked = false;
    uploads[id] = files;
    names.textContent = files.length ? files.map((f) => f.name).join(' · ') : '拖入文件，或从本机选择';
    names.title = names.textContent;
    clear.hidden = !files.length;
    importError();
  }
  function picker(folder) {
    const input = node('input');
    input.type = 'file';
    input.multiple = true;
    input.hidden = true;
    input.setAttribute('aria-label', label + (folder ? '目录' : '文件'));
    if (folder) input.setAttribute('webkitdirectory', '');
    else input.accept = '.gtp,.gko,.json,.zip';
    input.onchange = () => {
      let files = Array.from(input.files);
      input.value = '';
      if (!files.length) return;
      if (folder) {
        files = files.filter((f) =>
          /^[^/]+\/(?:[^/]+\.eprj3|(?:pcb|sch)\/.+\.(?:epcb2|esch2|ecfg))$/i.test(f.webkitRelativePath),
        );
        if (!files.some((f) => /\.eprj3$/i.test(f.name))) {
          set([]);
          return importError('请选择直接包含 .eprj3 文件的工程目录。');
        }
      }
      set(files);
    };
    const title = folder ? '选工程目录' : '选文件';
    const action = button(title, () => input.click());
    action.setAttribute('aria-label', label + ' ' + title);
    wrap.append(input, action);
  }
  picker(false);
  picker(true);
  wrap.ondragover = (e) => {
    e.preventDefault();
    wrap.classList.add('drag');
  };
  wrap.ondragleave = () => wrap.classList.remove('drag');
  wrap.ondrop = (e) => {
    e.preventDefault();
    wrap.classList.remove('drag');
    set(Array.from(e.dataTransfer.files));
  };
  $('slots').append(wrap);
  set([]);
}
function encode(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () =>
      resolve({ name: file.webkitRelativePath || file.name, content: reader.result.split(',')[1] });
    reader.onerror = () => reject(new Error('无法读取所选文件，请检查文件权限。'));
    reader.readAsDataURL(file);
  });
}
async function request(body, sampleName) {
  const response = await fetch('/compare', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  const next = await response.json();
  if (!response.ok)
    throw new Error(
      next.error?.replace('可指定 --same-origin', '可勾选上方的同原点确认框') || '复核失败',
    );
  result = next;
  currentSample = sampleName;
  $('sample').value = sampleName;
  switchTo('design');
}
function busy(on) {
  for (const el of document.querySelectorAll('#sources button,#sources input,#sample,#open'))
    el.disabled = on;
  $('run').textContent = on ? '复核中…' : '开始复核';
}
function initLocal() {
  $('status').textContent = '本机运行';
  slot('old', '旧版设计');
  slot('new', '新版设计');
  slot('history', '旧版制作稿（选填）');
  $('open').onclick = () => $('upload').showModal();
  $('upload').oncancel = (e) => {
    if ($('run').disabled) e.preventDefault();
  };
  $('sources').onsubmit = async (e) => {
    e.preventDefault();
    if (!uploads.old.length || !uploads.new.length) return importError('请分别选择旧版和新版。');
    const files = Object.values(uploads).flat();
    if (
      files.some((f) => f.size > 16 * 1024 ** 2) ||
      files.reduce((n, f) => n + f.size, 0) > 45 * 1024 ** 2
    )
      return importError('单个文件上限 16 MiB，总计上限 45 MiB。');
    importError();
    busy(true);
    const started = Date.now();
    const fromEDA = files.some((f) => /\.eprj3$/i.test(f.name));
    function progress() {
      const elapsed = Math.floor((Date.now() - started) / 1000);
      $('waiting').textContent =
        (fromEDA ? '正在通过嘉立创 EDA 读取工程副本并比较开口' : '正在读取文件并比较开口') +
        ' · ' +
        elapsed +
        ' 秒';
    }
    progress();
    $('waiting').hidden = false;
    const timer = setInterval(progress, 1000);
    try {
      const body = { same_origin: $('origin').checked };
      for (const [id, items] of Object.entries(uploads)) body[id] = await Promise.all(items.map(encode));
      await request(body, 'custom');
      $('upload').close();
      toast('复核完成 · 本次改版 ' + result.design.changes.length + ' 项差异');
    } catch (error) {
      importError('本次未生成报告，背景保留上次结果。' + error.message);
    } finally {
      clearInterval(timer);
      $('waiting').hidden = true;
      busy(false);
    }
  };
  $('sample').onchange = async (e) => {
    const name = e.target.value;
    busy(true);
    try {
      await request({ sample: name }, name);
    } catch (error) {
      $('sample').value = currentSample;
      toast('切换失败。' + error.message);
    } finally {
      busy(false);
    }
  };
}
if (local) initLocal();
result = JSON.parse($('data').textContent);
switchTo('design');
new ResizeObserver(resetZoom).observe(canvas);
