"use strict";
const $ = id => document.getElementById(id);
const video = $("vector"), original = $("source"), drawing = $("drawing");
const svgNS = "http://www.w3.org/2000/svg";
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const hex = value => typeof value === "string" && /^#[a-f\d]{6}$/i.test(value);
const pad = n => String(n).padStart(2, "0");
const limit = 1024 * 1024;
const historySize = 80;
let reel, pts, count, duration, shotIndex = -1, frame = 0, current = null;
let mode = "both", scope = "frame", selected, solo = false, pathIndex = -1;
let edits = [], undo = [], redo = [], saved = edits, merging = null;
let callback, playing = false, master, sound = false, sequence = 0, animation, noticeTimer;
const cache = new Map(), requests = new Map();
const tracks = new Map();
let following = null;
let objectPaint = "tint";

// A track is a sparse set of frame-local observations. Never fill its gaps by role.
function indexTracks() {
  tracks.clear();
  for (const [i, info] of (reel.frames || []).entries()) {
    for (const [id, key] of Object.entries(info.tracks || {})) {
      if (typeof key !== "string" || !/^t[0-9]{1,8}$/.test(key) || !(info.paints[id] > 0))
        throw new Error("第 " + (i + 1) + " 帧的候选轨迹与图层不匹配。");
      if (!tracks.has(key)) tracks.set(key, { id, key, start: i, end: i, hits: 0, runs: [] });
      const track = tracks.get(key);
      if (track.id !== id) throw new Error("候选轨迹跨越了不同分类。");
      const last = track.runs.at(-1);
      if (last && last.end + 1 === i) last.end = i;
      else track.runs.push({ start: i, end: i });
      track.end = i;
      track.hits++;
    }
  }
  $("follow").hidden = !tracks.size;
}

function trackFor(id, i = frame) {
  return tracks.get(reel.frames?.[i]?.tracks?.[id]);
}

function followable(id) {
  const track = trackFor(id);
  return track?.hits > 1 ? track : null;
}

function node(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined) el.textContent = text;
  return el;
}

function icon(name) {
  const svg = document.createElementNS(svgNS, "svg");
  const use = document.createElementNS(svgNS, "use");
  use.setAttribute("href", "#ico-" + name);
  svg.append(use);
  return svg;
}

function notify(message, bad = false, permanent = false) {
  clearTimeout(noticeTimer);
  $("status").textContent = message;
  $("status").classList.toggle("bad", bad);
  $("status").hidden = !message;
  if (!permanent) noticeTimer = setTimeout(() => $("status").hidden = true, bad ? 6000 : 2600);
}

function issue(err) {
  notify(err.message || String(err), true);
}

async function json(url, options = {}) {
  const response = await fetch(url, { signal: AbortSignal.timeout(30000), ...options });
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || "请求失败 " + response.status);
  return body;
}

function clock(seconds, decimal = true) {
  const ms = Math.max(0, Math.round(seconds * 1000));
  const left = pad(Math.floor(ms / 60000)) + ":" + pad(Math.floor(ms / 1000) % 60);
  return decimal ? left + "." + String(ms % 1000).padStart(3, "0") : left;
}

function frameAt(seconds) {
  let low = 0, high = count;
  while (low + 1 < high) {
    const mid = (low + high) >> 1;
    if (pts[mid] <= seconds + .000001) low = mid;
    else high = mid;
  }
  return low;
}

function boundary(i) {
  return i >= count ? duration : pts[i];
}

function center(i) {
  return (pts[i] + boundary(i + 1)) / 2;
}

function getFrame(i) {
  if (cache.has(i)) {
    const data = cache.get(i);
    cache.delete(i);
    cache.set(i, data);
    return Promise.resolve(data);
  }
  if (!requests.has(i)) {
    const req = json("/frames/" + i + ".json").then(data => {
      if (!Array.isArray(data.layers) || data.layers.some(layer =>
        typeof layer.id !== "string" || !Array.isArray(layer.paths) ||
        layer.paths.some(p => !hex(p.color) || typeof p.d !== "string" ||
          (layer.effect === "fabric" ? !Number.isInteger(p.light) || p.light < 0 || p.light > 510 : p.light !== undefined)))) {
        throw new Error("第 " + (i + 1) + " 帧缺少有效图层");
      }
      if (data.layers.some(layer => layer.track !== reel.frames?.[i]?.tracks?.[layer.id]) ||
          Object.keys(reel.frames?.[i]?.tracks || {}).some(id => !data.layers.some(layer => layer.id === id)))
        throw new Error("第 " + (i + 1) + " 帧的候选轨迹标记与工程清单不符。");
      cache.set(i, data.layers);
      while (cache.size > 36) cache.delete(cache.keys().next().value);
      return data.layers;
    }).finally(() => requests.delete(i));
    requests.set(i, req);
  }
  return requests.get(i);
}

function warm(i, forward = 4) {
  for (let k = i + 1; k < Math.min(count, i + 1 + forward); k++) {
    if (requests.size >= 5) break;
    if (!cache.has(k)) getFrame(k).catch(() => {});
  }
}

// Review across discontinuities is explicit. Keep the original candidate
// boundaries and write one ordinary scoped operation per chosen segment.
function groupTracks(parts) {
  const members = [...parts].sort((a, b) => a.start - b.start);
  if (!members.length) return null;
  return { members, start: members[0].start, end: members.at(-1).end,
    hits: members.reduce((n, t) => n + t.hits, 0),
    runs: members.flatMap(t => t.runs) };
}

