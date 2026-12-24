const panel = document.getElementById("metrics"),
  toggle = document.getElementById("perf");
const rows = [
  "Eye · face + iris",
  "Hand landmarks",
  "GPU · splats",
  "Frame rate",
].map((label, i) => {
  const row = document.createElement("div");
  row.style.color = ["#80d8ff", "#ceb0ff", "#ffaf69", "#85e7bf"][i];
  row.innerHTML = `<span>${label}</span><strong>—</strong><small>${i === 3 ? "fps" : "ms"}</small><svg viewBox="0 0 200 24" preserveAspectRatio="none" aria-hidden="true"><path/></svg>`;
  panel.append(row);
  return {
    value: row.querySelector("strong"),
    path: row.querySelector("path"),
    history: [],
  };
});
const note = document.createElement("p");
panel.append(note);
let timer,
  frames,
  last,
  totals,
  gpu = true;
function clear() {
  frames = 0;
  last = performance.now();
  totals = rows.map(() => [0, 0]);
}
export function measure(i, ms) {
  if (panel.hidden || !Number.isFinite(ms) || ms < 0) return;
  totals[i][0] += ms;
  totals[i][1]++;
}
export function gpuUnavailable() {
  gpu = false;
}
export function tick() {
  if (!panel.hidden) frames++;
}
export function cameraOff() {
  if (panel.hidden) return;
  for (const i of [0, 1]) {
    totals[i] = [0, 0];
    rows[i].value.textContent = "—";
  }
}
function update() {
  const elapsed = performance.now() - last;
  rows.forEach(({ value, path, history }, i) => {
    const [sum, count] = totals[i];
    const v = i === 3 ? (1000 * frames) / elapsed : count ? sum / count : null;
    value.textContent =
      v === null ? (i === 2 && !gpu ? "N/A" : "—") : v.toFixed(i === 3 ? 0 : 1);
    history.push(v);
    if (history.length > 40) history.shift();
    const max = Math.max(i === 3 ? 60 : 16.67, ...history);
    let d = "";
    history.forEach((n, j) => {
      if (n !== null)
        d +=
          (history[j - 1] == null ? "M" : "L") +
          ((40 - history.length + j) * 200) / 39 +
          " " +
          (23 - (22 * n) / max) +
          " ";
    });
    path.setAttribute("d", d);
  });
  note.textContent =
    "250 ms averages · 10 s history · auto scale" +
    (!totals[0][1] ? " · Enable camera for AI" : "") +
    (!gpu ? " · GPU timestamps unavailable" : "");
  clear();
}
toggle.onclick = () => {
  panel.hidden = !panel.hidden;
  toggle.setAttribute("aria-expanded", String(!panel.hidden));
  clearInterval(timer);
  if (!panel.hidden) {
    clear();
    for (const row of rows) {
      row.history.length = 0;
      row.path.setAttribute("d", "");
      row.value.textContent = "—";
    }
    note.textContent = "Sampling…";
    timer = setInterval(update, 250);
  }
};
panel.querySelector("button").onclick = () => {
  toggle.click();
  toggle.focus();
};
document.addEventListener("keydown", (e) => {
  if (
    e.code === "KeyP" &&
    !e.repeat &&
    !e.ctrlKey &&
    !e.metaKey &&
    !e.altKey &&
    !document.querySelector("dialog[open]")
  )
    toggle.click();
});
export function gpuTimer(device) {
  if (!device.features.has("timestamp-query")) {
    gpuUnavailable();
    return () => null;
  }
  const queries = device.createQuerySet({ type: "timestamp", count: 4 });
  const B = GPUBufferUsage;
  const resolve = device.createBuffer({
    size: 32,
    usage: B.QUERY_RESOLVE | B.COPY_SRC,
  });
  const read = device.createBuffer({
    size: 32,
    usage: B.MAP_READ | B.COPY_DST,
  });
  const writes = (i) => ({
    querySet: queries,
    beginningOfPassWriteIndex: i,
    endOfPassWriteIndex: i + 1,
  });
  let busy = false,
    next = 0;
  const sample = {
    compute: writes(0),
    render: writes(2),
    encode(enc) {
      enc.resolveQuerySet(queries, 0, 4, resolve, 0);
      enc.copyBufferToBuffer(resolve, 0, read, 0, 32);
    },
    async collect() {
      busy = true;
      try {
        await read.mapAsync(GPUMapMode.READ);
        const [a, b, c, d] = new BigUint64Array(read.getMappedRange());
        read.unmap();
        if (b >= a && d >= c) measure(2, Number(b - a + d - c) / 1e6);
      } catch {
        gpuUnavailable();
      } finally {
        busy = false;
      }
    },
  };
  return () => {
    if (panel.hidden || busy || !gpu || performance.now() < next) return null;
    next = performance.now() + 80;
    return sample;
  };
}
