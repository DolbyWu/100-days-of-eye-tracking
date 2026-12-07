"use strict";

const canvas = document.querySelector("#view");
const ctx = canvas.getContext("2d");
const picker = document.querySelector("#mode");
const status = document.querySelector("#status");
const instructions = [
  "Hover steadily over a hemisphere to select its screen AOI.",
  "Click or press Space to send a simulated pulse along the mouse neuron.",
  "Look near a branch with the pointer to highlight its full path.",
  "Drag to orbit the reconstructed cell. Use the wheel to zoom.",
  "Drag horizontally as a hand-yaw substitute. Set the hand spread with the slider.",
  "Move horizontally and click or press Space to select an axial MRI slice.",
  "Click a hemisphere to enter mouse-cell scale. Click the cell to return to the human brain.",
  "Use arrow keys to visit the three landmarks and Space to read them."
];
const gaze = { x: .5, y: .5, start: 0, originX: .5, originY: .5, inside: false };
let data, selected = 8, pulse = -Infinity, yaw = .36, zoom = 1, mouse = false, micro = false;
let playerTile = [1, 5], visited = new Set(), notice = "";
const images = [];
const markers = [[2, 2, "MRI reveals structure at a macroscopic scale."],
                 [8, 2, "The optic pathway transmits signals from the retina."],
                 [6, 6, "MICrONS reconstructs mouse visual cortex at cellular scale."]];