function otherRuns() {
  const box = $("linkRuns"), list = $("otherRuns");
  const choices = following ? [...tracks.values()].filter(t => t.id === selected && t.hits > 1) : [];
  box.hidden = choices.length < 2 || !activeLayer();
  if (box.hidden) { box.open = false; list.replaceChildren(); return; }
  const anchor = trackFor(selected);
  list.replaceChildren(...choices.map(t => {
    const label = node("label"), input = node("input");
    input.type = "checkbox";
    input.checked = following.members.includes(t);
    input.disabled = t === anchor;
    input.onchange = () => {
      if (playing || !following || !activeLayer() || t === trackFor(selected)) return;
      const parts = following.members.filter(item => item !== t);
      if (input.checked) parts.push(t);
      following = groupTracks(parts);
      merging = null;
      controls();
    };
    label.append(input, (t.start + 1) + " – " + (t.end + 1) + " 帧 · 命中 " + t.hits +
      (t === anchor ? " · 当前" : ""));
    return label;
  }));
}

function activeLayer() {
  if (following && !following.members.includes(trackFor(selected))) return;
  return current?.find(layer => layer.id === selected);
}

function defaults(id) {
  return { id, x: 0, y: 0, visible: true, opacity: 1, color: null };
}

function lookup(id, index = frame) {
  for (let k = edits.length - 1; k >= 0; --k) {
    const op = edits[k];
    if (op.id === id && op.start <= index && index <= op.end &&
        (!op.track || op.track === trackFor(id, index)?.key)) return op;
  }
  return defaults(id);
}

function tint(source, color) {
  const rgb = hex => [1,3,5].map(i => parseInt(hex.slice(i, i + 2), 16));
  const base = rgb(source), high = Math.max(...base);
  const weight = Math.min(1, (high - Math.min(...base)) / 48);
  return "#" + rgb(color).map((c, i) =>
    Math.round(base[i] * (1 - weight) + c * high / 255 * weight).toString(16).padStart(2, "0")
  ).join("");
}

function fabric(color, light) {
  const scale = Math.min(light, 510 - light), white = Math.max(light - 255, 0);
  return "#" + [1,3,5].map(i => {
    const c = parseInt(color.slice(i, i + 2), 16);
    return (white + Math.floor((c * scale + 127) / 255)).toString(16).padStart(2, "0");
  }).join("");
}

function fill(op, path, index) {
  if (op.tint && path.light !== undefined) return fabric(op.tint, path.light);
  return op.colors?.[index] ?? (op.tint ? tint(path.color, op.tint) : op.color ?? path.color);
}

function svgNode(name, attrs) {
  const elem = document.createElementNS(svgNS, name);
  for (const [key, value] of Object.entries(attrs)) elem.setAttribute(key, value);
  return elem;
}

function scene(layers, index, preview) {
  const result = svgNode("svg", {
    width: reel.width, height: reel.height, viewBox: "0 0 " + reel.width + " " + reel.height
  });
  for (const layer of layers) {
    const op = lookup(layer.id, index);
    if (!op.visible || (preview && solo &&
        (layer.id !== selected || (following && !following.members.some(t => t.key === layer.track))))) continue;
    const inactive = layer.effect === "fabric" && !op.color && !op.tint;
    if (inactive && !preview) continue;
    const container = svgNode("g", {
      "data-layer": layer.id, transform: "translate(" + op.x + " " + op.y + ")"
    });
    // Transparent fill keeps the cloth clickable without changing the base image.
    if (inactive && !solo) container.setAttribute("opacity", "0");
    layer.paths.forEach((p, k) => {
      const path = svgNode("path", { d: p.d, fill: fill(op, p, k), opacity: op.opacity });
      if (preview) path.dataset.path = k;
      container.append(path);
    });
    result.append(container);
  }
  return result;
}

function showSVG(layers, index) {
  drawing.replaceChildren(scene(layers, index, true));
  drawing.hidden = false;
  $("loading").hidden = true;
  video.hidden = true;
  $("format").textContent = solo ? "SVG · 单层" : "SVG";
}

function pending(message) {
  video.hidden = drawing.hidden = true;
  $("loading").textContent = message;
  $("loading").hidden = false;
}

function activity() {
  for (const button of document.querySelectorAll("#views button"))
    button.setAttribute("aria-pressed", String(button.dataset.mode === mode));
  $("stages").dataset.mode = mode;
  $("solo").setAttribute("aria-pressed", String(solo));
  $("play").replaceChildren(icon(playing ? "pause" : "play"));
  $("play").setAttribute("aria-label", playing ? "暂停" : "播放");
  $("hint").textContent = playing ? "空格暂停 · 暂停后可编辑" : "空格播放 · ← → 逐帧";
  $("exportFrame").disabled = !current || playing;
  $("solo").disabled = !current || playing || (!solo && !selected);
  $("inspector").inert = !current || playing || !activeLayer();
}

function layout() {
  if (!reel) return;
  const box = $("viewport");
  const vertical = matchMedia("(max-width:650px)").matches;
  const stacked = vertical && mode === "both", paired = !vertical && mode === "both";
  const w = (box.clientWidth - (paired ? 38 : 26)) / (paired ? 2 : 1);
  const h = (box.clientHeight - (stacked ? 93 : 64)) / (stacked ? 2 : 1);
  const size = Math.max(80, Math.floor(Math.min(w, h * reel.width / reel.height)));
  $("stages").style.setProperty("--figure", Math.round(size * Number($("zoom").value)) + "px");
}

function updatePosition(i, scroll = true) {
  frame = i;
  $("position").value = i + 1;
  $("now").textContent = clock(pts[i]);
  $("ruler").setAttribute("aria-valuenow", i + 1);
  const index = reel.shots.findIndex(s => s.start <= i && i <= s.end);
  if (index !== shotIndex) {
    shotIndex = index;
    $("shot").value = index;
    $("shotName").textContent = "镜头 " + pad(index + 1) + " / " + pad(reel.shots.length);
    $("shots").querySelector(".active")?.classList.remove("active");
    $("shots").children[index]?.classList.add("active");
  }
  $("prevShot").disabled = index < 1;
  $("nextShot").disabled = index === reel.shots.length - 1;
  $("prev").disabled = i === 0;
  $("next").disabled = i === count - 1;
  const fraction = pts[i] / duration;
  $("needle").style.left = fraction * 100 + "%";
  const strip = $("strip"), pos = $("ruler").clientWidth * fraction;
  if (scroll && (pos < strip.scrollLeft || pos > strip.scrollLeft + strip.clientWidth - 6))
    strip.scrollLeft = Math.max(0, pos - strip.clientWidth * .15);
}

