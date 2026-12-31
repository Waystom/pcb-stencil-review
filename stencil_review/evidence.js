// A single report coordinate frame for all three panels. No screenshots or external fonts.
function drawEvidence(canvas, group, index, titles) {
  const { change, old, next, box } = layerSelection(group, index);
  if (!change) return false;
  canvas.width = 1920;
  canvas.height = 1080;
  const g = canvas.getContext('2d');
  const mint = '#72f1c6',
    gold = '#ffbc62',
    light = '#f2faf9',
    dim = '#a2b9c0';
  const font = '"Noto Sans CJK SC","PingFang SC","Microsoft YaHei",sans-serif';
  const text = (s, x, y, px, color, weight = 500, limit = 1780) => {
    g.fillStyle = color;
    g.font = weight + ' ' + px + 'px ' + font;
    let value = String(s);
    if (g.measureText(value).width > limit) {
      let end = Math.min(160, value.length);
      while (end && g.measureText(value.slice(0, end) + '…').width > limit) end--;
      value = value.slice(0, end) + '…';
    }
    g.fillText(value, x, y);
  };
  const rect = (x, y, w, h, color, r = 0) => {
    g.fillStyle = color;
    g.beginPath();
    g.roundRect(x, y, w, h, r);
    g.fill();
  };
  rect(0, 0, 1920, 1080, '#0b171e');
  for (let c = 0; c < 4; c++)
    rect(74 + 24 * (c % 2), 51 + 24 * (c >> 1), 19, 19, c === 0 ? gold : mint, 3);
  text('STENCIL REVIEW', 138, 86, 32, light, 750);
  text('钢网开口复核助手    /    顶层锡膏', 480, 85, 27, dim);
  const simulated = group.files.some((n) => boards(n).includes('模拟制作稿'));
  text(
    simulated ? '模拟制作稿  ·  几何对照' : '同坐标  ·  等比例',
    1500,
    85,
    27,
    simulated ? gold : dim,
    550,
    345,
  );
  rect(72, 127, 1776, 2, '#30444b');
  text(change.label + '   /   ' + change.title, 72, 229, 66, light, 750, 1120);
  const percent = change.area_percent;
  const value =
    percent === null
      ? '+' + areaText(change.area_delta) + ' mm²'
      : change.area_delta === 0
        ? '不变'
        : percent === 0
          ? '变化小于 0.001%'
          : sign(percent) + '%';
  text('开口面积  ' + value, 1220, 221, 42, mint, 700, 625);
  text(group.files.map(boards).join('   →   '), 76, 297, 31, dim, 500, 1768);
  const [bw, bh] = size(box);
  const scale = Math.min(446 / Math.max(bw, 1e-6), 308 / Math.max(bh, 1e-6));
  const paint = (shape, color) => {
    if (!shape?.path) return;
    g.fillStyle = color;
    g.fill(new Path2D(shape.path), 'evenodd');
  };
  for (let i = 0; i < 3; i++) {
    const l = 72 + i * 600;
    const item = [old, next][i];
    const color = [gold, mint, light][i];
    rect(l, 345, 576, 530, '#172a33', 22);
    text(
      i === 2
        ? '差集'
        : titles[i] + '   /   ' + [change.before_ids, change.after_ids][i].length + ' 窗',
      l + 35,
      407,
      33,
      color,
      650,
    );
    rect(l + 20, 434, 536, 350, '#0c1d24', 10);
    g.save();
    g.beginPath();
    g.rect(l + 20, 434, 536, 350);
    g.clip();
    for (let a = 0; a < 14; a++) rect(l + 28 + a * 40, 434, 1, 350, '#21353b');
    for (let a = 0; a < 9; a++) rect(l + 20, 449 + a * 40, 536, 1, '#21353b');
    g.translate(l + 288, 609);
    g.scale(scale, scale);
    g.translate(-(box[0] + box[2]) / 2, (box[1] + box[3]) / 2);
    if (i === 2) {
      paint(old, '#364f58');
      paint(next, '#364f58');
      paint(change.before_only, gold);
      paint(change.after_only, mint);
    } else paint(item, color);
    g.restore();
    if (i !== 2) {
      text(item ? areaText(item.area) + ' mm²' : '无开口', l + 35, 843, 32, light, 650);
    } else {
      text(
        '仅' + titles[0] + ' ' + areaText(change.before_only.area),
        l + 32,
        840,
        25,
        gold,
        550,
        228,
      );
      text(
        '仅' + titles[1] + ' ' + areaText(change.after_only.area) + ' mm²',
        l + 276,
        840,
        25,
        mint,
        550,
        278,
      );
    }
  }
  const delta = change.delta
    ? 'ΔX  ' + sign(change.delta[0]) + ' mm      ΔY  ' + sign(change.delta[1]) + ' mm'
    : '单侧开口';
  text(
    change.manual ? '归属待核  ·  ' + change.manual : delta,
    76,
    956,
    30,
    change.manual ? gold : light,
    550,
    1090,
  );
  text('对齐依据  /  ' + group.basis, 1192, 956, 28, dim, 500, 646);
  text('差集按对侧整层扣除。仅供几何复核，钢网复用须由工艺人员确认。', 76, 1020, 26, dim);
  return true;
}
