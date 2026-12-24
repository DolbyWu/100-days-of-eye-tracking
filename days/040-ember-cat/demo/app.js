import { tick, cameraOff, measure } from "./dashboard.js";
import { createRenderer } from "./gpu.js?v=3";
import { drawBones } from "./bones.js";
const $ = (id) => document.getElementById(id),
  scene = $("scene"),
  bones = $("bones"),
  ctx = bones.getContext("2d");
const clamp = (x, l = 0, h = 1) => Math.max(l, Math.min(h, x)),
  modes = [
    "Natural",
    "Alpha",
    "Depth",
    "Normals",
    "Points",
    "Motion",
    "Contour",
  ];
let angle = -2.29,
  pitch = 0,
  dist = 1.045,
  playing = true,
  time = 0,
  look = 0,
  amount = 0,
  goal = 0,
  palm = [0, 0],
  aim = [0, 0],
  scan = [0, 0, 0.16, 0],
  hover = false,
  xray = true,
  camera = null;
let toastTimer;
function toast(text) {
  $("toast").textContent = text;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").hidden = true), 4700);
}
function sphere(canvas, j) {
  const c = canvas.getContext("2d");
  let seed = 71;
  const rand = () =>
    (seed = (Math.imul(1664525, seed) + 1013904223) >>> 0) / 4294967296;
  for (let i = 0; i < 1700; i++) {
    const a = rand() * Math.PI * 2,
      d = Math.sqrt(rand()),
      x = d * Math.cos(a),
      y = d * Math.sin(a),
      z = Math.sqrt(1 - d * d);
    const light = clamp(0.35 + 0.75 * z - 0.3 * x - 0.45 * y);
    c.fillStyle = [
      "#ffb76b",
      "#ebedf4",
      y < 0 ? "#65b2ee" : "#87efe3",
      `hsl(${250 + 80 * x + 60 * y},90%,72%)`,
      "#ffc88c",
      y < 0.2 ? "#ff7767" : "#bb549f",
      "#88fadd",
      "#ffb05c",
    ][j];
    c.globalAlpha =
      light *
      (j === 4 ? 0.45 : j === 6 ? (Math.sin(30 * z) > 0 ? 0.85 : 0.09) : 0.85);
    const r = j === 7 ? d * (34 + 9 * Math.sin(3 * a + d * 4)) : d * 38;
    c.fillRect(
      44 + r * Math.cos(a),
      44 + r * Math.sin(a),
      j === 7 ? 2 : 2.8,
      j === 7 ? 2 : 2.8,
    );
  }
}
sphere($("emblem"), 7);
function mode(n) {
  look = (n + 7) % 7;
  [...$("modes").querySelectorAll("button")].forEach((b, i) =>
    b.setAttribute("aria-pressed", i === look),
  );
}
modes.forEach((name, j) => {
  const b = document.createElement("button");
  b.innerHTML = '<canvas width="90" height="90"></canvas>' + name;
  sphere(b.firstChild, j);
  b.onclick = () => mode(j);
  $("modes").append(b);
});
mode(0);
const paint = (el) =>
  el.style.setProperty(
    "--pct",
    (100 * (el.value - el.min)) / (el.max - el.min) + "%",
  );
for (const el of document.querySelectorAll("input")) {
  paint(el);
  el.addEventListener("input", () => paint(el));
}
function lift(n) {
  goal = clamp(n);
  $("lift").value = goal * 100;
  $("amount").textContent = Math.round(goal * 100) + "%";
  paint($("lift"));
}
function play(on) {
  playing = on;
  $("play").setAttribute(
    "aria-label",
    on ? "Pause animation" : "Play animation",
  );
  $("play").querySelector("use").setAttribute("href", on ? "#stop" : "#start");
}
function reset() {
  angle = -2.29;
  pitch = 0;
  dist = 1.045;
  time = 0;
  mode(0);
  lift(0);
  play(true);
  palm = [0, 0];
  aim = [0, 0];
  hover = false;
  camera?.reset();
}
$("play").onclick = () => play(!playing);
$("time").oninput = (e) => {
  play(false);
  time = +e.target.value;
};
$("lift").oninput = (e) => lift(e.target.value / 100);
$("restore").onclick = reset;
$("xray").onclick = () => {
  $("xray").setAttribute("aria-pressed", (xray = !xray));
};
$("how").onclick = () => $("help").showModal();
document.querySelector(".close").onclick = () => $("help").close();
$("full").onclick = () =>
  document.fullscreenElement
    ? document.exitFullscreen()
    : document.documentElement.requestFullscreen();