function halt() {
  sequence++;
  playing = false;
  cancelAnimationFrame(animation);
  if (callback != null) master?.cancelVideoFrameCallback?.(callback);
  callback = null;
  for (const el of [video, original]) {
    el.onended = null;
    el.pause();
    el.muted = true;
  }
  master = null;
}

function alignSource(i) {
  if (mode === "vector") return;
  const t = center(i);
  if (original.readyState >= 2 && !original.seeking && frameAt(original.currentTime) === i) {
    original.style.visibility = "";
    return;
  }
  original.style.visibility = "hidden";
  original.currentTime = t;
}

function sourceReady() {
  if (playing || (!original.seeking && frameAt(original.currentTime) === frame))
    original.style.visibility = "";
}

async function jump(i, scroll = true) {
  halt();
  const generation = sequence;
  i = clamp(i, 0, count - 1);
  current = null;
  pathIndex = -1;
  merging = null;
  updatePosition(i, scroll);
  alignSource(i);
  activity();
  if (!cache.has(i)) {
    pending("正在载入第 " + (i + 1) + " 帧…");
    $("layers").replaceChildren(node("div", "empty", "读取图层…"));
    $("count").textContent = "—";
  }
  try {
    const layers = await getFrame(i);
    if (generation !== sequence || playing) return;
    current = layers;
    if (!activeLayer() && !following) {
      if (!solo) {
        selected = layers.at(-1)?.id;
        followGarment();
      }
      else if (!layers.length) selected = null;
    }
    if (scope === "custom" && (i + 1 < Number($("from").value) || i + 1 > Number($("until").value)))
      scope = "frame";
    refresh();
    warm(i);
    if (i > 0) getFrame(i - 1).catch(() => {});
  } catch (err) {
    if (generation !== sequence) return;
    pending("这一帧暂时不可用，请重新定位");
    issue(err);
  }
}

function syncAudio() {
  for (const el of [video, original]) {
    el.muted = !(el === master && sound);
    el.playbackRate = Number($("speed").value);
  }
  $("sound").replaceChildren(icon(sound ? "sound" : "mute"));
  $("sound").setAttribute("aria-pressed", String(sound));
}

function play(clip = null) {
  if (playing) return jump(frame);
  halt();
  const generation = sequence;
  const start = clip ? clip.start : frame === count - 1 ? 0 : frame;
  const end = clip ? clip.end : count - 1;
  // Use the original vector replay for frames with no effective edits.
  // Always evaluate changed exposures, and never display a cached MP4 in solo mode.
  const needsDrawing = i => mode !== "original" && (solo || edits.some(e =>
    e.start <= i && i <= e.end && (!e.track || trackFor(e.id, i)?.key === e.track)));
  const live = needsDrawing(start);
  const bothMP4 = mode === "both" && !solo;
  playing = true;
  current = null;
  master = mode === "original" || (solo && mode === "both") ? original : video;
  const driver = master;
  const active = bothMP4 ? [driver, original] : [driver];
  updatePosition(start);
  $("layers").replaceChildren(node("div", "empty", "暂停后可选择当前帧图层"));
  $("count").textContent = "—";
  if (live) pending("准备逐帧矢量播放…");
  else {
    video.hidden = false;
    drawing.hidden = $("loading").hidden = true;
    $("format").textContent = "MP4 · 初始渲染";
  }
  original.style.visibility = "";
  activity();
  syncAudio();
  let shown = -1;
  function fail(error) {
    if (sequence !== generation) return;
    jump(frame);
    notify("播放中断，已回到逐帧模式。" + (error?.message || ""), true);
  }
  function loop(_, metadata) {
    if (sequence !== generation) return;
    if (driver.ended || driver.currentTime >= boundary(end + 1)) return jump(end);
    const index = clamp(frameAt(metadata?.mediaTime ?? driver.currentTime), start, end);
    if (index !== shown) {
      const changed = needsDrawing(index);
      if (changed && !cache.has(index)) {
        active.forEach(el => el.pause());
        pending("读取矢量帧…");
        getFrame(index).then(() => {
          if (generation !== sequence) return;
          active.forEach(el => el.currentTime = center(index));
          Promise.all(active.map(el => el.play())).then(loop).catch(fail);
        }).catch(fail);
        return;
      }
      updatePosition(index);
      if (changed) {
        showSVG(cache.get(index), index);
        warm(index, Math.min(10, end - index));
      } else {
        video.hidden = false;
        drawing.hidden = $("loading").hidden = true;
        $("format").textContent = "MP4 · 初始渲染";
        for (let i = index + 1; i <= Math.min(end, index + 8); ++i)
          if (needsDrawing(i) && requests.size < 5) getFrame(i).catch(() => {});
      }
      shown = index;
      if (bothMP4 && !original.seeking && Math.abs(original.currentTime - driver.currentTime) >
          Math.max(.04, 1.5 * (boundary(index + 1) - pts[index]))) {
        original.currentTime = driver.currentTime;
      }
    }
    // A hidden video can keep audio time without presenting frames to the compositor.
    if (driver.requestVideoFrameCallback && !driver.hidden) callback = driver.requestVideoFrameCallback(loop);
    else animation = requestAnimationFrame(loop);
  }
  driver.onended = () => { if (generation === sequence) jump(end); };
  for (const el of active) el.currentTime = pts[start];
  if (live) warm(start, 9);
  Promise.all(active.map(el => el.play())).then(loop).catch(fail);
}

function view(next) {
  const resume = playing;
  mode = next;
  if (mode === "original") solo = false;
  layout();
  const loading = jump(frame);
  const request = sequence;
  loading.then(() => { if (resume && request === sequence && !playing) play(); });
}

