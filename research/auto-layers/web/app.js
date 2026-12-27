"use strict";
const $ = (id) => document.getElementById(id),
  NS = "http://www.w3.org/2000/svg";
const parts = {
  plate: "底图",
  color: "色区",
  rings: "环纹",
  spiral: "旋臂",
  subject: "前景",
  texture: "颗粒",
  glow: "光晕",
  mark: "图形",
  glyph: "字形",
};
const clone = (v) => structuredClone(v);
let job,
  layers = [],
  focusId,
  mode = "both",
  zoom = 1,
  frame = 0,
  busy = false,
  running = false,
  started;
let drag,
  proof,
  accepted,
  localFile,
  fileURL,
  previewURL,
  refImages = [],
  choice;
const groups = new Map();
const selected = () => layers.find((l) => l.id === focusId);
const observed = (l) => job.evidence.observations[l.id];
function text(key, value) {
  $(key).textContent = value;
}
function tag(parent, name, attrs = {}) {
  const node = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  parent.append(node);
  return node;
}
function button(label, title, handler) {
  const b = document.createElement("button");
  b.textContent = label;
  b.title = title;
  b.onclick = handler;
  return b;
}
function status(message = "", error = false) {
  text("info", message);
  $("info").classList.toggle("error", error);
}
function motionOptions() {
  const enabled =
    job &&
    job.evidence.used > 1 &&
    layers.some((l) => {
      const m = observed(l).motion;
      return (
        l.visible && l.opacity > 0 && m && m.values.some((p) => String(p) !== String(m.values[0]))
      );
    });
  $("anim").disabled = $("tracks").disabled = busy || !enabled;
  if (!enabled) $("tracks").checked = false;
}
$("tracks").onchange = () => invalidate();
function working(v) {
  busy = v;
  document.querySelector(".workspace").inert = v;
  $("sources").inert = v;
  document.body.classList.toggle("working", v);
  for (const id of [
    "load",
    "review",
    "svg",
    "anim",
    "record",
    "play",
    "prev",
    "next",
    "time",
    "up",
    "down",
    "reset",
    "accept",
    "zoom",
    "useModel",
    "tracks",
  ])
    $(id).disabled = busy || (!job && !["load", "useModel"].includes(id));
  if (job && !busy) {
    for (const id of ["play", "prev", "next", "time"]) $(id).disabled = job.evidence.used === 1;
    motionOptions();
  }
}
async function api(route, obj, raw = false) {
  const response = await fetch(route, {
    method: "POST",
    headers: {
      "X-SVM-Editor-Request": "1",
      "Content-Type": raw ? "application/octet-stream" : "application/json",
    },
    body: raw ? obj : JSON.stringify(obj),
  });
  const data = await response.json();
  if (!response.ok) throw Error(data.error || "无法处理请求");
  return data;
}
function stop() {
  running = false;
  text("play", "▶");
}
function invalidate() {
  proof = null;
  accepted = null;
  $("saved").hidden = true;
  if (previewURL) {
    URL.revokeObjectURL(previewURL);
    previewURL = null;
  }
  if (job) motionOptions();
}
async function analyze(source) {
  if (busy) return;
  stop();
  working(true);
  status("正在解码、分离前景并拟合矢量路径…");
  try {
    const model = $("useModel").checked;
    const data = source.file
      ? await api(
          `/analyze?start=${source.start}&count=${source.count}&model=${+model}`,
          source.file,
          true,
        )
      : await api("/example", { index: source.index, model });
    job = data;
    choice = source;
    for (const el of $("samples").children)
      el.setAttribute("aria-pressed", +el.dataset.index === source.index);
    refImages = data.images.map((src) => {
      const pic = new Image();
      pic.src = src;
      return pic;
    });
    text("name", source.name);
    const e = data.evidence,
      m = e.source;
    const n = Object.values(e.observations);
    const labels = Object.entries(parts)
      .map(([k, v]) => [v, n.filter((o) => o.kind === k).length])
      .filter((s) => s[1])
      .map(([v, n]) => v + " " + n);
    const techniques = {
      "ink-cubic-v1": "墨线与贝塞尔拟合",
      "adaptive-palette-v1": "自适应配色",
      "measured-halo-v1": "分离光晕与亮点",
      "observed-overscan-v1": "跨帧补边",
    };
    const methods = [e.engine, ...(e.paintMethods || []).map((id) => techniques[id]).filter(Boolean)];
    text(
      "method",
      `${methods.join(" · ")}　·　${m.sourceWidth} × ${m.sourceHeight}　·　${m.codec}　·　${data.elapsed.toFixed(2)} s　 / 　${labels.join("，")}。`,
    );
    const info = [];
    if (e.used < m.frameCount) info.push("遇到画面突变，已提前停止。");
    if (e.vortex)
      info.push(`推测 ${e.vortex.arms} 条旋臂，转动 ${e.vortex.angles.at(-1).toFixed(2)}°。`);
    if (e.estimatedPixels)
      info.push(
        `约 ${((100 * e.estimatedPixels) / (m.width * m.height)).toFixed(1)}% 的画面被遮挡或在边缘保护范围内，底图为推断。`,
      );
    if (n.some((v) => v.kind === "glyph")) info.push("字形为可编辑的轮廓，未识别字体或文本。");
    if (n.some((v) => v.kind === "glow")) info.push("光晕独立成层，移动字形后需单独调整。");
    if (n.some((v) => v.motion?.method === "planar-edges-v1"))
      info.push("仅跟随主体平面。内部变化和遮挡尚未重建。");
    if (e.paintMethods?.includes("observed-overscan-v1"))
      info.push("首帧画幅外的延伸部分取自后续多帧一致的观测。");
    if (n.every((v) => ["plate", "color"].includes(v.kind)))
      info.push("仅按颜色拆分，色区可能包含多个物体。");
    if (!n.some((v) => v.motion)) info.push("缺少稳定运动证据，仅保留静态矢量。");
    if (e.engine === "CV") info.push("未使用前景模型。");
    text("caution", info.join(" "));
    text("first", `${m.pts[0].toFixed(3)} s`);
    text("last", `${m.pts[e.used - 1].toFixed(3)} s`);
    $("time").max = e.used - 1;
    text("timing", `${e.used} 帧 · 时间基 ${m.time_base} · 拖动所选图层`);
    $("canvases").classList.remove("empty");
    $("ref").style.aspectRatio = `${m.width} / ${m.height}`;
    for (const el of document.querySelectorAll(".frame"))
      el.style.aspectRatio = `${m.width} / ${m.height}`;
    reset();
    status();
  } catch (e) {
    status(e.message + "　原有候选保持不变。", true);
  } finally {
    working(false);
  }
}
function reset() {
  if (!job) return;
  stop();
  layers = clone(job.scene.layers);
  $("tracks").checked = false;
  invalidate();
  focusId = (
    layers.find((l) => observed(l).kind === "mark") ||
    layers.find((l) => observed(l).kind === "subject") ||
    layers.at(-1)
  ).id;
  frame = 0;
  mode = "both";
  zoom = 1;
  text("zoom", "1×");
  $("ref").style.transform = "";
  rebuild();
  list();
  settings();
  position();
}
function rebuild() {
  groups.clear();
  const w = job.scene.width,
    h = job.scene.height;
  $("art").replaceChildren();
  const root = tag($("art"), "svg", { viewBox: `0 0 ${w} ${h}` });
  root.style.transform = `scale(${zoom})`;
  for (const l of layers) {
    const g = tag(root, "g");
    const spin = tag(g, "g");
    const cast = tag(spin, "g");
    const ink = tag(spin, "g");
    if (l.shadow) for (const path of l.paths) tag(cast, "path", { d: path.d });
    for (const path of l.paths) tag(ink, "path", { d: path.d, fill: path.color });
    groups.set(l.id, { g, spin, cast, ink });
    paint(l);
  }
  project();
}
function project() {
  $("canvases").classList.toggle("one", mode !== "both");
  for (const el of $("mode").children) el.setAttribute("aria-pressed", el.dataset.mode === mode);
  for (const l of layers) {
    const show = mode === "solo" ? l.id === focusId : l.visible;
    groups.get(l.id).g.setAttribute("display", show ? "inline" : "none");
  }
  const visibleMotion = layers.some((l) =>
    (mode === "solo" ? l.id === focusId : l.visible) && l.opacity && observed(l).motion,
  );
  const label = visibleMotion ? "运动候选" : "静态首帧";
  text("badge", mode === "solo" ? `单层 · ${label}` : `${label}  ·  ${job.scene.width} × ${job.scene.height}`);
}
function paint(l) {
  const { g, ink, cast } = groups.get(l.id);
  g.setAttribute("transform", `translate(${l.x} ${l.y})`);
  for (let j = 0; j < ink.children.length; j++) {
    const child = ink.children[j];
    child.setAttribute("fill", l.paths[j].color);
    child.setAttribute("opacity", l.opacity);
  }
  if (l.shadow) {
    const s = l.shadow;
    cast.setAttribute("transform", `translate(${s.dx} ${s.dy})`);
    cast.setAttribute("fill", s.color);
    for (const child of cast.children) child.setAttribute("opacity", s.opacity * l.opacity);
  }
}
function position() {
  if (!job) return;
  $("time").value = frame;
  $("ref").src = refImages[frame].src;
  text("beforeTime", job.evidence.source.pts[frame].toFixed(3) + " s");
  text("pos", `${frame + 1} / ${job.evidence.used}`);
  for (const l of layers) {
    const m = observed(l).motion;
    if (!m) continue;
    if (m.type === "similarity") {
      const [a, b, x, y] = m.values[frame];
      groups.get(l.id).spin.setAttribute("transform", `matrix(${a} ${b} ${-b} ${a} ${x} ${y})`);
      continue;
    }
    const transform =
      m.type === "rotate"
        ? `rotate(${m.values[frame]} ${m.center.join(" ")})`
        : `translate(${m.values[frame].join(" ")})`;
    groups.get(l.id).spin.setAttribute("transform", transform);
  }
}
function list() {
  const scroll = $("layers").scrollTop;
  $("layers").replaceChildren();
  text("count", layers.length);
  for (const l of layers.slice().reverse()) {
    const row = document.createElement("div");
    row.className = "layer";
    row.dataset.active = l.id === focusId;
    row.dataset.muted = !l.visible;
    const eye = button("", l.visible ? "隐藏" : "显示", () => {
      l.visible = !l.visible;
      invalidate();
      list();
      project();
    });
    eye.setAttribute("aria-label", eye.title + l.name);
    tag(tag(eye, "svg", { viewBox: "0 0 24 24" }), "use", { href: "#eye" });
    const pick = button("", l.name, () => {
      focusId = l.id;
      list();
      settings();
      project();
    });
    pick.className = "pick";
    const chip = document.createElement("b");
    chip.className = "dot";
    chip.style.background = l.paths[0].color;
    const name = document.createElement("span");
    name.textContent = l.name;
    const mt = document.createElement("small");
    mt.textContent = observed(l).motion ? "◆ 动态" : l.shadow ? "投影" : l.paths.length + " 色";
    pick.append(chip, name, mt);
    row.append(eye, pick);
    $("layers").append(row);
  }
  $("layers").scrollTop = scroll;
}
function settings() {
  const el = $("settings"),
    l = selected();
  if (!l) return;
  el.replaceChildren();
  text("selection", l.name);
  text("kind", parts[observed(l).kind]);
  function slider(obj, key, label, lo, hi, percent = false) {
    const row = document.createElement("label"),
      inp = document.createElement("input"),
      val = document.createElement("output");
    const scale = percent ? 100 : 1;
    row.className = "option";
    inp.type = "range";
    inp.min = lo;
    inp.max = hi;
    inp.value = Math.round(obj[key] * scale);
    val.textContent = inp.value + (percent ? "%" : "");
    inp.oninput = () => {
      obj[key] = Number(inp.value) / scale;
      val.textContent = inp.value + (percent ? "%" : "");
      paint(l);
      invalidate();
      project();
    };
    row.append(label, inp, val);
    el.append(row);
  }
  function colorChip(parent, obj, idx) {
    const input = document.createElement("input");
    input.type = "color";
    input.value = obj.color;
    input.title = idx;
    input.setAttribute("aria-label", idx);
    input.oninput = () => {
      obj.color = input.value;
      paint(l);
      invalidate();
    };
    input.onchange = list;
    parent.append(input);
  }
  slider(l, "x", "水平", -job.scene.width, job.scene.width);
  slider(l, "y", "垂直", -job.scene.height, job.scene.height);
  slider(l, "opacity", "不透明", 0, 100, true);
  const palette = document.createElement("div");
  palette.className = "palette";
  l.paths.forEach((path, i) => colorChip(palette, path, "填色 " + (i + 1)));
  el.append(palette);
  if (l.shadow) {
    const h = document.createElement("div");
    h.className = "row line";
    h.append("联动投影");
    colorChip(h, l.shadow, "投影颜色");
    el.append(h);
    slider(l.shadow, "dx", "水平", -100, 100);
    slider(l.shadow, "dy", "垂直", -100, 100);
    slider(l.shadow, "opacity", "不透明", 0, 100, true);
  }
  const motion = observed(l).motion;
  if (motion) {
    const p = document.createElement("p");
    p.textContent =
      motion.type === "rotate"
        ? "按估计角度旋转"
        : `${motion.type === "similarity" ? "相似变换" : "光流位移"} · 至少 ${motion.minInliers} 个一致角点`;
    el.append(p);
  }
}
function move(delta) {
  const idx = layers.indexOf(selected()),
    to = idx + delta;
  if (to < 0 || to >= layers.length) return;
  [layers[idx], layers[to]] = [layers[to], layers[idx]];
  invalidate();
  list();
  rebuild();
  position();
}
function animate(now) {
  if (!running) return;
  const e = job.evidence,
    t = e.source.pts.slice(0, e.used);
  const dur = t.at(-1) - t[0] + (t.at(-1) - t.at(-2));
  const seconds = (((now - started) / 1000) * +$("rate").value) % dur;
  const next = t.findLastIndex((v) => v <= t[0] + seconds);
  if (next >= 0 && frame !== next) {
    frame = next;
    position();
  }
  requestAnimationFrame(animate);
}
$("play").onclick = () => {
  if (running) {
    stop();
    return;
  }
  const p = job.evidence.source.pts;
  started = performance.now() - ((p[frame] - p[0]) * 1000) / +$("rate").value;
  running = true;
  text("play", "Ⅱ");
  requestAnimationFrame(animate);
};
function seek(i) {
  stop();
  frame = (i + job.evidence.used) % job.evidence.used;
  position();
}
$("time").oninput = (e) => seek(+e.target.value);
$("prev").onclick = () => seek(frame - 1);
$("next").onclick = () => seek(frame + 1);
$("up").onclick = () => move(1);
$("down").onclick = () => move(-1);
$("reset").onclick = reset;
for (const el of $("mode").children)
  el.onclick = () => {
    if (job) {
      mode = el.dataset.mode;
      project();
    }
  };
