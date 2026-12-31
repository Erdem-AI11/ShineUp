// Finds the thing in front of a picture (ONNX Runtime with the ormbg model), away from the page so that it goes on moving.
import * as ort from './ort/ort.wasm.min.mjs'
ort.env.wasm.numThreads = 1; ort.env.wasm.wasmPaths = new URL('./ort/', import.meta.url).href
let model
onmessage = async ({ data }) => {
  try {
    model ??= await ort.InferenceSession.create(data.model)
    const { alphas } = await model.run({ pixel_values: new ort.Tensor('float32', data.picture, [1, 3, data.side, data.side]) })
    const found = await alphas.getData(); postMessage({ found }, found.byteOffset || found.byteLength !== found.buffer.byteLength ? [] : [found.buffer])
  } catch (e) { postMessage({ wrong: String(e) }) }
}