function followGarment() {
  if (!selected || selected !== reel.garment?.id || !followable(selected)) return;
  scope = "track";
  following = groupTracks([followable(selected)]);
  objectPaint = "tint";
  pathIndex = -1;
}

function selectLayer(id, path = -1) {
  const release = following && !following.members.includes(trackFor(id));
  if (release) {
    scope = "frame";
    following = null;
    notify("已切换对象，编辑范围恢复为当前帧。");
  }
  selected = id;
  pathIndex = path;
  followGarment();
  if (mode === "original") {
    mode = "both";
    layout();
  }
  refresh();
  $("layers").querySelector(".active")?.scrollIntoView({ block: "nearest" });
  return !release;
}

function listLayers() {
  $("count").textContent = current.length;
  const rows = [...current].reverse().map(layer => {
    const state = lookup(layer.id);
    const row = node("div", "layer" + (state.visible ? "" : " off") +
      (activeLayer() === layer ? " active" : "") + (state.start === undefined ? "" : " modified"));
    const eye = node("button", "icon");
    eye.title = (state.visible ? "隐藏" : "显示") + layer.name;
    eye.setAttribute("aria-label", eye.title);
    eye.append(icon(state.visible ? "eye" : "hide"));
    eye.onclick = () => {
      if (following && !following.members.includes(trackFor(layer.id))) {
        selectLayer(layer.id);
        return;
      }
      selected = layer.id;
      pathIndex = -1;
      if (!following && scope === "frame") followGarment();
      edit({ visible: !state.visible });
    };
    const pick = node("button", "pick");
    const colors = [...new Set(layer.paths.map((p, k) => fill(state, p, k)))].slice(0, 3);
    const chip = node("span", "chip");
    chip.style.background = colors.length > 1 ? "linear-gradient(125deg," + colors.join(",") + ")" : colors[0];
    pick.title = layer.name + " · " + layer.paths.length + " 条路径";
    pick.append(chip, node("span", "name", layer.name));
    const track = followable(layer.id);
    if (track) {
      pick.title += " · 候选轨迹 " + track.key + " 命中 " + track.hits + " 帧";
      pick.append(node("small", "exposures", track.hits + " 帧"));
    }
    pick.onclick = () => selectLayer(layer.id);
    row.append(eye, pick);
    return row;
  });
  $("layers").replaceChildren(...rows);
  if (following && !activeLayer()) {
    const note = node("div", "note missing", "本帧未命中所选对象，已跳过。");
    const back = node("button", "", "返回命中帧");
    back.onclick = () => {
      const index = following.runs.flatMap(run => [run.start, run.end])
        .reduce((a, b) => Math.abs(a - frame) <= Math.abs(b - frame) ? a : b);
      jump(index);
    };
    const release = node("button", "", "退出跟随");
    release.onclick = () => { solo = false; selectLayer(current.at(-1)?.id); };
    note.append(node("br"), back, release);
    $("layers").prepend(note);
    $("layers").scrollTop = 0;
  } else if (solo && !activeLayer())
    $("layers").prepend(node("div", "note", "本帧没有所选分类。选择另一层或退出单层查看。"));
}

function range() {
  if (following) return following;
  if (scope === "shot") return reel.shots[shotIndex];
  if (scope === "custom") return { start: Number($("from").value) - 1, end: Number($("until").value) - 1 };
  return { start: frame, end: frame };
}

function hits(id, start, end) {
  let total = 0;
  for (let i = start; i <= end; i++)
    if (!reel.frames || reel.frames[i].paints[id] > 0) total++;
  return total;
}

function rangeUI() {
  otherRuns();
  const available = followable(selected);
  $("follow").disabled = !available && !following;
  $("follow").title = available ? "更改参数后仅应用到这条候选轨迹的命中帧" : "当前图层没有连续可用的候选轨迹";
  for (const button of $("scopes").children)
    button.setAttribute("aria-pressed", String(button.dataset.scope === scope));
  $("bounds").hidden = scope !== "custom";
  $("apply").hidden = scope === "frame" || !activeLayer() || (following && selected === reel.garment?.id);
  $("runTrack").hidden = !following || !activeLayer();
  $("apply").textContent = following ? "将当前参数应用到该对象" : "应用当前图层参数到所选范围";
  const { start, end } = range();
  $("rangeLabel").textContent = start === end ? "第 " + (start + 1) + " 帧" : (start + 1) + " – " + (end + 1) + " 帧";
  const note = $("scopeNote");
  note.classList.toggle("tracked", Boolean(following));
  if (following) {
    $("rangeLabel").textContent += " · 命中 " + following.hits;
    const gaps = end - start + 1 - following.hits;
    note.textContent = selected === reel.garment?.id
      ? "样片已关联 " + following.runs.length + " 段可见上衣，含片尾喝水镜头。跳过 " + gaps + " 帧。"
      : following.members.length + " 段候选轨迹 · 跳过 " + gaps + " 帧。修改参数即生效，请单层播放核对。";
  } else if (scope === "frame") {
    note.textContent = available
      ? "选「跟随对象」可一起编辑候选轨迹中的 " + available.hits + " 帧。"
      : "当前帧的更改不会自动传播。";
  } else {
    $("rangeLabel").textContent += " · 命中 " + hits(selected, start, end);
    note.textContent = "按分类应用到命中帧，不保证跨帧是同一对象。";
  }
  const info = reel.frames?.[frame]?.completion;
  $("completion").hidden = !info || !(info.observed + info.estimated);
  if (!$("completion").hidden) {
    $("completion").textContent = "本帧补全 · 观测 " + info.observed.toLocaleString() +
      " 像素 · 估计 " + info.estimated.toLocaleString() + " 像素";
  }
  drawMarkers();
}

