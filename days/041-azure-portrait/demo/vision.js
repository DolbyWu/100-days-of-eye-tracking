const clamp = (x) => Math.max(0, Math.min(1, x));
const median = (v) => v.slice().sort((a, b) => a - b)[Math.floor(v.length / 2)];
const targets = [
  [0.5, 0.5],
  [0.14, 0.5],
  [0.86, 0.5],
  [0.5, 0.16],
  [0.5, 0.84],
];
// Use eye-local coordinates so face translation has less influence.
function features(f) {
  const measure = (i) => {
    const [a, b, top, bottom, iris] = f.slice(i, i + 5),
      dx = b.x - a.x,
      dy = b.y - a.y;
    const length = dx * dx + dy * dy;
    if (length < 0.00025 || bottom.y - top.y < 0.12 * Math.sqrt(length))
      return null;
    const x = iris.x - (a.x + b.x) * 0.5,
      y = iris.y - (top.y + bottom.y) * 0.5;
    return [(x * dx + y * dy) / length, (y * dx - x * dy) / length];
  };
  const a = measure(0),
    b = measure(5);
  if (!a || !b) return null;
  return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, f[10].x, f[10].y];
}
function fit([center, left, right, up, down]) {
  const axis = (a, b, i) => b[i] - a[i];
  const x = axis(left, right, 0),
    y = axis(left, right, 1),
    v = axis(up, down, 0),
    w = axis(up, down, 1),
    det = x * w - y * v;
  if (Math.abs(det) < 0.00018) return null;
  return (f) => {
    const u = f[0] - center[0],
      t = f[1] - center[1];
    return [
      clamp(0.5 + (0.72 * (w * u - v * t)) / det - (f[2] - center[2]) * 1.3),
      clamp(0.5 + (0.68 * (x * t - y * u)) / det + (f[3] - center[3]) * 1.1),
    ];
  };
}
export async function start({ $, toast, lift, orbit, range, step, gaze, hand, stop }) {
  const video = $("tracker").querySelector("video"),
    status = $("tracking"),
    panel = $("cal"),
    target = $("target");
  if (!navigator.mediaDevices) throw Error("Camera requires HTTPS");
  const stream = await navigator.mediaDevices.getUserMedia({
    video: {
      width: { ideal: 640 },
      height: { ideal: 480 },
      facingMode: "user",
    },
    audio: false,
  });
  let worker,
    alive = true,
    busy = false,
    raf,
    model = null,
    calibrating = false,
    samples = [],
    batch = [],
    since = 0,
    filtered = null,
    seen = 0,
    last = 0,
    rolling = null,
    travel = 0,
    drag = null,
    lastLeft = 0;
  const api = {
    left: false,
    gaze: false,
    reset() {
      drag = rolling = null;
      travel = 0;
    },
    stop() {
      alive = false;
      worker?.terminate();
      cancelAnimationFrame(raf);
      stream.getTracks().forEach((t) => t.stop());
      video.srcObject = null;
      panel.hidden = true;
      $("tracker").hidden = true;
      gaze(null);
      $("hint").textContent =
        "Drag to orbit   ·   Scroll to zoom   ·   Hover to scan";
    },
  };
  function showTarget() {
    const [x, y] = targets[samples.length];
    target.style.left = x * 100 + "%";
    target.style.top = y * 100 + "%";
    batch = [];
    since = 0;
  }
  function begin() {
    api.gaze = true;
    gaze(null);
    calibrating = true;
    panel.hidden = false;
    samples = [];
    filtered = model = null;
    api.reset();
    showTarget();
    $("prompt").textContent = "Keep your head still and look at the blue dot";
  }
  function skip() {
    calibrating = false;
    panel.hidden = true;
    api.gaze = false;
    gaze(null);
    model = null;
    $("hint").textContent = "Hands active   ·   Hover to scan";
  }
  function trackEye(f, now) {
    const feature = f && features(f);
    if (calibrating) {
      $("prompt").textContent = feature
        ? "Look at the dot · Keep still   " + (samples.length + 1) + " / 5"
        : "Face the camera with both eyes open";
      if (!feature) {
        since = 0;
        batch = [];
        return;
      }
      if (!since) since = now;
      if (now - since > 550) batch.push(feature);
      if (batch.length >= 7 && now - since > 1250) {
        samples.push(feature.map((_, i) => median(batch.map((v) => v[i]))));
        if (samples.length < 5) {
          showTarget();
          return;
        }
        model = fit(samples);
        if (!model) {
          skip();
          toast(
            "Eye calibration was unclear. Keep your head steady and select Recalibrate.",
          );
          return;
        }
        calibrating = false;
        panel.hidden = true;
        $("hint").textContent =
          "Look to scan   ·   Left palm to disperse   ·   Right pinch to orbit";
      }
    } else if (model) {
      if (feature) {
        const p = model(feature);
        filtered = filtered
          ? p.map((x, i) => filtered[i] + 0.32 * (x - filtered[i]))
          : p;
        gaze(...filtered);
        seen = now;
      } else if (now - seen > 220) {
        gaze(null);
        filtered = null;
      }
    }
  }
  function trackHands(list, now) {
    let left = false,
      right = false;
    for (const { points: p, side } of list) {
      const dx = (a, b) => (a.x - b.x) * video.videoWidth,
        dy = (a, b) => (a.y - b.y) * video.videoHeight;
      const distance = (a, b) => Math.hypot(dx(p[a], p[b]), dy(p[a], p[b]));
      const size = Math.max(10, distance(0, 9));
      const x = 1 - (p[0].x * 0.25 + p[9].x * 0.75),
        y = p[0].y * 0.25 + p[9].y * 0.75;
      const open =
        [8, 12, 16, 20].reduce(
          (s, i) => s + clamp((distance(i, 0) / size - 1.08) / 0.65),
          0,
        ) / 4;
      // Unmirrored video. MediaPipe assumes mirrored selfie input.
      if (side === "Right") {
        left = true;
        lastLeft = now;
        api.left = true;
        lift(clamp((open - 0.09) / 0.77));
        hand(x, y);
      } else {
        right = true;
        const gap = distance(4, 8) / size;
        if (gap < (drag ? 0.50 : 0.33)) {
          rolling = null;
          const span = Math.hypot((distance(0,5)+size+distance(0,17))/3,distance(5,17));
          if (!drag) drag = { x,y,span,start:range(),filtered:span };
          orbit(x-drag.x,y-drag.y);
          drag.x=x; drag.y=y;
          drag.filtered += .42*(span-drag.filtered);
          const shift=Math.log(drag.filtered/drag.span);
          range(drag.start*Math.exp(-1.18*Math.sign(shift)*Math.max(0,Math.abs(shift)-.055)));
        } else {
          drag = null;
          if (open > 0.65 && gap > 0.55) {
            const angle =
              (Math.atan2(dx(p[0], p[9]), dy(p[0], p[9])) * 180) / Math.PI;
            if (rolling != null) {
              const d = ((angle - rolling + 540) % 360) - 180;
              if (Math.abs(d) < 45) travel += d;
              else travel = 0;
              while (Math.abs(travel) >= 15) {
                const dir = Math.sign(travel);
                step(dir);
                travel -= dir * 15;
              }
            } else travel = 0;
            rolling = angle;
          } else rolling = null;
        }
      }
    }
    if (!right) api.reset();
    if (!left && api.left && now - lastLeft > 300) {
      api.left = false;
      lift(0);
    }
    status.textContent = [
      model ? (now - seen < 240 ? "GAZE" : "FIND EYES") : "POINTER",
      left ? "LIFT" : "",
      right ? (drag ? "ORBIT" : "RIGHT") : "",
    ]
      .filter(Boolean)
      .join(" · ");
  }
  try {
    video.srcObject = stream;
    await video.play();
    $("tracker").hidden = false;
    status.textContent = "LOADING MODELS";
    worker = new Worker("./tracker.js");
    await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(Error("Model timeout")), 60000);
      const done = (err) => {
        clearTimeout(timeout);
        err ? reject(err) : resolve();
      };
      worker.onerror = (e) => done(Error(e.message));
      worker.onmessage = (e) => done(e.data.error);
      worker.postMessage({});
    });
    $("skip").onclick = skip;
    $("recal").onclick = begin;
    worker.onerror = () => {
      if (alive) {
        stop();
        toast("Camera tracking stopped. Try enabling it again.");
      }
    };
    worker.onmessage = ({ data }) => {
      busy = false;
      if (data.error) {
        console.error(data.error);
        worker.onerror();
        return;
      }
      const now = performance.now();
      trackEye(data.face, now);
      if (!calibrating) trackHands(data.hands, now);
    };
    function tick(t) {
      if (!alive) return;
      raf = requestAnimationFrame(tick);
      if (!busy && t - last > 45 && video.readyState >= 2) {
        last = t;
        busy = true;
        createImageBitmap(video)
          .then((image) => {
            if (alive) worker.postMessage({ image, stamp: t }, [image]);
            else image.close();
          })
          .catch(() => (busy = false));
      }
    }
    stream.getVideoTracks()[0].onended = () => {
      if (alive) stop();
    };
    begin();
    raf = requestAnimationFrame(tick);
    return api;
  } catch (e) {
    api.stop();
    throw e;
  }
}
