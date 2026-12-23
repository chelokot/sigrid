import { FaceLandmarker, FilesetResolver } from "../../node_modules/@mediapipe/tasks-vision/vision_bundle.mjs";

const at = (path) => new URL(path, import.meta.url).href;
const files = await FilesetResolver.forVisionTasks(at("../../node_modules/@mediapipe/tasks-vision/wasm"), true);
const finder = await FaceLandmarker.createFromOptions(files, {
  baseOptions: { modelAssetPath: at("../assets/face_landmarker.task"), delegate: "CPU" },
  runningMode: "VIDEO", outputFaceBlendshapes: true, outputFacialTransformationMatrixes: true,
});

onmessage = async ({ data: frames }) => {
  const reader = frames.getReader();
  for (let { value, done } = await reader.read(); !done; { value, done } = await reader.read()) {
    const time = performance.timeOrigin + performance.now(), { faceBlendshapes: [shapes], facialTransformationMatrixes: [matrix] } = finder.detectForVideo(value, time);
    value.close();
    postMessage({ time, weights: shapes && Object.fromEntries(shapes.categories.map((c) => [c.categoryName, c.score])), pose: matrix?.data });
  }
};
postMessage("ready");