function controls() {
  rangeUI();
  const layer = activeLayer();
  const garment = layer?.effect === "fabric";
  $("x").closest(".row").hidden = garment;
  $("fabricTools").hidden = !garment || !following;
  if (!layer) {
    $("selected").textContent = following ? "本帧未命中" : "未选择图层";
    $("colorNote").textContent = "";
    $("paint").replaceChildren();
    for (const id of ["x", "y", "percent"]) $(id).value = "";
    return;
  }
  const op = lookup(selected);
  $("selected").textContent = layer.name;
  $("x").value = op.x;
  $("y").value = op.y;
  $("alpha").value = $("percent").value = Math.round(op.opacity * 100);
  if (scope !== "frame" || pathIndex >= layer.paths.length || layer.paths.length < 2) pathIndex = -1;
  const multi = !garment && layer.paths.length > 1;
  if (garment) pathIndex = -1;
  const options = following
    ? [new Option("保留明暗", "tint"), new Option("纯色覆盖", "flat")]
    : [new Option(multi ? "整层填色" : "填充色", "-1")];
  if (multi && scope === "frame")
    layer.paths.forEach((p, k) => options.push(new Option("路径 " + (k + 1) + " · " + fill(op, p, k), String(k))));
  $("paint").replaceChildren(...options);
  $("paint").value = following ? objectPaint : pathIndex;
  $("paint").disabled = options.length === 1;
  const k = Math.max(pathIndex, 0);
  $("color").value = following && objectPaint === "tint" && op.tint
    ? op.tint : layer.paths[k] ? fill(op, layer.paths[k], k) : "#ffffff";
  $("color").title = $("color").value;
  $("colorNote").textContent = garment
    ? "原位换色 · 只调整可见衣料。选「保留明暗」可保留闪白。"
    : following
    ? (objectPaint === "tint" ? "选色时保留明暗与灰阶。纯灰对象可选纯色覆盖。" : "选色会覆盖对象的全部路径，包括高光和阴影。")
    : !multi ? "" : pathIndex < 0
    ? "整层改色会覆盖 " + layer.paths.length + " 条路径。" + (scope === "frame" ? "也可点选单条路径。" : "")
    : "单条路径的改色仅应用于这一帧。";
}

function refresh() {
  activity();
  if (!current || playing) return;
  listLayers();
  controls();
  showSVG(current, frame);
}

function historyUI() {
  $("undo").disabled = !undo.length;
  $("redo").disabled = !redo.length;
  $("editCount").textContent = edits.length;
  $("editCount").classList.toggle("dirty", saved !== edits);
  $("clear").disabled = !edits.length;
  drawMarkers();
}

function replace(next, merge = null) {
  if (next.length > 1000 || new Blob([JSON.stringify(record(next))]).size > limit) {
    notify("已达编辑记录上限，请先保存记录。", true);
    return false;
  }
  if (!merge || merge !== merging) {
    undo.push(edits);
    if (undo.length > historySize) undo.shift();
  }
  merging = merge;
  redo = [];
  edits = next;
  historyUI();
  return true;
}

function edit(change, merge = null) {
  if (!activeLayer() || playing) return;
  const { start, end } = range();
  if (!Number.isInteger(start) || !Number.isInteger(end) || start < 0 ||
      end >= count || start > frame || end < frame) {
    notify("范围需位于片内，并包含当前帧。", true);
    return;
  }
  const state = { ...lookup(selected), ...change, start, end };
  delete state.track;
  if (!state.tint) delete state.tint;
  if (scope !== "frame" || !state.colors || !Object.keys(state.colors).length) delete state.colors;
  const changes = following ? following.members.map(t => ({
    ...state, start: t.start, end: t.end, track: t.key
  })) : [state];
  const tail = edits.slice(-changes.length);
  const collapse = tail.length === changes.length && tail.every((last, i) =>
    last.id === selected && last.start === changes[i].start && last.end === changes[i].end &&
    last.track === changes[i].track);
  if (replace([...(collapse ? edits.slice(0, -changes.length) : edits), ...changes], merge)) {
    if (merge) showSVG(current, frame);
    else refresh();
  }
}

function recolor(color) {
  const op = lookup(selected);
  if (following && objectPaint === "tint") edit({ tint: color, color: null, colors: null });
  else if (pathIndex < 0) edit({ color, colors: null, tint: null });
  else {
    const colors = { ...op.colors };
    if (color) colors[pathIndex] = color;
    else if (op.color || op.tint) colors[pathIndex] = activeLayer().paths[pathIndex].color;
    else delete colors[pathIndex];
    edit({ colors });
  }
}

function travel(backward) {
  const take = backward ? undo : redo, give = backward ? redo : undo;
  if (!take.length) return;
  give.push(edits);
  edits = take.pop();
  merging = null;
  historyUI();
  if (playing || !current) jump(frame);
  else refresh();
}

function span(el, start, end) {
  el.style.left = 100 * pts[start] / duration + "%";
  el.style.width = "max(2px," + (100 * (boundary(end + 1) - pts[start]) / duration) + "%)";
}

function drawMarkers() {
  if (!reel) return;
  const markers = [], drawn = new Set();
  function add(item, track, cls) {
    for (const { start, end } of track?.runs || [item]) {
      const bar = node("span", track ? (cls + " track").trim() : cls);
      span(bar, start, end);
      bar.title = (track?.key || item.id || "范围") + " · " + (start + 1) + " – " + (end + 1);
      markers.push(bar);
    }
  }
  for (const edit of edits) {
    if (edit.track && drawn.has(edit.track)) continue;
    if (edit.track) drawn.add(edit.track);
    add(edit, tracks.get(edit.track), "");
  }
  if (scope !== "frame") add(range(), following, "area");
  $("markers").replaceChildren(...markers);
}

