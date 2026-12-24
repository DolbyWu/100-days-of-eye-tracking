// Stylized landmark rig in capture coordinates, synchronized with the five-second clip.
const { sin, cos, PI } = Math,
  dot = (a, b) => a.reduce((s, x, i) => s + x * b[i], 0);
const add = (a, b, k = 1) => a.map((x, i) => x + k * b[i]),
  lerp = (a, b, k) => add(a, add(b, a, -1), k);
const norm = (a) => a.map((x) => x / Math.hypot(...a)),
  cross = ([x, y, z], [a, b, c]) => [
    y * c - z * b,
    z * a - x * c,
    x * b - y * a,
  ];
function rig(t, line) {
  const S = (a, b) => {
    let u = Math.max(0, Math.min(1, (t - a) / (b - a)));
    return u * u * (3 - 2 * u);
  };
  const rise = S(2.46, 2.98),
    turn = S(2.4, 3.02);
  const head = [
    -0.31 -
      0.056 * S(0, 1) +
      0.035 * S(1.8, 2.35) +
      0.127 * rise +
      0.008 * S(3, 4),
    0.156 + 0.026 * S(0, 1) - 0.012 * S(1, 2) + 0.289 * rise + 0.021 * S(3, 4),
    -0.058 - 0.034 * S(0, 1) + 0.251 * turn,
  ];
  const f = norm([
      -0.52 + 0.26 * rise,
      -0.85 + 0.72 * rise,
      0.08 + 0.85 * turn,
    ]),
    r = norm(cross([0, 1, 0], f)),
    up = cross(f, r);
  const H = (a, b, c = 0) => add(add(add(head, f, a), up, b), r, c);
  line(H(-0.04, 0.012), H(0.016, 0.012), 0.056);
  line(H(0.012, 0), H(0.08, -0.014), 0.029);
  const shoulder = [-0.085, 0.418 + 0.025 * rise, -0.075],
    hip = [0.222, 0.313, -0.027];
  const arc = (a, b, n, arch, size) => {
    let prev = a;
    for (let j = 1; j <= n; j++) {
      let p = add(lerp(a, b, j / n), [0, arch * sin((PI * j) / n), 0]);
      line(prev, p, size * 0.82);
      line(p, add(p, [0, size * 1.5, 0]), size * 0.58);
      prev = p;
    }
  };
  arc(H(-0.035, 0), shoulder, 10, 0.019, 0.018);
  arc(shoulder, hip, 17, 0.062, 0.017);
  let last = hip;
  for (let j = 1; j <= 23; j++) {
    let u = j / 23,
      p = [
        0.222 + 0.232 * u,
        0.047 + 0.266 * (1 - u) ** 4,
        -0.027 + 0.35 * u * u,
      ];
    line(last, p, 0.014 - 0.007 * u);
    last = p;
  }
  for (const s of [-1, 1]) {
    line(H(-0.02, -0.02, s * 0.038), H(0.068, -0.041, s * 0.016), 0.009);
    const eye = (a) =>
      H(
        0.04 + 0.023 * cos(a),
        0.009 + 0.024 * sin(a),
        s * (0.041 - 0.008 * cos(a)),
      );
    for (let j = 0; j < 14; j++)
      line(eye(j * 0.449), eye((j + 1) * 0.449), 0.006);
    for (let i = 0; i < 12; i++) {
      let u = i / 11,
        k = 0.025 + 0.55 * u,
        size = 0.65 + 0.35 * sin(u * 2.9);
      let root = add(lerp(shoulder, hip, k), [0, 0.062 * sin(k * PI), 0]);
      const rib = (a) =>
        add(root, [
          0.04 * sin(a),
          -0.112 * size * (1 - cos(a)),
          s * 0.099 * size * sin(a),
        ]);
      for (let j = 0; j < 11; j++)
        line(rib(j * 0.249), rib((j + 1) * 0.249), 0.0047);
    }
    const sh = add(shoulder, [-0.042, -0.108, 0.08 * s]),
      el = [-0.052, 0.202, -0.082 + s * 0.074],
      w = [-0.153, 0.053, -0.08 + s * 0.074];
    line(sh, add(shoulder, [0.046, 0.003, s * 0.064]), 0.025);
    line(sh, el, 0.012);
    line(el, w, 0.01);
    const h = add(hip, [0, 0, s * 0.083]),
      k = add(h, [-0.142, -0.122, 0]),
      ank = add(h, [0.023, -0.189, 0]),
      paw = add(h, [-0.068, -0.266, 0]);
    line(hip, h, 0.034);
    line(h, k, 0.017);
    line(k, ank, 0.013);
    line(ank, paw, 0.011);
    for (const foot of [w, paw])
      for (let j = -1; j <= 1; j++)
        line(foot, add(foot, [-0.052, -0.021, j * 0.015]), 0.006);
  }
}
export function drawBones(ctx, t, view, scan) {
  const { width: w, height: h } = ctx.canvas;
  ctx.clearRect(0, 0, w, h);
  const [sx, sy, r, power] = scan;
  if (power < 0.01) return;
  const { side, up, fwd, dist, focal } = view;
  function proj([x, y, z]) {
    const a = [
      0.51 * (-0.752 * x + 0.659 * z),
      0.51 * (y - 0.258),
      0.51 * (0.659 * x + 0.752 * z),
    ];
    const k = focal / (dist + dot(a, fwd));
    return [dot(a, side) * k, dot(a, up) * k, k];
  }
  let seed = 0;
  ctx.save();
  ctx.globalCompositeOperation = "lighter";
  ctx.fillStyle = "#198aff";
  function segment(from, to, radius) {
    seed += 197;
    const [x, y, k] = proj(from),
      [X, Y] = proj(to),
      dx = X - x,
      dy = Y - y;
    const size = radius * 0.51 * k,
      L = Math.hypot(dx, dy);
    if (Math.hypot(sx - x, sy - y) > r + L + size) return;
    const count = Math.min(
      2200,
      Math.max(12, Math.ceil(410000 * size * (size + L))),
    );
    const dotSize = Math.max(0.85, h / 690);
    let s = seed;
    const rand = () =>
      (s = (Math.imul(1664525, s) + 1013904223) >>> 0) / 4294967296;
    for (let i = 0; i < count; i++) {
      const v = rand(),
        a = rand() * 6.283,
        rad = size * Math.sqrt(rand()) * (0.4 + 0.6 * sin(v * PI));
      const px = x + dx * v + cos(a) * rad,
        py = y + dy * v + sin(a) * rad;
      const q = ((px - sx) ** 2 + (py - sy) ** 2) / (r * r);
      if (q >= 1) continue;
      ctx.globalAlpha = power * Math.min(0.66, 1 - q);
      ctx.fillRect(w * 0.5 + px * h, h * (0.5 - py), dotSize, dotSize);
    }
  }
  rig(t, segment);
  ctx.restore();
}