$("zoom").onclick = () => {
  zoom = zoom === 1 ? 2 : zoom === 2 ? 4 : 1;
  text("zoom", zoom + "×");
  $("art").firstElementChild.style.transform = $("ref").style.transform = `scale(${zoom})`;
};
$("art").onpointerdown = (e) => {
  if (!job || e.button !== 0) return;
  const l = selected(),
    r = $("art").getBoundingClientRect();
  drag = {
    x: e.clientX,
    y: e.clientY,
    ox: l.x,
    oy: l.y,
    l,
    ratio: Math.max(job.scene.width / r.width, job.scene.height / r.height) / zoom,
  };
  $("art").setPointerCapture(e.pointerId);
};
$("art").onpointermove = (e) => {
  if (!drag) return;
  const { x, y, ox, oy, l, ratio } = drag;
  l.x = Math.round(
    Math.min(job.scene.width, Math.max(-job.scene.width, ox + (e.clientX - x) * ratio)),
  );
  l.y = Math.round(
    Math.min(job.scene.height, Math.max(-job.scene.height, oy + (e.clientY - y) * ratio)),
  );
  paint(l);
  invalidate();
  settings();
};
$("art").onpointerup =
  $("art").onlostpointercapture =
  $("art").onpointercancel =
    () => (drag = null);

