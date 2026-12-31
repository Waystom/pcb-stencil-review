function plateModel(group) {
  const all = layerBounds(group);
  const boundary = new Path2D(group.outline || '');
  if (!group.outline) boundary.rect(all[0], -all[3], ...size(all));
  const paths = (items) => items.map((o) => new Path2D(o.path));
  const old = paths(group.before),
    next = paths(group.after);
  const owners = new Map();
  group.changes.forEach((change, i) => {
    change.before_ids.forEach((id) => owners.set(old[id], i));
    change.after_ids.forEach((id) => owners.set(next[id], i));
  });
  return { boundary, all, old, next, owners };
}

// Deterministic brushed finish. It stays off the measurement and export data paths.
function makeGrain() {
  const tile = document.createElement('canvas');
  tile.width = tile.height = 224;
  const g = tile.getContext('2d');
  let seed = 41;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < 7900; i++) {
    g.fillStyle = random() > 0.52 ? '#ffffff09' : '#000b1609';
    const x = random() * tile.width,
      y = random() * tile.height,
      length = random() * 18 + 1;
    g.fillRect(x, y, length, 0.7);
    if (x + length > tile.width) g.fillRect(x - tile.width, y, length, 0.7);
  }
  return tile;
}

function layerPainter(display) {
  const ctx = display.getContext('2d');
  const scratch = document.createElement('canvas');
  const g = scratch.getContext('2d');
  const grain = g.createPattern(makeGrain(), 'repeat');
  const colors = ['#ffc26c', '#7cf8d0'];
  let w, h, ratio;
  function finish(colors, extent) {
    const grad = g.createLinearGradient(-extent * 0.4, -extent * 0.1, extent * 0.4, extent * 0.1);
    colors.forEach((color, i) => grad.addColorStop(i / (colors.length - 1), color));
    return grad;
  }
  function face(matrix, boundary, paths, ids, side, k, wipe) {
    const foil = side === 1 && !wipe;
    const span = Math.min(w, h * 1.5);
    const thickness = wipe ? 0 : foil ? 2 : Math.max(5, Math.min(14, k * 0.66));
    g.resetTransform();
    g.clearRect(0, 0, scratch.width, scratch.height);
    g.setTransform(ratio, 0, 0, ratio, (ratio * w) / 2, (ratio * h) / 2);
    const material = foil
      ? ['#a7bcc6', '#f2f6f8', '#94a4ae', '#687b89', '#abbdc9', '#eef4f5', '#b2c3cd', '#728897']
      : ['#092b2b', '#195046', '#337969', '#0f4f47', '#083936', '#0b4240', '#245657'];
    g.fillStyle = finish(material, span);
    const gold = finish(
      side === 0
        ? ['#d59235', '#ffd588', '#fff0bf', '#e9a744', '#ffdc86', '#ffc657']
        : ['#18ac90', '#8afadc', '#4dd6b2', '#86ebcc', '#43c9ac'],
      span,
    );
    g.save();
    g.transform(...matrix);
    g.fill(boundary, 'evenodd');
    g.strokeStyle = foil ? '#edfaffab' : '#74ccac99';
    g.lineWidth = 1 / k;
    g.stroke(boundary);
    if (foil) {
      // Each opening is cut separately. Nested rings remain islands; overlaps never fill back in.
      g.globalCompositeOperation = 'destination-out';
      for (const p of paths) g.fill(p, 'evenodd');
      g.globalCompositeOperation = 'source-atop';
      g.strokeStyle = '#ebfaffab';
      g.lineWidth = 1.5 / k;
      for (const p of paths) g.stroke(p);
    } else {
      g.fillStyle = gold;
      g.strokeStyle = '#041b23aa';
      for (const p of paths) {
        g.stroke(p);
        g.fill(p, 'evenodd');
      }
    }
    g.restore();
    g.globalCompositeOperation = 'source-atop';
    g.fillStyle = grain;
    g.globalAlpha = foil ? 1 : 0.5;
    g.fillRect(-w / 2, -h / 2, w, h);
    g.globalAlpha = 1;
    g.globalCompositeOperation = 'source-over';
    const image = (z) => ctx.drawImage(scratch, -w / 2, -h / 2 + z, w, h);
    if (thickness) {
      ctx.save();
      ctx.shadowColor = '#000c';
      ctx.shadowBlur = ratio * (foil ? 25 : 16);
      ctx.shadowOffsetY = ratio * (foil ? 15 : 7);
      image(thickness);
      ctx.restore();
      ctx.save();
      ctx.filter = foil ? 'brightness(57%)' : 'brightness(44%)';
      // Fill the edge without repeatedly filtering a full-resolution bitmap.
      image(thickness);
      ctx.restore();
      if (!foil) {
        ctx.save();
        ctx.fillStyle = '#102826';
        for (let z = Math.floor(thickness) - 1; z > 0; z--) {
          ctx.setTransform(ratio, 0, 0, ratio, (ratio * w) / 2, ratio * (h / 2 + z));
          ctx.transform(...matrix);
          ctx.fill(boundary, 'evenodd');
        }
        ctx.restore();
      }
    }
    image(0);
    if (ids.length) {
      ctx.save();
      ctx.transform(...matrix);
      ctx.lineJoin = 'round';
      for (const id of ids) {
        const p = paths[id];
        ctx.strokeStyle = '#081820c4';
        ctx.lineWidth = 3.6 / k;
        ctx.stroke(p);
        ctx.strokeStyle = colors[side];
        ctx.lineWidth = 2 / k;
        ctx.stroke(p);
      }
      ctx.restore();
    }
  }
  // Leaders join corresponding extents only, never inferred copper or physical trajectories.
  function leaders(cam, focus) {
    const { old, next, change } = focus;
    const a = cam.matrix(1),
      b = cam.matrix(-1);
    if (!old || !next || a[5] - b[5] < 45) return;
    function edge(matrix, item, side) {
      const [x, y] = item.center;
      const dx = size(item.bounds)[0] / 2;
      return [
        matrix[0] * (x + side * dx) - matrix[2] * y + matrix[4],
        matrix[1] * (x + side * dx) - matrix[3] * y + matrix[5],
      ];
    }
    ctx.save();
    for (const side of [-1, 1]) {
      const pt = edge(a, old, side),
        end = edge(b, next, side);
      ctx.beginPath();
      ctx.moveTo(...pt);
      ctx.lineTo(...end);
      ctx.setLineDash([3, 4]);
      ctx.strokeStyle = '#08262b99';
      ctx.lineWidth = 2.5;
      ctx.stroke();
      ctx.strokeStyle = '#c2ffefbb';
      ctx.lineWidth = 1;
      ctx.stroke();
    }
    const [x, y] = edge(a, old, 0),
      [xx, yy] = edge(b, next, 0);
    const label = change.label;
    if (label.length <= 14 && Math.abs(yy - y) > 90) {
      ctx.font = '600 12px monospace';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      const width = ctx.measureText(label).width + 18;
      const mx = Math.min((w - width) / 2, Math.max((width - w) / 2, (xx + x) / 2));
      const my = (y + yy) / 2;
      ctx.fillStyle = '#0c2025';
      ctx.beginPath();
      ctx.roundRect(mx - width / 2, my - 11, width, 22, 6);
      ctx.fill();
      ctx.fillStyle = '#aeffe8';
      ctx.fillText(label, mx, my);
    }
    ctx.restore();
  }
  function caption(x, y, text, side, right) {
    ctx.font = '600 12px ' + getComputedStyle(display).fontFamily;
    ctx.textBaseline = 'middle';
    const width = Math.ceil(ctx.measureText(text).width + 32);
    if (right) x -= width;
    ctx.beginPath();
    ctx.roundRect(x, y - 13, width, 26, 6);
    ctx.fillStyle = '#09161bee';
    ctx.fill();
    ctx.fillStyle = colors[side];
    ctx.fillRect(x + 10, y - 4, 3, 8);
    ctx.fillStyle = '#f1f8f8';
    ctx.fillText(text, x + 20, y);
  }
  function pick(model, cam, x, y) {
    g.resetTransform();
    for (const side of [-1, 1]) {
      const pt = layerPoint(cam.matrix(side), x - w / 2, y - h / 2);
      const paths = side === -1 ? model.next : model.old;
      const hit = paths.find((p) => g.isPointInPath(p, ...pt, 'evenodd'));
      if (hit) return model.owners.get(hit);
      // Never select an old aperture obscured by the upper sheet.
      if (g.isPointInPath(model.boundary, ...pt, 'evenodd')) return;
    }
  }
  return (model, focus, names, state) => {
    w = display.clientWidth;
    h = display.clientHeight;
    if (!w || !h) return;
    ratio = Math.min(devicePixelRatio || 1, 2, 2240 / Math.max(w, h));
    const width = Math.round(w * ratio),
      height = Math.round(h * ratio);
    for (const c of [display, scratch]) {
      if (c.width !== width) c.width = width;
      if (c.height !== height) c.height = height;
    }
    ctx.setTransform(ratio, 0, 0, ratio, width / 2, height / 2);
    ctx.clearRect(-w, -h, 2 * w, 2 * h);
    const wipe = state.wipe;
    const close = wipe && state.local && focus.box;
    const box = close || model.all;
    const cam = layerCamera(
      box,
      w * (close ? 0.68 : 0.9),
      h * (close ? 0.68 : 0.91),
      wipe ? 0 : state.yaw,
      wipe ? 0 : state.pitch,
      wipe ? 0 : state.lift,
    );
    const cut = w * (state.split - 0.5);
    for (const side of [0, 1]) {
      ctx.save();
      if (wipe) {
        ctx.beginPath();
        ctx.rect(side ? cut : -w / 2, -h / 2, side ? w / 2 - cut : w / 2 + cut, h);
        ctx.clip();
      }
      face(
        cam.matrix(side ? -1 : 1),
        model.boundary,
        side ? model.next : model.old,
        side ? focus.right : focus.left,
        side,
        cam.k,
        wipe,
      );
      ctx.restore();
    }
    if (!wipe && focus.change) leaders(cam, focus);
    const margin = w > 470 ? 23 : 12;
    caption(-w / 2 + margin, wipe ? 19 - h / 2 : h / 2 - 19, names[0], 0);
    caption(wipe ? w / 2 - margin : -w / 2 + margin, 19 - h / 2, names[1], 1, wipe);
    return wipe ? null : (x, y) => pick(model, cam, x, y);
  };
}

