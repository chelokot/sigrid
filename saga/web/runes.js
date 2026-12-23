import * as THREE from "three";

const WIDE = 1024, TALL = 2048;
const STAVES = {
  f: [[[-0.2, 0], [-0.2, 1]], [[-0.2, 0.5], [0.3, 0.95]], [[-0.2, 0.22], [0.32, 0.68]]], u: [[[-0.25, 0], [-0.25, 1], [0.28, 0.66], [0.28, 0]]], þ: [[[-0.18, 0], [-0.18, 1]], [[-0.18, 0.8], [0.28, 0.54], [-0.18, 0.28]]],
  r: [[[-0.22, 0], [-0.22, 1], [0.26, 0.78], [-0.22, 0.50], [0.30, 0]]], k: [[[-0.18, 0], [-0.18, 1]], [[-0.18, 0.42], [0.28, 0.88]]], n: [[[0, 0], [0, 1]], [[-0.30, 0.64], [0.30, 0.36]]],
  i: [[[0, 0], [0, 1]]], a: [[[0, 0], [0, 1]], [[-0.30, 0.36], [0.30, 0.64]]], s: [[[-0.24, 1], [-0.24, 0.42], [0.24, 0.62], [0.24, 0]]], t: [[[0, 0], [0, 1]], [[-0.30, 0.70], [0, 1], [0.30, 0.70]]],
  l: [[[-0.10, 0], [-0.10, 1], [0.26, 0.68]]], R: [[[0, 0], [0, 1]], [[-0.30, 0], [0, 0.44], [0.30, 0]]], "·": [[[-0.10, 0.40], [0.10, 0.60]], [[-0.10, 0.60], [0.10, 0.40]]],
};
const INSCRIPTION = "sikriþ·lit·raisa·stain·þina·aftiR·faþur·sin·";

const curve = (points, closed = false) => new THREE.CatmullRomCurve3(points.map(([x, y]) => new THREE.Vector3(x * WIDE, y * TALL, 0)), closed, "centripetal");

function ribbon(ctx, points, width) {
  const trace = () => { ctx.beginPath(); points.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y))); ctx.stroke(); };
  ctx.lineCap = "butt"; ctx.lineJoin = "round";
  for (const [ink, size] of [["#fff", width + 26], ["#000", width + 8], ["#fff", width - 18]]) { ctx.strokeStyle = ink; ctx.lineWidth = size; trace(); }
}

function knot(ctx, points, width) {
  const n = points.length, crossings = [];
  for (let i = 0; i < n; i += 1) for (let j = i + 12; j < n; j++) {
    if (n - j + i < 12) continue;
    const [a, b, c, d] = [points[i], points[(i + 1) % n], points[j], points[(j + 1) % n]], side = (p, q, r) => (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x);
    if (side(a, b, c) * side(a, b, d) < 0 && side(c, d, a) * side(c, d, b) < 0) crossings.push(i, j);
  }
  ribbon(ctx, [...points, points[0], points[1]], width);
  crossings.sort((a, b) => a - b).forEach((at, k) => { if (k % 2) ribbon(ctx, Array.from({ length: 17 }, (_, i) => points[(at + i - 8 + n) % n]), width); });
}

export function carving() {
  const canvas = Object.assign(document.createElement("canvas"), { width: WIDE, height: TALL }), ctx = canvas.getContext("2d");
  ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, WIDE, TALL);
  const loop = (n, at) => Array.from({ length: n }, (_, i) => { const [x, y] = at((i / n) * Math.PI * 2); return new THREE.Vector3(x * WIDE, y * TALL, 0); });
  knot(ctx, loop(420, (t) => [0.5 + 0.215 * Math.sin(2 * t), 0.565 + 0.205 * Math.sin(3 * t + Math.PI / 2)]), 40);
  knot(ctx, loop(300, (t) => [0.5 + 0.13 * Math.cos(t) + 0.045 * Math.cos(5 * t), 0.262 + 0.065 * Math.sin(t) - 0.0225 * Math.sin(5 * t)]), 30);
  const body = curve([[0.60, 0.835], [0.42, 0.855], [0.22, 0.850], [0.135, 0.77], [0.130, 0.60], [0.140, 0.40], [0.185, 0.24], [0.30, 0.135], [0.50, 0.095], [0.70, 0.135], [0.815, 0.24], [0.860, 0.40], [0.870, 0.60], [0.865, 0.77], [0.78, 0.885], [0.58, 0.925], [0.36, 0.925]]);
  ribbon(ctx, body.getSpacedPoints(400), 116);
  ctx.strokeStyle = "#000"; ctx.lineCap = "round"; ctx.lineWidth = 11;
  const long = body.getLength(), letters = [...INSCRIPTION], pitch = (long - 330) / letters.length;
  letters.forEach((letter, i) => {
    const u = (150 + (i + 0.5) * pitch) / long, at = body.getPointAt(u), along = body.getTangentAt(u);
    for (const stroke of STAVES[letter]) { ctx.beginPath(); stroke.forEach(([x, y], k) => { const s = x * 66, h = (0.5 - y) * 92, X = at.x + along.x * s - along.y * h, Y = at.y + along.y * s + along.x * h; if (k) ctx.lineTo(X, Y); else ctx.moveTo(X, Y); }); ctx.stroke(); }
  });
  const head = (u, flip) => {
    const p = body.getPointAt(u), t = body.getTangentAt(u).multiplyScalar(flip);
    ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(Math.atan2(t.y, t.x)); ctx.scale(1, flip);
    ctx.beginPath(); ctx.moveTo(-40, -62); ctx.bezierCurveTo(30, -96, 96, -66, 150, -34); ctx.bezierCurveTo(178, -14, 172, 14, 146, 16); ctx.lineTo(74, 20); ctx.bezierCurveTo(110, 34, 118, 52, 96, 62); ctx.bezierCurveTo(48, 78, 0, 74, -40, 62); ctx.closePath();
    ctx.fillStyle = "#fff"; ctx.fill(); ctx.lineWidth = 13; ctx.stroke();
    ctx.beginPath(); ctx.ellipse(46, -26, 22, 13, 0.25, 0, 7); ctx.stroke(); ctx.beginPath(); ctx.arc(48, -25, 4, 0, 7); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(6, -70); ctx.bezierCurveTo(-30, -120, -84, -118, -112, -92); ctx.stroke(); ctx.restore();
  };
  head(0, -1); head(1, 1);
  const soft = Object.assign(document.createElement("canvas"), { width: WIDE, height: TALL }), out = soft.getContext("2d");
  out.filter = "blur(2.2px)"; out.drawImage(canvas, 0, 0);
  const texture = new THREE.CanvasTexture(soft);
  texture.anisotropy = 8;
  return texture;
}