const m = () => picker.selectedIndex;
const rotate = ([x, y, z], spread = 0) => {
  const u = x + spread;
  const a = Math.cos(yaw), b = Math.sin(yaw);
  return [canvas.width / 2 + (a * u - b * z) * 602 * zoom,
          canvas.height / 2 - (.94 * y + .22 * (b * u + a * z)) * 602 * zoom];
};
function resetMode() {
  document.querySelector("#instructions").textContent = instructions[m()];
  document.querySelector("#spread-label").hidden = m() !== 4;
  document.querySelector("#blink").hidden = ![1, 5].includes(m());
  zoom = 1;
  notice = "";
  if (data) render(performance.now());
}
function blink() {
  if (m() === 1) pulse = performance.now();
  if (m() === 5) selected = Math.min(16, Math.floor(gaze.x * 17));
}
function pointer(event) {
  const box = canvas.getBoundingClientRect();
  const x = Math.max(0, Math.min(1, (event.clientX - box.left) / box.width));
  const y = Math.max(0, Math.min(1, (event.clientY - box.top) / box.height));
  if (Math.hypot(x - gaze.originX, y - gaze.originY) > .035 || !gaze.inside) {
    gaze.start = performance.now();
    gaze.originX = x;
    gaze.originY = y;
  }
  if (mouse && [3, 4].includes(m())) yaw += (x - gaze.x) * 7;
  gaze.x = x;
  gaze.y = y;
  gaze.inside = true;
}
function text(message, x = 22, y = 34) {
  ctx.fillStyle = "#dce8eb";
  ctx.font = "18px system-ui";
  ctx.fillText(message, x, y);
}
function drawBrain(active) {
  const spread = m() === 4 ? Number(document.querySelector("#spread").value) * .24 : 0;
  data.brain.forEach((cloud, side) => {
    ctx.fillStyle = side === active ? "#97eee2" : "#9eadb1";
    const sign = side === 0 ? -1 : 1;
    cloud.forEach(point => {
      const [x, y] = rotate(point, spread * sign);
      ctx.fillRect(x, y, 2, 2);
    });
  });
}
function drawSkeleton(now) {
  const point = [gaze.x * canvas.width, gaze.y * canvas.height];
  const projected = data.branches.map(branch => branch.map(p => rotate(p)));
  let nearest = -1;
  let distance = 24;
  if (m() === 2 && gaze.inside) projected.forEach((branch, index) => {
    branch.forEach(([x, y]) => {
      const d = Math.hypot(x - point[0], y - point[1]);
      if (d < distance) { nearest = index; distance = d; }
    });
  });
  projected.forEach((branch, index) => {
    ctx.strokeStyle = index === nearest ? "#99f0e5" : "#84959b";
    ctx.lineWidth = index === nearest ? 3 : .8;
    ctx.beginPath();
    branch.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y));
    ctx.stroke();
    if (m() === 1 && now - pulse < 900) {
      const t = Math.max(0, (now - pulse) / 900);
      const [x, y] = branch[Math.min(branch.length - 1, Math.floor(t * branch.length))];
      ctx.fillStyle = "#ecbf72";
      ctx.fillRect(x - 1, y - 1, 4, 4);
    }
  });
  if (nearest >= 0) text("Branch " + nearest);
}
function drawGame() {
  const ox = 122, oy = 82, d = 48;
  ctx.fillStyle = "#2c4637";
  ctx.fillRect(ox, oy, d * 12, d * 8);
  ctx.fillStyle = "#68896b";
  for (let i = 0; i < 96; i++) ctx.fillRect(ox + i % 12 * d + 4, oy + Math.floor(i / 12) * d + 4, d - 8, d - 8);
  markers.forEach(([x, y], i) => {
    ctx.fillStyle = visited.has(i) ? "#aac78d" : "#ddecab";
    ctx.fillRect(ox + x * d + 10, oy + y * d + 10, d - 20, d - 20);
  });
  ctx.fillStyle = "#162a23";
  ctx.fillRect(ox + playerTile[0] * d + 13, oy + playerTile[1] * d + 13, d - 26, d - 26);
  text(visited.size + " / 3 landmarks");
}
function render(now) {
  if (!data) return;
  ctx.fillStyle = "#151d21";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  let label = notice;
  if ([0, 4].includes(m()) || m() === 6 && !micro) {
    const aoi = m() === 0 && gaze.inside && now - gaze.start > 270 && gaze.x > .18 && gaze.x < .82 && gaze.y > .18 && gaze.y < .82
      ? Number(gaze.x >= .5) : -1;
    drawBrain(aoi);
    label = aoi < 0 ? "Human anatomical teaching surfaces" : (aoi === 0 ? "Left" : "Right") + " screen AOI";
  } else if ([1, 2, 3, 6].includes(m())) {
    drawSkeleton(now);
    label = m() === 1 ? "Simulated pulses on a measured mouse reconstruction." : "Mouse visual cortex, MICrONS v661";
  } else if (m() === 5) {
    const img = images[selected];
    if (img.complete && img.naturalWidth) {
      const h = 440, w = img.naturalWidth * h / img.naturalHeight;
      ctx.drawImage(img, (canvas.width - w) / 2, 55, w, h);
    }
    text(data.slices[selected].ras_z_mm + " mm RAS z");
    label = "ICBM152 2009c T1 average · axial voxel " + data.slices[selected].index;
  } else drawGame();
  if (status.textContent !== label) status.textContent = label;
}
function tick(now) { render(now); requestAnimationFrame(tick); }
canvas.addEventListener("pointermove", pointer);
canvas.addEventListener("pointerdown", e => { pointer(e); mouse = true; canvas.setPointerCapture(e.pointerId); });
canvas.addEventListener("pointerup", () => { mouse = false; });
canvas.addEventListener("pointerleave", () => { gaze.inside = false; });
canvas.addEventListener("click", () => { if (m() === 6) micro = !micro; else blink(); });
canvas.addEventListener("wheel", e => {
  if (m() !== 3) return;
  e.preventDefault(); zoom = Math.max(.5, Math.min(3, zoom - e.deltaY * .001));
}, {passive: false});
document.addEventListener("keydown", e => {
  if (e.target.matches("select,input,button")) return;
  if (e.code === "Space") {
    e.preventDefault();
    if (m() === 7) {
      const i = markers.findIndex(([x,y]) => x === playerTile[0] && y === playerTile[1]);
      if (i >= 0) { visited.add(i); notice = markers[i][2]; }
    } else blink();
  }
  const delta = {ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];
  if (m() === 7 && delta) {
    e.preventDefault();
    playerTile = playerTile.map((v,i) => Math.max(0, Math.min(i ? 7 : 11, v + delta[i])));
  }
});
picker.addEventListener("change", resetMode);
document.querySelector("#blink").addEventListener("click", blink);
resetMode();
fetch("data.json").then(r => {
  if (!r.ok) throw new Error("Missing example data. Run serve_demo.py.");
  return r.json();
}).then(value => {
  data = value;
  for (const item of data.slices) { const img = new Image(); img.src = item.file; images.push(img); }
  requestAnimationFrame(tick);
}).catch(error => { status.textContent = error.message; });