function initInspector() {
  const dialog = $('inspector'),
    surface = $('plates'),
    spot = $('spot');
  const sets = { design: '本次改版', history: '历史制作', production: '制作稿 → 新版' };
  const pose = { yaw: -0.24, pitch: 1.12, lift: 0.53 };
  let state, paint, pick, group, index, focus, model, names, titles, gesture, pending;
  function redraw() {
    if (pending || !dialog.open) return;
    pending = requestAnimationFrame(() => {
      pending = null;
      if (dialog.open && !state.proof) pick = paint(model, focus, names, state);
    });
  }
  function layout() {
    const wipe = state.wipe && !state.proof;
    $('proofStatus').hidden = true;
    $('proofView').hidden = $('saveProof').hidden = !focus.change;
    $('proof').hidden = !state.proof;
    surface.hidden = state.proof;
    press($('proofView'), state.proof);
    press($('curtain'), wipe);
    press($('exploded'), !wipe && !state.proof);
    $('divider').hidden = $('wipe').hidden = !wipe;
    if (state.proof) {
      $('liftControl').hidden = $('layerReset').hidden = true;
      $('labHint').textContent = '同坐标 · 等比例   /   1920 × 1080';
      drawEvidence($('proof'), group, index, titles);
      return;
    }
    $('divider').style.left = state.split * 100 + '%';
    $('wipe').value = state.split * 100;
    $('liftControl').hidden = wipe;
    $('lift').value = state.lift * 100;
    $('layerReset').textContent = wipe ? (state.local ? '查看全板' : '放大当前项') : '复位视角';
    $('layerReset').hidden = wipe && !focus.box;
    $('labHint').textContent = wipe
      ? '拖动分界线查看两侧开口'
      : focus.change
        ? '拖动旋转 · 点选变化开口'
        : '拖动旋转';
    surface.setAttribute(
      'aria-label',
      names.join(' → ') + (wipe ? '，同坐标拉帘对照' : '，锡膏开口分层示意'),
    );
    redraw();
  }
  function detail(i) {
    index = i;
    focus = layerSelection(group, i);
    const { change: c, old, next, box } = focus;
    if (!c) state.proof = false;
    const count = group.changes.length;
    $('ordinal').textContent = c ? '差异 ' + (i + 1) + ' / ' + count : '全板';
    $('prevSpot').disabled = $('nextSpot').disabled = count < 2;
    spot.selectedIndex = Math.max(0, i);
    const cards = $('cutouts');
    cards.replaceChildren();
    cards.hidden = !c;
    $('locate').textContent = c ? '在差集中定位  ↗' : '返回叠图  ↗';
    if (!c) {
      $('layerHeading').textContent = '未发现开口变化';
      $('layerMetric').textContent = group.unchanged + ' 个开口未变';
      $('layerNotice').textContent = '按当前对齐和匹配规则比较。制作稿可能有独立调整。';
    } else {
      const a = c.before_ids.length,
        b = c.after_ids.length;
      $('layerHeading').textContent = a !== b ? a + ' 窗 → ' + b + ' 窗' : c.title;
      const [w, h] = size(box);
      const pad = Math.max(w, h) * 0.09;
      for (const [n, item] of [old, next].entries()) {
        const card = node('div');
        const tag = node('b', titles[n]);
        tag.style.color = n ? 'var(--accent)' : 'var(--amber)';
        const thumb = svg('svg', {
          viewBox: [box[0] - pad, -box[3] - pad, w + 2 * pad, h + 2 * pad].join(' '),
          'aria-hidden': 'true',
        });
        if (item)
          thumb.append(
            svg('path', { d: item.path, fill: tag.style.color, 'fill-rule': 'evenodd' }),
          );
        card.append(tag, thumb, node('span', item ? areaText(item.area) + ' mm²' : '无开口'));
        cards.append(card);
      }
      const moved = c.delta?.some(Boolean);
      $('layerMetric').textContent =
        c.area_percent === null
          ? '新增 ' + areaText(c.area_delta) + ' mm²'
          : c.area_delta === 0
            ? '开口面积不变'
            : c.area_percent === 0
              ? '面积变化小于 0.001%'
              : '开口面积 ' + sign(c.area_percent) + '%';
      $('layerNotice').textContent = c.manual
        ? '归属待核 · ' + c.manual
        : moved
          ? 'ΔX ' + sign(c.delta[0]) + ' mm　ΔY ' + sign(c.delta[1]) + ' mm'
          : '仅' +
            titles[0] +
            ' ' +
            areaText(c.before_only.area) +
            ' mm²　仅' +
            titles[1] +
            ' ' +
            areaText(c.after_only.area) +
            ' mm²';
    }
    layout();
  }
  function loadGroup(id, chosen) {
    $('layerSet').value = id;
    group = result[id];
    pick = null;
    model = plateModel(group);
    const simulated = group.files.some((name) => boards(name).includes('模拟制作稿'));
    titles = [id === 'production' ? '制作稿' : '旧版', id === 'history' ? '制作稿' : '新版'];
    names = [
      titles[0] + ' · ' + group.before.length + ' 窗',
      titles[1] + ' · ' + group.after.length + ' 窗',
    ];
    $('layerFiles').textContent = group.files.map(boards).join('  →  ');
    $('layerFiles').title = group.files.join(' → ');
    $('layerFootnote').textContent =
      (simulated ? '制作稿为模拟数据。' : '') +
      (group.outline ? '' : '无板框，使用示意边界。') +
      '两层均表示顶层锡膏开口。材质与间距仅作示意，复用须经工艺确认。';
    $('labSize').textContent = group.bounds ? pair(size(group.bounds)) + ' mm' : '示意边界';
    const options = document.createDocumentFragment();
    group.changes.forEach((c, i) => options.append(new Option(c.label + '  ·  ' + c.title, i)));
    if (!group.changes.length) options.append(new Option('全部开口', -1));
    spot.replaceChildren(options);
    spot.disabled = !group.changes.length;
    detail(!group.changes.length ? -1 : chosen >= 0 ? chosen : 0);
  }
  function show(id, target) {
    if ($('inspect').disabled || document.querySelector('dialog[open]')) return;
    paint = layerPainter(surface);
    state = { ...pose, split: 0.5, wipe: false, proof: false, local: true };
    $('layerSet').replaceChildren();
    for (const [k, label] of Object.entries(sets)) {
      if (result[k]) $('layerSet').add(new Option(label + ' · ' + result[k].changes.length, k));
    }
    loadGroup(id, target ?? (id === key ? selected : -1));
    dialog.showModal();
    dialog.scrollTop = 0;
    redraw();
  }
  function next(n) {
    const total = group.changes.length;
    if (total > 1) detail((index + n + total) % total);
  }
  $('inspect').onclick = () => show(key);
  $('layerSet').onchange = (e) => loadGroup(e.target.value, -1);
  spot.onchange = () => detail(+spot.value);
  $('prevSpot').onclick = () => next(-1);
  $('nextSpot').onclick = () => next(1);
  $('locate').onclick = () => {
    const id = $('layerSet').value,
      target = index;
    dialog.close();
    if (id !== key) switchTo(id);
    if (target >= 0 && !filtered.includes(target)) {
      $('kind').value = 'all';
      $('query').value = '';
    }
    mode = target >= 0 ? 'diff' : 'both';
    choose(target);
  };
  $('proofView').onclick = () => {
    state.proof = true;
    layout();
  };
  $('saveProof').onclick = () => {
    if (!focus.change) return;
    // Fixed numeric names avoid leaking paths into the download name.
    const filename = 'stencil-' + $('layerSet').value + '-' + (index + 1) + '.png';
    const bitmap = document.createElement('canvas');
    drawEvidence(bitmap, group, index, titles);
    bitmap.toBlob((blob) => {
      if (!blob) {
        $('proofStatus').textContent = '无法生成图片，请重试';
        $('proofStatus').hidden = false;
        return;
      }
      const link = node('a');
      link.href = URL.createObjectURL(blob);
      link.download = filename;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    }, 'image/png');
  };
  $('curtain').onclick = () => {
    state.proof = false;
    state.wipe = true;
    state.split = 0.5;
    state.local = true;
    layout();
  };
  $('exploded').onclick = () => {
    state.proof = false;
    state.wipe = false;
    layout();
  };
  $('layerReset').onclick = () => {
    if (state.wipe) state.local = !state.local;
    else Object.assign(state, pose);
    layout();
  };
  $('lift').oninput = (e) => {
    state.lift = +e.target.value / 100;
    redraw();
  };
  $('wipe').oninput = (e) => {
    state.split = +e.target.value / 100;
    $('divider').style.left = e.target.value + '%';
    redraw();
  };
  surface.onpointerdown = (e) => {
    if (e.button || gesture) return;
    gesture = { id: e.pointerId, x: e.clientX, y: e.clientY, yaw: state.yaw, pitch: state.pitch };
    surface.setPointerCapture(e.pointerId);
  };
  surface.onpointermove = (e) => {
    if (e.pointerId !== gesture?.id) return;
    if (Math.hypot(e.clientX - gesture.x, e.clientY - gesture.y) > 4) gesture.moved = true;
    if (!gesture.moved) return;
    state.yaw = gesture.yaw + (e.clientX - gesture.x) * 0.009;
    state.pitch = Math.max(0.61, Math.min(1.31, gesture.pitch + (e.clientY - gesture.y) * 0.005));
    redraw();
  };
  surface.onpointerup = (e) => {
    if (e.pointerId !== gesture?.id) return;
    if (!gesture.moved && pick) {
      const rect = surface.getBoundingClientRect();
      const i = pick(e.clientX - rect.left, e.clientY - rect.top);
      if (i !== undefined) detail(i);
    }
    gesture = null;
  };
  surface.onlostpointercapture = () => {
    gesture = null;
  };
  dialog.onkeydown = (e) => {
    if (['SELECT', 'INPUT'].includes(e.target.tagName)) return;
    if (['ArrowLeft', 'ArrowRight'].includes(e.key)) {
      e.preventDefault();
      next(e.key === 'ArrowLeft' ? -1 : 1);
    }
  };
  dialog.onclose = () => {
    if (dialog.open) return;
    paint = pick = group = focus = model = gesture = null;
    surface.width = surface.height = 0;
    $('proof').width = $('proof').height = 0;
    $('cutouts').replaceChildren();
    spot.replaceChildren();
  };
  new ResizeObserver(redraw).observe(surface);
  function deepLink() {
    const hash = location.hash;
    const proof = hash === '#proof' || hash.startsWith('#proof=');
    if (!proof && hash !== '#layers' && hash !== '#layers-production') return;
    const id = hash === '#layers-production' ? 'production' : 'design';
    if (!result[id]) return;
    const label = new URLSearchParams(hash.slice(1)).get('proof');
    const changes = result[id].changes;
    const target = label ? changes.findIndex((change) => change.label === label) : 0;
    // A stale reference must not silently show a different aperture.
    if (proof && (!changes.length || target < 0)) return;
    if (dialog.open) {
      state.proof = state.wipe = false;
      loadGroup(id, target);
    } else show(id, target);
    if (proof && dialog.open) $('proofView').click();
  }
  window.addEventListener('hashchange', deepLink);
  deepLink();
}
initInspector();