let filmVersion = 0;
async function filmstrip() {
  const version = ++filmVersion;
  const canvas = $("film"), ctx = canvas.getContext("2d");
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w || !h) return;
  const n = Math.min(count, 100, Math.max(1, Math.round(w / (h * reel.width / reel.height))));
  canvas.width = Math.min(w * 1.5, 10000);
  canvas.height = Math.round(h * canvas.width / w);
  const width = canvas.width / n;
  const size = Math.max(width / reel.width, canvas.height / reel.height);
  const render = async k => {
    const index = frameAt((k + .5) * duration / n);
    try {
      const layers = await getFrame(index);
      if (version !== filmVersion) return;
      ctx.save();
      ctx.beginPath();
      ctx.rect(k * width, 0, width, canvas.height);
      ctx.clip();
      ctx.translate(width * (k + .5) - size * reel.width / 2, (canvas.height - size * reel.height) / 2);
      ctx.scale(size, size);
      for (const layer of layers) if (layer.effect !== "fabric") for (const path of layer.paths) {
        ctx.fillStyle = path.color;
        ctx.fill(new Path2D(path.d));
      }
      ctx.restore();
    } catch { /* The time ruler stays usable even without a thumbnail. */ }
  };
  for (let k = 0; k < n && version === filmVersion; k += 2) {
    await Promise.all(k + 1 < n ? [render(k), render(k + 1)] : [render(k)]);
    await new Promise(resolve => setTimeout(resolve, playing ? 75 : 5));
  }
}

let filmTimer;
function timeline() {
  if (!reel) return;
  const factor = Number($("scale").value);
  $("ruler").style.width = factor * 100 + "%";
  $("less").disabled = factor === 1;
  $("more").disabled = factor === 16;
  const w = $("ruler").clientWidth;
  const desired = duration * 96 / w;
  const step = [.01,.02,.05,.1,.2,.5,1,2,5,10,15,20,30,60,120,300].find(v => v >= desired) || 600;
  const ticks = [];
  for (let k = 0; k * step < duration; k++) {
    const label = node("span", "", clock(k * step, step < 1));
    label.style.left = k * step / duration * 100 + "%";
    ticks.push(label);
  }
  $("ticks").replaceChildren(...ticks);
  $("shots").replaceChildren(...reel.shots.map(({start,end}, i) => {
    const mark = node("div", "shot" + (i === shotIndex ? " active" : ""));
    span(mark, start, end);
    mark.title = "镜头 " + pad(i + 1) + " · " + clock(pts[start]) + " – " + clock(boundary(end + 1));
    if ((boundary(end + 1) - pts[start]) * w / duration > 38) {
      const link = node("span", "", pad(i + 1));
      link.dataset.start = start;
      mark.append(link);
    }
    return mark;
  }));
  $("strip").scrollLeft = frame ? w * pts[frame] / duration - $("strip").clientWidth / 2 : 0;
  drawMarkers();
  clearTimeout(filmTimer);
  filmTimer = setTimeout(filmstrip, 110);
}

function record(items = edits) {
  return { schema: "svm-reel-edits/1", project: reel.id, edits: items };
}

function validateRecord(input) {
  if (!input || Object.keys(input).length !== 3 || input?.schema !== "svm-reel-edits/1" || input.project !== reel.id ||
      !Array.isArray(input.edits) || input.edits.length > 1000)
    throw new Error("编辑文件不属于本工程或超出记录上限。");
  const keys = new Set("id start end x y opacity visible color colors track tint".split(" "));
  return input.edits.map(e => {
    if (!e || Object.keys(e).some(k => !keys.has(k)) || typeof e.id !== "string" || !/^[a-z][a-z0-9]{0,40}$/.test(e.id) ||
        ![e.start,e.end,e.x,e.y].every(Number.isInteger) ||
        e.start < 0 || e.end >= count || e.start > e.end ||
        Math.abs(e.x) > reel.width || Math.abs(e.y) > reel.height ||
        typeof e.visible !== "boolean" || !Number.isFinite(e.opacity) ||
        e.opacity < 0 || e.opacity > 1 || !(e.color === null || hex(e.color)))
      throw new Error("编辑文件包含无效图层参数。");
    if (e.id === reel.garment?.id && (e.x || e.y || "colors" in e))
      throw new Error("上衣换色仅支持原位整层着色。");
    if (!hits(e.id, e.start, e.end)) throw new Error("记录范围内不存在指定分类。");
    if ("track" in e) {
      const t = tracks.get(e.track);
      if (!t || t.hits < 2 || t.id !== e.id || t.start !== e.start || t.end !== e.end || "colors" in e)
        throw new Error("编辑记录与候选轨迹的对象、范围或填色不符。");
    }
    if ("tint" in e && (!hex(e.tint) || e.color !== null))
      throw new Error("对象着色无效，不能同时指定整层填色。");
    if ("colors" in e && (!e.colors || typeof e.colors !== "object" ||
        Array.isArray(e.colors) || Object.entries(e.colors).some(([k,c]) =>
          e.start !== e.end || !/^(0|[1-9][0-9]{0,3})$/.test(k) || !hex(c) ||
          (reel.frames && Number(k) >= (reel.frames[e.start].paints[e.id] || 0)))))
      throw new Error("路径填色只能指向单帧内的有效路径。");
    return e;
  });
}