if (!document.fullscreenEnabled) $("full").hidden = true;
document.addEventListener("keydown", (e) => {
  if ($("help").open || !$("cal").hidden || e.target.matches("input,button"))
    return;
  if (e.code === "Space") {
    e.preventDefault();
    play(!playing);
  }
  if (e.code === "KeyR") reset();
  if (/^[1-7]$/.test(e.key)) mode(+e.key - 1);
});
const pointers = new Map();
let pinch = 0;
const coords = (x, y) => {
  let r = scene.getBoundingClientRect();
  return [(x - r.left - r.width / 2) / r.height, 0.5 - (y - r.top) / r.height];
};
function orbit(dx, dy) {
  let gain = $("gain").value / 100;
  angle -= dx * 6.28 * gain;
  pitch = clamp(pitch - dy * 3.4 * gain, -1.39, 1.39);
}
function move(e) {
  const old = pointers.get(e.pointerId);
  if (old) {
    pointers.set(e.pointerId, e);
    if (pointers.size === 2) {
      const [a, b] = [...pointers.values()],
        gap = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
      if (pinch && gap > 1) dist = clamp((dist * pinch) / gap, 0.52, 1.6);
      pinch = gap;
    } else
      orbit(
        (e.clientX - old.clientX) / scene.clientWidth,
        (e.clientY - old.clientY) / scene.clientHeight,
      );
  }
  if (!camera?.gaze) {
    aim = coords(e.clientX, e.clientY);
    hover = true;
  }
  if (!camera?.left && goal > 0) palm = coords(e.clientX, e.clientY);
}
scene.onpointerdown = (e) => {
  scene.setPointerCapture(e.pointerId);
  pointers.set(e.pointerId, e);
  move(e);
};
scene.onpointermove = move;
scene.onpointerup = scene.onpointercancel = (e) => {
  pointers.delete(e.pointerId);
  pinch = 0;
  if (e.pointerType === "touch" && !camera?.gaze) hover = false;
};
scene.onpointerleave = () => {
  if (!camera?.gaze) hover = false;
};
scene.onwheel = (e) => {
  e.preventDefault();
  dist = clamp(dist * Math.exp(e.deltaY * 0.001), 0.52, 1.6);
};
$("cam").onclick = async () => {
  if (camera) {
    if (camera.left) lift(0);
    camera.stop();
    cameraOff();
    camera = null;
    hover = false;
    $("cam").querySelector("span").textContent = "Enable camera";
    return;
  }
  $("cam").disabled = true;
  $("cam").querySelector("span").textContent = "Starting…";
  try {
    const { start } = await import("./vision.js?v=3");
    camera = await start({
      measure,
      $,
      toast,
      lift,
      orbit,
      step: (n) => mode(look + n),
      gaze: (x, y) => {
        hover = x != null;
        if (hover) aim = coords(x * innerWidth, y * innerHeight);
      },
      hand: (x, y) => {
        palm = [((x - 0.5) * scene.clientWidth) / scene.clientHeight, 0.5 - y];
      },
      stop: () => $("cam").click(),
    });
    $("cam").querySelector("span").textContent = "Stop camera";
  } catch (e) {
    console.error(e);
    toast("Camera unavailable. Check permission and network, then retry.");
    $("cam").querySelector("span").textContent = "Enable camera";
  } finally {
    $("cam").disabled = false;
  }
};
window.addEventListener("pagehide", () => {
  if (camera) $("cam").click();
});
if (matchMedia("(pointer:coarse)").matches)
  $("hint").textContent =
    "Drag to orbit   ·   Pinch to zoom   ·   Touch to scan";
let previous = performance.now(),
  draw;
function frame(now) {
  let dt = clamp((now - previous) / 1000, 0, 0.08);
  previous = now;
  if (playing) time = (time + dt) % 5;
  $("seconds").textContent = time.toFixed(2);
  $("time").value = time;
  paint($("time"));
  const sw = scene.clientWidth,
    sh = scene.clientHeight;
  if (!sw || !sh) {
    requestAnimationFrame(frame);
    return;
  }
  const res = Math.min(devicePixelRatio, 1600 / sw, 1050 / sh);
  const w = Math.round(sw * res),
    h = Math.round(sh * res);
  if (scene.width !== w || scene.height !== h) {
    scene.width = bones.width = w;
    scene.height = bones.height = h;
  }
  const focal = Math.min(1.62, (1.43 * w) / h),
    compact = matchMedia("(max-width:850px),(max-height:570px)").matches;
  const viewFocal = compact ? Math.min(1.22, focal) : focal;
  const c = Math.cos(angle),
    s = Math.sin(angle),
    cp = Math.cos(pitch),
    sp = Math.sin(pitch);
  const side = [-c, 0, s],
    up = [s * sp, cp, c * sp],
    fwd = [s * cp, -sp, c * cp];
  const offset = side.map(
    (v, i) =>
      ((v * clamp(palm[0], -0.46, 0.46) +
        up[i] * clamp(palm[1], -0.195, 0.195)) *
        dist) /
      viewFocal,
  );
  amount += clamp(goal - amount, -1.5 * dt, 1.05 * dt);
  scan[2] = $("radius").value * 0.01 * (compact ? 0.82 : 1);
  for (let i = 0; i < 2; i++)
    scan[i] +=
      (aim[i] - scan[i]) * (scan[3] < 0.01 ? 1 : 1 - Math.exp(-dt * 33));
  scan[3] += clamp(
    (hover && xray && !pointers.size && $("cal").hidden ? 1 : 0) - scan[3],
    -dt * 6,
    dt * 10,
  );
  draw([
    ...side,
    dist,
    ...up,
    time,
    ...fwd,
    now * 0.001,
    w,
    h,
    viewFocal,
    look,
    ...scan,
    ...offset,
    amount,
  ]);
  tick();
  drawBones(ctx, time, { side, up, fwd, dist, focal: viewFocal }, scan);
  requestAnimationFrame(frame);
}
try {
  draw = await createRenderer(scene, (p) => {
    if (p < 0) {
      toast("WebGPU connection lost. Reload to restart.");
      return;
    }
    $("load").querySelector("span").textContent = Math.round(p * 100) + "%";
  });
  $("load").hidden = true;
  document.body.classList.add("loaded");
  previous = performance.now();
  requestAnimationFrame(frame);
} catch (e) {
  console.error(e);
  $("load").textContent = e.message;
  $("scene").style.background =
    "url(../media/Finger-preview.jpg) center / contain no-repeat";
  $("load").style.top = "12%";
  $("cam").disabled = true;
}
