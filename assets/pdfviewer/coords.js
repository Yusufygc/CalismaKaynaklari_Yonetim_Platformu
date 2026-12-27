// PDF.js sayfa koordinat donusumu: kanonik (0 derece) uzay <-> dondurulmus gorunum uzayi.

export function normalizeRotation(deg) {
  const n = Math.round(Number(deg) || 0) % 360;
  return (n + 360) % 360;
}

export function viewDimensions(baseW, baseH, rot = 0) {
  const r = normalizeRotation(rot);
  return r === 90 || r === 270 ? { w: baseH, h: baseW } : { w: baseW, h: baseH };
}

export function toViewPoint(x, y, baseW, baseH, rot = 0) {
  const r = normalizeRotation(rot);
  if (r === 90) return [baseH - y, x];
  if (r === 180) return [baseW - x, baseH - y];
  if (r === 270) return [y, baseW - x];
  return [x, y];
}

export function toBasePoint(vx, vy, baseW, baseH, rot = 0) {
  const r = normalizeRotation(rot);
  if (r === 90) return [vy, baseH - vx];
  if (r === 180) return [baseW - vx, baseH - vy];
  if (r === 270) return [baseW - vy, vx];
  return [vx, vy];
}

export function transformPolygon(poly, baseW, baseH, rot = 0, inverse = false) {
  const fn = inverse ? toBasePoint : toViewPoint;
  return (poly || []).map((p) => fn(p[0], p[1], baseW, baseH, rot));
}