function download(name, data, type) {
  const link = node("a");
  link.href = URL.createObjectURL(new Blob([data], { type }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}

async function render(composite = false) {
  const version = edits;
  const op = version[0];
  if (composite && (version.length !== 1 || op.id !== reel.garment?.id ||
      !op.tint || op.track !== reel.garment.track || !op.visible || op.opacity !== 1)) {
    notify("原片换色只支持一条「跟随对象」上衣记录，请用保留明暗、100% 不透明度。", true);
    return;
  }
  $("composite").disabled = $("render").disabled = true;
  $("job").hidden = $("progress").hidden = false;
  $("download").hidden = $("dismiss").hidden = true;
  $("jobText").textContent = "准备渲染整片…";
  $("progress").value = 0;
  try {
    const { job } = await json("/export", {
      method: "POST", headers: { "Content-Type": "application/json", "X-SVM-Editor-Request": "1" },
      body: JSON.stringify(composite ? { composite: record(version) } : record(version))
    });
    for (;;) {
      await new Promise(resolve => setTimeout(resolve, 1100));
      const data = await json("/jobs/" + encodeURIComponent(job));
      if (data.state === "done") {
        const url = new URL(data.url, location.href);
        if (url.origin !== location.origin || !url.pathname.endsWith(".mp4"))
          throw new Error("渲染结果地址无效。");
        $("download").href = url.href;
        $("download").hidden = false;
        $("jobText").textContent = version === edits ? "整片渲染完成" : "导出完成，未包含后续编辑";
        return;
      }
      if (data.state !== "running") throw new Error(data.error || "导出失败。");
      $("progress").value = data.progress;
      $("jobText").textContent = "正在渲染整片 " + Math.floor(data.progress * 100) + "%";
    }
  } catch (err) {
    $("jobText").textContent = err.message;
  } finally {
    $("progress").hidden = true;
    $("dismiss").hidden = $("composite").disabled = $("render").disabled = false;
  }
}

$("dismiss").onclick = () => $("job").hidden = true;
$("render").onclick = () => render();
$("composite").onclick = () => render(true);
$("exportFrame").onclick = () => {
  if (!current) return;
  const svg = new XMLSerializer().serializeToString(scene(current, frame, false));
  download("frame-" + String(frame + 1).padStart(5, "0") + ".svg", svg, "image/svg+xml");
  if (solo) notify("已导出当前帧的全部可见图层，单层查看仅影响预览。");
};
$("save").onclick = () => {
  download("svm-" + reel.id.slice(0, 8) + "-edits.json", JSON.stringify(record()), "application/json");
  saved = edits;
  historyUI();
};
$("open").onclick = () => $("file").click();
$("file").onchange = async event => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  try {
    if (file.size > limit) throw new Error("记录文件不能超过 1 MiB。");
    const incoming = validateRecord(JSON.parse(await file.text()));
    if (!replace(incoming)) return;
    saved = edits;
    historyUI();
    notify("已载入 " + incoming.length + " 条记录，可撤销。");
    jump(frame);
  } catch (err) { issue(err); }
};
$("clear").onclick = () => {
  replace([]);
  notify("已清除编辑，可撤销。");
  jump(frame);
};
$("undo").onclick = () => travel(true);
$("redo").onclick = () => travel(false);
$("reset").onclick = () => { edit({ ...defaults(selected), colors: null, tint: null }); };
$("apply").onclick = () => edit({});
$("solo").onclick = () => {
  solo = !solo;
  if (solo && mode === "original") mode = "both";
  layout();
  refresh();
};
$("paint").onchange = () => {
  if (following) objectPaint = $("paint").value;
  else pathIndex = Number($("paint").value);
  controls();
};
$("color").onchange = () => recolor($("color").value);
$("nextLook").onclick = () => {
  if (!following || playing || selected !== reel.garment?.id) return;
  const run = following.runs.find(item => item.start > frame) || following.runs[0];
  jump(Math.floor((run.start + run.end) / 2));
};
$("tryShirt").onclick = () => {
  if (selected !== reel.garment?.id || !following || !activeLayer()) return;
  objectPaint = "tint";
  edit({ tint: reel.garment.swatch, color: null, colors: null, visible: true, opacity: 1 });
};
$("restoreColor").onclick = () => recolor(null);
for (const key of ["x","y"]) {
  $(key).onchange = () => {
    const max = key === "x" ? reel.width : reel.height;
    edit({ [key]: clamp(Math.round(Number($(key).value)), -max, max) });
  };
}
$("alpha").oninput = () => {
  $("percent").value = $("alpha").value;
  edit({ opacity: Number($("alpha").value) / 100 }, "alpha");
};
$("alpha").onchange = () => { merging = null; refresh(); };
$("percent").onchange = () => edit({ opacity: clamp(Number($("percent").value), 0, 100) / 100 });
for (const el of $("scopes").children) el.onclick = () => {
  if (!activeLayer() || playing) return;
  if (el.dataset.scope === "track" && !followable(selected)) return;
  scope = el.dataset.scope;
  following = scope === "track" ? groupTracks([followable(selected)]) : null;
  if (following) objectPaint = "tint";
  merging = null;
  if (scope === "custom") {
    $("from").value = frame + 1;
    $("until").value = reel.shots[shotIndex].end + 1;
  }
  controls();
  if (solo) showSVG(current, frame);
};
for (const key of ["from","until"]) $(key).onchange = () => {
  $(key).value = clamp(Math.round(Number($(key).value)), key === "from" ? 1 : frame + 1,
    key === "from" ? frame + 1 : count);
  rangeUI();
};

let drag;
drawing.onpointerdown = e => {
  const group = e.target.closest("[data-layer]");
  if (!group || playing || !current || e.button !== 0) return;
  e.preventDefault();
  if (!selectLayer(group.dataset.layer, Number(e.target.dataset.path))) return;
  if (selected === reel.garment?.id) return;
  const op = lookup(selected);
  drag = { left: e.clientX, top: e.clientY, x: op.x, y: op.y, scale: reel.width / drawing.clientWidth };
  drawing.setPointerCapture(e.pointerId);
};
drawing.onpointermove = e => {
  if (!drag || !drawing.hasPointerCapture(e.pointerId)) return;
  const x = clamp(drag.x + Math.round((e.clientX - drag.left) * drag.scale), -reel.width, reel.width);
  const y = clamp(drag.y + Math.round((e.clientY - drag.top) * drag.scale), -reel.height, reel.height);
  if (x === Number($("x").value) && y === Number($("y").value)) return;
  edit({ x, y }, "drag");
  $("x").value = x;
  $("y").value = y;
};
drawing.onlostpointercapture = () => { drag = null; merging = null; refresh(); };

function seek(e) {
  const box = $("ruler").getBoundingClientRect();
  const i = frameAt((e.clientX - box.left) / box.width * duration);
  if (i !== frame || playing || !current) jump(i, false);
}
$("ruler").onpointerdown = e => {
  if (e.button !== 0) return;
  if (e.target.dataset.start !== undefined) return jump(Number(e.target.dataset.start));
  $("ruler").setPointerCapture(e.pointerId);
  seek(e);
};
$("ruler").onpointermove = e => {
  if ($("ruler").hasPointerCapture(e.pointerId)) seek(e);
};
$("scale").oninput = timeline;
$("less").onclick = () => { $("scale").stepDown(); timeline(); };
$("more").onclick = () => { $("scale").stepUp(); timeline(); };
$("shot").onchange = () => jump(reel.shots[Number($("shot").value)].start);
$("position").onchange = () => jump(Math.round(Number($("position").value)) - 1);
$("prevShot").onclick = () => jump(reel.shots[Math.max(0, shotIndex - 1)].start);
$("nextShot").onclick = () => jump(reel.shots[Math.min(reel.shots.length - 1, shotIndex + 1)].start);
$("prev").onclick = () => jump(frame - 1);
$("next").onclick = () => jump(frame + 1);
$("play").onclick = () => play();
$("runTrack").onclick = () => {
  if (!following || playing) return;
  if (mode === "original") { mode = "both"; layout(); }
  play(following);
};
$("speed").onchange = syncAudio;
$("sound").onclick = () => { sound = !sound; syncAudio(); };
original.onseeked = original.onloadeddata = sourceReady;
$("zoom").onchange = () => {
  layout();
  const box = $("viewport");
  box.scrollLeft = (box.scrollWidth - box.clientWidth) / 2;
  box.scrollTop = (box.scrollHeight - box.clientHeight) / 2;
};
$("fullscreen").onclick = async () => {
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await document.documentElement.requestFullscreen();
  } catch { notify("当前窗口无法全屏。", true); }
};
for (const button of $("views").children) button.onclick = () => view(button.dataset.mode);
document.addEventListener("click", e => {
  for (const details of document.querySelectorAll("details[open]")) {
    if (!details.contains(e.target) || e.target.closest(".menu")) details.open = false;
  }
});
document.addEventListener("keydown", e => {
  if (e.key === "Escape") document.querySelectorAll("details").forEach(el => el.open = false);
  if (!reel || e.target.matches("input,select,textarea") || e.altKey) return;
  if (e.ctrlKey || e.metaKey) {
    if (e.key.toLowerCase() === "z") { e.preventDefault(); travel(!e.shiftKey); }
    return;
  }
  if (e.code === "Space") { e.preventDefault(); if (!e.repeat) play(); }
  if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
    e.preventDefault();
    const key = (e.key === "ArrowLeft" ? "prev" : "next") + (e.shiftKey ? "Shot" : "");
    $(key).click();
  }
});
window.addEventListener("beforeunload", e => {
  if (saved !== edits) { e.preventDefault(); e.returnValue = true; }
});

