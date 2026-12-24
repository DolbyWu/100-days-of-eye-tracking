// Classic worker: the MediaPipe WASM loader uses importScripts.
const url = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.32";
const models = "https://storage.googleapis.com/mediapipe-models/";
let face, hands;
async function initialize() {
  const { FilesetResolver, FaceLandmarker, HandLandmarker } = await import(
    url + "/vision_bundle.mjs"
  );
  const vision = await FilesetResolver.forVisionTasks(url + "/wasm");
  const options = (name) => ({
    baseOptions: {
      modelAssetPath:
        models + name + "/" + name + "/float16/1/" + name + ".task",
    },
    runningMode: "VIDEO",
  });
  face = await FaceLandmarker.createFromOptions(vision, {
    ...options("face_landmarker"),
    numFaces: 1,
  });
  hands = await HandLandmarker.createFromOptions(vision, {
    ...options("hand_landmarker"),
    numHands: 2,
  });
  postMessage({ ready: true });
}
onmessage = async ({ data }) => {
  const { image, stamp } = data;
  try {
    if (!image) {
      await initialize();
      return;
    }
    const start = performance.now();
    const f = face.detectForVideo(image, stamp).faceLandmarks[0];
    const mid = performance.now();
    const h = hands.detectForVideo(image, stamp);
    postMessage({
      eyeMs: mid - start,
      handMs: performance.now() - mid,
      face:
        f &&
        [33, 133, 159, 145, 468, 362, 263, 386, 374, 473, 1].map((i) => f[i]),
      hands: h.landmarks.map((points, i) => ({
        points,
        side: h.handedness[i][0].categoryName,
      })),
    });
  } catch (e) {
    postMessage({ error: String(e) });
  } finally {
    image?.close();
  }
};
