/* EASY SCAN — 360° viewpoints inside the site viewer.
   data-panos points to a JSON list exported from the Blender scene: position in model
   space (p), the panorama's rotation as set on the Blender world (r, XYZ euler in
   degrees), the image (img) and a thumbnail (t).
   The camera stands still in the chosen point and only looks around. The photo replaces
   sky and ground (the caller keeps the terrain as an invisible mask), or can be switched
   off to see the scan from the same spot. Menu: mode switch, thumbnail strip, map, markers. */
import * as THREE from "three";

const rad = Math.PI / 180;
const R = 500; // panorama sphere radius, well inside the camera far plane
const SVG = "http://www.w3.org/2000/svg";

/* sphere in Blender's equirectangular lookup space: u = 0.5 is +X, u grows clockwise */
function sphere(nu = 96, nv = 48) {
  const pos = [], uv = [], idx = [];
  for (let j = 0; j <= nv; j++) {
    const th = (1 - j / nv) * Math.PI;
    for (let i = 0; i <= nu; i++) {
      const phi = (0.5 - i / nu) * 2 * Math.PI;
      pos.push(R * Math.sin(th) * Math.cos(phi), R * Math.sin(th) * Math.sin(phi), R * Math.cos(th));
      uv.push(i / nu, j / nv);
    }
  }
  for (let j = 0; j < nv; j++) for (let i = 0; i < nu; i++) {
    const a = j * (nu + 1) + i, b = a + nu + 1;
    idx.push(a, a + 1, b, b, a + 1, b + 1);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  return g;
}

const el = (tag, cls, parent) => { const n = document.createElement(tag); if (cls) n.className = cls; if (tag === "button") n.type = "button"; if (parent) parent.appendChild(n); return n; };
const svg = (tag, attrs, parent) => { const n = document.createElementNS(SVG, tag); for (const k in attrs) n.setAttribute(k, attrs[k]); if (parent) parent.appendChild(n); return n; };

export async function createPanos({ root, canvas, world, url, t, start, outline, mapDown, toggle, photoToggle, lookAt, onChange }) {
  const points = await (await fetch(url)).json();
  const ui = root.querySelector(".viewer__ui");
  const cam = new THREE.PerspectiveCamera(75, 1, 0.1, 2000);
  const mat = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, depthTest: false, depthWrite: false, toneMapped: false });
  const ball = new THREE.Mesh(sphere(), mat);
  ball.renderOrder = -2; ball.frustumCulled = false; ball.visible = false; world.add(ball);
  // Blender lookup -> Blender world (inverse mapping rotation) -> glTF axes
  const toGltf = new THREE.Matrix4().set(1, 0, 0, 0, 0, 0, 1, 0, 0, -1, 0, 0, 0, 0, 0, 1);
  const orient = p => {
    const m = new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(p.r[0] * rad, p.r[1] * rad, p.r[2] * rad, "ZYX")).transpose();
    ball.quaternion.setFromRotationMatrix(toGltf.clone().multiply(m));
    ball.position.fromArray(p.p);
  };
  const where = i => new THREE.Vector3().fromArray(points[i].p).applyMatrix4(world.matrixWorld);

  let active = -1, wanted = -1, last = Math.max(0, points.findIndex(p => p.n === start)), yaw = 0, pitch = 0, show = true, photo = true;
  const cache = new Map(); // index -> texture, the last few only (each is ~32 MB on the GPU)
  const loader = new THREE.TextureLoader();
  const load = i => cache.has(i) ? Promise.resolve(cache.get(i)) : new Promise((ok, fail) => loader.load(points[i].img, tex => {
    tex.colorSpace = THREE.SRGBColorSpace; tex.generateMipmaps = false; tex.minFilter = THREE.LinearFilter; tex.wrapS = THREE.RepeatWrapping;
    cache.set(i, tex);
    for (const [k, old] of cache) { if (cache.size <= 3) break; if (k !== i && k !== active) { old.dispose(); cache.delete(k); } }
    ok(tex);
  }, undefined, fail));

  /* ---------- markers over the model ---------- */
  const layer = el("div", "vpano-dots"); ui.prepend(layer);
  const dots = points.map((p, i) => {
    const b = el("button", "vpano-dot", layer); b.textContent = p.n;
    b.setAttribute("aria-label", t("panoPoint", { n: p.n }));
    const peek = () => { if (!b.querySelector("img")) { const im = el("img", "", b); im.src = p.t; im.alt = ""; } };
    b.addEventListener("pointerenter", peek); b.addEventListener("focus", peek);
    b.onclick = () => open(i);
    return b;
  });

  /* ---------- 3D / 360° switch ---------- */
  const mode = el("div", "vpanel vmode", ui);
  const mModel = el("button", "vbtn is-on", mode); mModel.textContent = t("modeModel"); mModel.onclick = () => close();
  const mPano = el("button", "vbtn", mode); mPano.textContent = t("modePano"); mPano.onclick = () => { if (active < 0) open(last); };
  const marks = () => { mModel.classList.toggle("is-on", wanted < 0); mPano.classList.toggle("is-on", wanted >= 0);
    mModel.setAttribute("aria-pressed", wanted < 0); mPano.setAttribute("aria-pressed", wanted >= 0); };

  /* ---------- menu of viewpoints ---------- */
  const strip = el("div", "vpanel vpano-strip", ui);
  const arrow = (label, ch, d) => { const b = el("button", "vbtn vpano-arrow", strip); b.textContent = ch; b.title = label; b.setAttribute("aria-label", label); b.onclick = () => step(d); };
  arrow(t("panoPrev"), "‹", -1);
  const list = el("div", "vpano-list", strip);
  const thumbs = points.map((p, i) => {
    const b = el("button", "vpano-thumb", list); b.setAttribute("aria-label", t("panoPoint", { n: p.n }));
    const im = el("img", "", b); im.loading = "lazy"; im.src = p.t; im.alt = "";
    el("b", "", b).textContent = p.n;
    b.onclick = () => open(i);
    return b;
  });
  arrow(t("panoNext"), "›", 1);
  list.addEventListener("wheel", e => { if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) { list.scrollLeft += e.deltaY; e.preventDefault(); } }, { passive: false });

  /* ---------- map with the viewing direction ----------
     North-up, unless data-map-down names a point to put at the bottom (the lowest ground). */
  const map = el("div", "vpanel vpano-map", ui);
  const caption = el("p", "", map); caption.setAttribute("aria-live", "polite");
  const spots = points.map((p, i) => where(i));
  const all = spots.concat(outline);
  const mid = list => (Math.min(...list) + Math.max(...list)) / 2;
  const cx = mid(spots.map(v => v.x)), cz = mid(spots.map(v => v.z));
  const low = spots[points.findIndex(p => p.n === mapDown)];
  const turn = low ? Math.PI / 2 - Math.atan2(low.z - cz, low.x - cx) : 0; // clockwise on screen
  const turned = all.map(v => ({ x: cx + (v.x - cx) * Math.cos(turn) - (v.z - cz) * Math.sin(turn), z: cz + (v.x - cx) * Math.sin(turn) + (v.z - cz) * Math.cos(turn) }));
  const xs = turned.map(v => v.x), zs = turned.map(v => v.z);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), z0 = Math.min(...zs), z1 = Math.max(...zs), size = Math.max(x1 - x0, z1 - z0), pad = size * 0.07;
  const sheet = svg("svg", { viewBox: [x0 - pad, z0 - pad, x1 - x0 + 2 * pad, z1 - z0 + 2 * pad].join(" "), role: "group", "aria-label": t("panoMap") }, map);
  const north = svg("svg", { viewBox: "-16 -16 32 32", class: "vpano-map__north", "aria-hidden": "true" }, map);
  const needle = svg("g", { transform: "rotate(" + (turn / rad).toFixed(1) + ")" }, north);
  svg("path", { d: "M0 -7L4 5L0 2.5L-4 5Z" }, needle);
  // the letter rides past the arrow tip but stays upright
  svg("text", { x: 0, y: -8.5, "text-anchor": "middle", transform: "rotate(" + (-turn / rad).toFixed(1) + " 0 -11.5)" }, needle).textContent = "N";
  const plan = svg("g", { transform: "rotate(" + (turn / rad).toFixed(2) + " " + cx.toFixed(2) + " " + cz.toFixed(2) + ")" }, sheet);
  let d = "";
  for (let i = 0; i + 1 < outline.length; i += 2) d += "M" + outline[i].x.toFixed(1) + " " + outline[i].z.toFixed(1) + "L" + outline[i + 1].x.toFixed(1) + " " + outline[i + 1].z.toFixed(1);
  svg("path", { d, class: "vpano-map__edge" }, plan);
  const cone = svg("path", { class: "vpano-map__cone" }, plan);
  const pins = points.map((p, i) => {
    const g = svg("g", { class: "vpano-map__pin", tabindex: "0", role: "button", "aria-label": t("panoPoint", { n: p.n }) }, plan);
    svg("circle", { cx: spots[i].x, cy: spots[i].z, r: size * 0.022 }, g);
    g.addEventListener("click", () => open(i));
    g.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(i); } });
    return g;
  });
  function drawCone() {
    if (active < 0) return;
    const c = spots[active], len = size * 0.17;
    const half = Math.atan(Math.tan(cam.fov * rad / 2) * cam.aspect);
    const pt = a => (c.x - Math.sin(a) * len).toFixed(1) + " " + (c.z - Math.cos(a) * len).toFixed(1);
    cone.setAttribute("d", "M" + c.x.toFixed(1) + " " + c.z.toFixed(1) + "L" + pt(yaw + half) + "A" + len.toFixed(1) + " " + len.toFixed(1) + " 0 0 1 " + pt(yaw - half) + "Z");
  }

  /* ---------- moving between points ---------- */
  const step = k => open(((wanted < 0 ? last : wanted) + k + points.length) % points.length);
  function highlight(i) {
    thumbs.forEach((b, k) => b.setAttribute("aria-current", k === i));
    pins.forEach((g, k) => g.classList.toggle("is-on", k === i));
    const b = thumbs[i];
    list.scrollTo({ left: b.offsetLeft - list.offsetLeft - (list.clientWidth - b.offsetWidth) / 2, behavior: "smooth" });
  }
  const label = busy => { if (wanted >= 0) caption.textContent = busy ? t("panoLoading") : t("panoPoint", { n: points[wanted].n }); };
  const emit = first => onChange({ on: active >= 0, photo, first, eye: active >= 0 ? cam.position : null });

  async function open(i) {
    wanted = i; marks(); label(true);
    let tex;
    try { tex = await load(i); } catch (e) { console.error(e); if (active < 0) close(); else { wanted = active; label(false); } return; }
    if (wanted !== i) return; // closed or moved on while loading
    const first = active < 0;
    active = last = i; mat.map = tex; mat.needsUpdate = true; orient(points[i]); ball.visible = photo;
    cam.position.copy(where(i));
    if (first) { // face the middle of the plot; later hops keep the heading
      const dir = lookAt().sub(cam.position);
      yaw = Math.atan2(-dir.x, -dir.z); pitch = -10 * rad; cam.fov = 75;
    }
    emit(first); label(false); highlight(i); aim();
  }
  function close() {
    wanted = -1; marks();
    if (active < 0) return;
    active = -1; ball.visible = false; emit(false);
  }

  /* ---------- look around ---------- */
  function aim() { cam.rotation.set(pitch, yaw, 0, "YXZ"); cam.updateProjectionMatrix(); cam.updateMatrixWorld(); drawCone(); }
  const zoom = f => { cam.fov = Math.min(95, Math.max(30, cam.fov * f)); aim(); };
  const pointers = new Map();
  canvas.addEventListener("pointerdown", e => { if (active < 0) return; canvas.setPointerCapture(e.pointerId); pointers.set(e.pointerId, [e.clientX, e.clientY]); });
  canvas.addEventListener("pointermove", e => {
    const was = pointers.get(e.pointerId); if (!was || active < 0) return;
    if (pointers.size === 2) {
      const other = [...pointers].find(([k]) => k !== e.pointerId)[1];
      const before = Math.hypot(was[0] - other[0], was[1] - other[1]), after = Math.hypot(e.clientX - other[0], e.clientY - other[1]);
      if (after > 0) zoom(before / after);
    } else {
      const k = cam.fov * rad / canvas.clientHeight; // the picture follows the finger
      yaw += (e.clientX - was[0]) * k; pitch = Math.min(85 * rad, Math.max(-85 * rad, pitch + (e.clientY - was[1]) * k)); aim();
    }
    pointers.set(e.pointerId, [e.clientX, e.clientY]);
  });
  for (const ev of ["pointerup", "pointercancel"]) canvas.addEventListener(ev, e => pointers.delete(e.pointerId));
  canvas.addEventListener("wheel", e => { if (active < 0) return; e.preventDefault(); zoom(Math.exp(e.deltaY * 0.001)); }, { passive: false });
  root.addEventListener("keydown", e => {
    if (active < 0) return;
    if (e.key === "Escape") close();
    else if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); step(e.key === "ArrowRight" ? 1 : -1); }
  });

  toggle.onclick = () => { show = !show; toggle.classList.toggle("is-on", show); };
  photoToggle.onclick = () => { photo = !photo; photoToggle.classList.toggle("is-on", photo); ball.visible = photo && active >= 0; emit(false); };
  marks();

  /* ---------- per frame: keep markers over their points ---------- */
  const v = new THREE.Vector3();
  function place(view, W, H) {
    if (cam.aspect !== W / H) { cam.aspect = W / H; cam.updateProjectionMatrix(); drawCone(); }
    points.forEach((p, i) => {
      v.fromArray(p.p).applyMatrix4(world.matrixWorld);
      const far = v.distanceTo(view.position);
      v.applyMatrix4(view.matrixWorldInverse);
      const front = v.z < -0.5;
      v.applyMatrix4(view.projectionMatrix);
      const on = front && (show || active >= 0) && i !== active && Math.abs(v.x) < 1.05 && Math.abs(v.y) < 1.05;
      const s = dots[i].style;
      s.display = on ? "" : "none";
      if (!on) return;
      s.left = ((v.x + 1) / 2 * W) + "px"; s.top = ((1 - v.y) / 2 * H) + "px";
      s.setProperty("--k", active < 0 ? "1" : Math.min(1.1, Math.max(0.65, 40 / far)).toFixed(2));
    });
  }

  return { camera: () => (active >= 0 ? cam : null), open, close, place, openDefault: () => open(last) };
}