async function init() {
  document.querySelectorAll("header details").forEach(el => el.inert = true);
  const data = await json("/reel.json");
  if (data.schema !== "svm-vector-reel/1" || !Array.isArray(data.pts) || !data.pts.length ||
      !Array.isArray(data.shots) || !data.shots.length || data.pts.some((v,i) =>
        !Number.isFinite(v) || (i && v <= data.pts[i-1])) || !(data.duration > data.pts.at(-1)) ||
      data.shots.some((s,i) => s.start !== (i ? data.shots[i-1].end + 1 : 0) || s.end < s.start) ||
      data.shots.at(-1).end !== data.pts.length - 1)
    throw new Error("工程帧时间或镜头范围不完整。");
  if (data.garment && !hex(data.garment.swatch)) throw new Error("无效衣料预设。");
  reel = data;
  $("composite").hidden = reel.garment?.profile !== "power-visible-fabric/1";
  pts = data.pts;
  count = pts.length;
  duration = data.duration;
  indexTracks();
  original.preload = "auto";
  original.src = "/source.mp4";
  video.src = "/vector.mp4";
  $("title").textContent = reel.title || "未命名矢量工程";
  $("title").title = $("title").textContent;
  $("metadata").textContent = reel.width + " × " + reel.height + "   ·   " +
    Number(reel.fps.toFixed(2)) + " fps   ·   " + count + " 帧";
  $("sourceSize").textContent = reel.sourceWidth + " × " + reel.sourceHeight;
  $("stages").style.setProperty("--ratio", reel.width + "/" + reel.height);
  $("frames").textContent = "/ " + count;
  $("total").textContent = "/ " + clock(duration);
  $("position").max = $("from").max = $("until").max = count;
  $("ruler").setAttribute("aria-valuemax", count);
  $("shot").replaceChildren(...reel.shots.map((shot, i) =>
    new Option("镜头 " + pad(i + 1) + "  ·  " + clock(pts[shot.start]), String(i))));
  $("sound").disabled = !reel.audio;
  $("sound").title = reel.audio ? "切换声音" : "本片没有音轨";
  $("workspace").inert = false;
  document.querySelectorAll("header details").forEach(el => el.inert = false);
  historyUI();
  layout();
  timeline();
  new ResizeObserver(layout).observe($("viewport"));
  new ResizeObserver(timeline).observe($("strip"));
  $("status").hidden = true;
  const params = new URLSearchParams(location.search);
  const start = clamp((Number.parseInt(params.get("frame"), 10) || 1) - 1, 0, count - 1);
  const layer = params.get("layer");
  if (reel.frames?.[start]?.paints?.[layer] > 0) selected = layer;
  if (selected === layer && layer === reel.garment?.id) {
    frame = start;
    followGarment();
  }
  await jump(start);
  if (selected === layer) $("layers").querySelector(".active")?.scrollIntoView({ block: "nearest" });
}

init().catch(err => notify("工程载入失败。" + err.message, true, true));