function edits() {
  return layers.map(({ id, x, y, visible, opacity, shadow, paths }) => ({
    id,
    x,
    y,
    visible,
    opacity,
    shadow,
    colors: paths.map((p) => p.color),
  }));
}
function download(filename, content, type = "application/json") {
  const url = URL.createObjectURL(new Blob([content], { type })),
    a = document.createElement("a");
  a.href = url;
  a.download = "SVM-" + job.evidence.source.sha256.slice(0, 8) + "-" + filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
async function prepare(key) {
  if (!job || busy) return;
  stop();
  working(true);
  status("正在校验候选并生成 Studio 预览…");
  try {
    const snapshot = JSON.stringify(edits());
    const reply = await api("/preview", {
      key: job.key,
      edits: JSON.parse(snapshot),
      motion: key === "review" && $("tracks").checked,
    });
    if (snapshot !== JSON.stringify(edits())) throw Error("图层已变化，请重新预览。");
    proof = reply;
    status();
    if (key === "review") {
      if (previewURL) URL.revokeObjectURL(previewURL);
      previewURL = URL.createObjectURL(new Blob([proof.svg], { type: "image/svg+xml" }));
      // Keep the last decoded image out of the next proposal's confirmation.
      $("proof").removeAttribute("src");
      $("proof").src = previewURL;
      await $("proof").decode();
      text("proposalTitle", proof.useMotion ? "Studio 动画工程预览" : "Studio 静态工程预览");
      text(
        "trackNote",
        proof.useMotion
          ? " 上图为首帧。动画沿时间轴切换共享路径的姿态，未创建对象身份。"
          : " 只导入首帧。",
      );
      text(
        "fingerprint",
        `参考帧 ${job.evidence.source.pts[0].toFixed(3)} s　·　候选摘要 ${proof.digest.slice(0, 20)}…`,
      );
      text("confirmError", "");
      $("confirm").showModal();
    } else if (key === "anim" && !reply.animation) throw Error("无可导出的运动");
    else
      download(
        key === "svg" ? "参考帧.svg" : "运动候选.svg",
        key === "svg" ? reply.svg : reply.animation,
        "image/svg+xml",
      );
  } catch (e) {
    status(e.message, true);
  } finally {
    working(false);
  }
}
for (const k of ["review", "svg", "anim"]) $(k).onclick = () => prepare(k);
$("accept").onclick = async () => {
  if (!proof || busy) return;
  working(true);
  text("confirmError", "正在接受独立工程…");
  try {
    accepted = await api("/accept", { key: job.key, ticket: proof.ticket });
    $("saved").hidden = false;
    $("launch").hidden = true;
    $("confirm").close();
    text(
      "receipt",
      "Revision " + accepted.revision.slice(9, 27) + "…　·　" + accepted.digest.slice(0, 12),
    );
    $("saved").scrollIntoView({ block: "nearest" });
    status("已接受独立工程。请下载保存，或打开新的 Studio 会话继续编辑。");
    try {
      const { url } = await api("/studio", { key: job.key, digest: accepted.digest });
      $("launch").href = url;
      $("launch").hidden = false;
    } catch (e) {
      status("工程可下载。" + e.message, true);
    }
  } catch (e) {
    text("confirmError", e.message);
  } finally {
    working(false);
  }
};
$("record").onclick = () =>
  download(
    "分析记录.json",
    JSON.stringify({ evidence: job.evidence, scene: job.scene, edits: edits() }),
  );
$("project").onclick = () => download("分层.svm.json", accepted.document);
$("evidence").onclick = () => download("依据.json", accepted.evidence);
function selectFile(file) {
  if (!file || busy) return;
  if (file.size > 512 * 1024 ** 2 || !file.size) {
    status("请选择 512 MiB 内的非空视频。", true);
    return;
  }
  stop();
  localFile = file;
  if (fileURL) URL.revokeObjectURL(fileURL);
  fileURL = URL.createObjectURL(file);
  $("player").src = fileURL;
  text("filename", file.name);
  $("start").value = 0;
  $("importDialog").showModal();
}
$("player").onerror = () =>
  text("filename", localFile.name + "　浏览器无法直接预览，可输入起点尝试 FFmpeg 解码。");
$("here").onclick = () => {
  $("player").pause();
  $("start").value = $("player").currentTime.toFixed(5);
};
$("importDialog").onclose = () => $("player").pause();
$("load").onclick = $("choose").onclick = () => $("file").click();
$("file").onchange = (e) => {
  selectFile(e.target.files[0]);
  e.target.value = "";
};
$("upload").onsubmit = (e) => {
  e.preventDefault();
  $("importDialog").close();
  analyze({
    file: localFile,
    name: localFile.name,
    start: +$("start").value,
    count: +$("length").value,
  });
};
for (const el of document.querySelectorAll("[data-close]"))
  el.onclick = () => $(el.dataset.close).close();
document.ondragover = (e) => {
  e.preventDefault();
  document.body.classList.add("over");
};
document.ondragleave = () => document.body.classList.remove("over");
document.ondrop = (e) => {
  e.preventDefault();
  document.body.classList.remove("over");
  if (!document.querySelector("dialog[open]")) selectFile(e.dataTransfer.files[0]);
};
$("useModel").onchange = () => {
  if (choice && confirm("使用新设置重新分析当前片段？未导出的修改将丢失。")) analyze(choice);
  else if (choice) $("useModel").checked = !$("useModel").checked;
};
async function init() {
  working(false);
  const { examples, model } = await (await fetch("/config")).json();
  $("useModel").checked = model;
  if (!model) $("useModel").parentElement.title = "未检测到模型文件，目前使用视觉算法。";
  examples.forEach((name, index) => {
    const el = button(name, name, () => analyze({ name, index }));
    el.dataset.index = index;
    $("samples").append(el);
  });
  if (examples.length) await analyze({ name: examples[0], index: 0 });
}
init().catch((e) => status(e.message, true));
