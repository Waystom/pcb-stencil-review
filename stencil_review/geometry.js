'use strict';
// Shared by the workbench and the layer inspector. All distances are in mm.
const size = (bounds) => [bounds[2] - bounds[0], bounds[3] - bounds[1]];
const sides = (c, v) => [c.old_group || v.before[c.before], c.new_group || v.after[c.after]];
function boundsOf(items) {
  const box = [Infinity, Infinity, -Infinity, -Infinity];
  for (const o of items)
    if (o) {
      const b = o.bounds;
      for (let i = 0; i < 4; i++) box[i] = (i < 2 ? Math.min : Math.max)(box[i], b[i]);
    }
  return box;
}

// Report paths already use (x, -y). Both faces share a single orthographic camera.
function layerCamera(bounds, w, h, yaw, pitch, gap) {
  const [width, height] = size(bounds);
  const cx = (bounds[0] + bounds[2]) / 2;
  const cy = -(bounds[1] + bounds[3]) / 2;
  const u = Math.cos(yaw),
    v = Math.sin(yaw);
  const span = Math.abs(u) * width + Math.abs(v) * height;
  const depth = Math.abs(v) * width + Math.abs(u) * height;
  const rise = gap * Math.sin(pitch) * depth * 1.25;
  const k = Math.min(w / Math.max(span, 1e-6), h / Math.max(depth * Math.cos(pitch) + rise, 1e-6));
  const a = k * u,
    c = -k * v,
    b = -c * Math.cos(pitch),
    d = a * Math.cos(pitch);
  const matrix = (side) => [
    a,
    b,
    c,
    d,
    -(a * cx + c * cy),
    -(b * cx + d * cy) + (side * k * rise) / 2,
  ];
  return { k, matrix };
}

// Invert the projection into report path coordinates (millimetres, Y negated).
function layerPoint([a, b, c, d, e, f], x, y) {
  const det = a * d - b * c;
  return [(d * (x - e) - c * (y - f)) / det, (a * (y - f) - b * (x - e)) / det];
}

function layerSelection(group, i) {
  const change = group.changes[i];
  const [old, next] = change ? sides(change, group) : [];
  const box = change ? boundsOf([old, next]) : null;
  return {
    change,
    box,
    old,
    next,
    left: change ? change.before_ids : [],
    right: change ? change.after_ids : [],
  };
}

function layerBounds(group) {
  const all = boundsOf([...group.before, ...group.after, ...(group.bounds ? [group] : [])]);
  const [width, height] = size(all);
  const edge = Math.max(width, height) * 0.06;
  if (!group.outline) return [all[0] - edge, all[1] - edge, all[2] + edge, all[3] + edge];
  return all;
}
