import {loadAnatomy} from "./bones.js";
export async function createRenderer(canvas, progress) {
  const adapter = await navigator.gpu?.requestAdapter({
    powerPreference: "high-performance",
  });
  if (!adapter)
    throw Error(
      "WebGPU unavailable. Open in a WebGPU-enabled browser with hardware acceleration.",
    );
  const device = await adapter.requestDevice(),
    ctx = canvas.getContext("webgpu"),
    format = navigator.gpu.getPreferredCanvasFormat();
  ctx.configure({ device, format, alphaMode: "premultiplied" });
  const shader = await fetch("./portrait.wgsl").then((r) => r.text());
  const module = device.createShaderModule({ code: shader });
  const errors = (await module.getCompilationInfo()).messages.filter(
    (m) => m.type === "error",
  );
  if (errors.length)
    throw Error(errors.map((m) => m.lineNum + " " + m.message).join("\n"));
  const response = await fetch("./portrait.bin");
  if (!response.ok) throw Error("portrait.bin unavailable. Please reload.");
  const data = new Uint8Array(42009056),
    reader = response.body.getReader();
  let bytes = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    data.set(value, bytes);
    bytes += value.length;
    progress(bytes / data.length);
  }
  const n = new Uint32Array(data.buffer)[0];
  if (n !== 1659615 || bytes !== data.length)
    throw Error("Incomplete portrait asset. Reload to retry.");
  const B = GPUBufferUsage,
    buf = (size, usage = B.STORAGE) => device.createBuffer({ size, usage });
  const params = buf(160, B.UNIFORM | B.COPY_DST),
    raw = buf(bytes, B.STORAGE | B.COPY_DST),
    points = buf(n * 48),
    bins = buf(8192, B.STORAGE | B.COPY_DST),
    args = buf(16, B.STORAGE | B.COPY_DST | B.INDIRECT),
    order = buf(n * 4);
  device.queue.writeBuffer(raw, 0, data);
  const {atlas,pose}=await loadAnatomy();
  const anatomy=buf(atlas.byteLength,B.STORAGE|B.COPY_DST);
  device.queue.writeBuffer(anatomy,0,atlas);
  const buffers = [params, raw, points, bins, args, order, points, order, anatomy];
  const bind = (pipe, ids) =>
    device.createBindGroup({
      layout: pipe.getBindGroupLayout(0),
      entries: ids.map((binding) => ({
        binding,
        resource: { buffer: buffers[binding] },
      })),
    });
  const kernels = [
    ["project", [0, 1, 2, 3, 4]],
    ["prefix", [3, 4]],
    ["scatter", [2, 3, 4, 5]],
  ].map(([entryPoint, ids]) => {
    const pipe = device.createComputePipeline({
      layout: "auto",
      compute: { module, entryPoint },
    });
    return [
      pipe,
      bind(pipe, ids),
      entryPoint === "prefix" ? 1 : Math.ceil(n / 128),
    ];
  });
  const pipe = device.createRenderPipeline({
    layout: "auto",
    vertex: { module, entryPoint: "vertex" },
    fragment: {
      module,
      entryPoint: "fragment",
      targets: [
        {
          format,
          blend: {
            color: { srcFactor: "src-alpha", dstFactor: "one-minus-src-alpha" },
            alpha: { srcFactor: "one", dstFactor: "one-minus-src-alpha" },
          },
        },
      ],
    },
  });
  const group = bind(pipe, [0, 6, 7]);
  const scanPipe=device.createRenderPipeline({
    layout:"auto",vertex:{module,entryPoint:"xray"},
    fragment:{module,entryPoint:"fragment",targets:[{format,blend:{
      color:{srcFactor:"src-alpha",dstFactor:"one"},
      alpha:{srcFactor:"one",dstFactor:"one-minus-src-alpha"}
    }}]}
  });
  const scanGroup=bind(scanPipe,[0,8]);
  device.lost.then(() => progress(-1));
  return (values) => {
    device.queue.writeBuffer(params, 0, new Float32Array([...values,...pose(values[7])]));
    const enc = device.createCommandEncoder();
    enc.clearBuffer(args);
    enc.clearBuffer(bins);
    const c = enc.beginComputePass();
    for (const [p, g, count] of kernels) {
      c.setPipeline(p);
      c.setBindGroup(0, g);
      c.dispatchWorkgroups(count);
    }
    c.end();
    const r = enc.beginRenderPass({
      colorAttachments: [
        {
          view: ctx.getCurrentTexture().createView(),
          clearValue: [0, 0, 0, 0],
          loadOp: "clear",
          storeOp: "store",
        },
      ],
    });
    r.setPipeline(pipe);
    r.setBindGroup(0, group);
    r.drawIndirect(args, 0);
    if(values[19]>.001){
      r.setPipeline(scanPipe);
      r.setBindGroup(0,scanGroup);
      r.draw(6,atlas.length/4);
    }
    r.end();
    device.queue.submit([enc.finish()]);
  };
}
