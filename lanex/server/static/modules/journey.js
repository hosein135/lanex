// Guided levels: PDK → MCP → Verilog → sim → design → flow → layout → harness.
import { api } from "./api.js";
import { state } from "./state.js";
import { go } from "./nav.js";
import { toast } from "./toast.js";

const FAMILIES = [
  { id: "sky130", label: "SkyWater 130 nm", hint: "sky130A / sky130B" },
  { id: "gf180mcu", label: "GlobalFoundries 180 nm MCU", hint: "gf180mcuD" },
  { id: "ihp-sg13g2", label: "IHP SG13G2", hint: "130 nm BiCMOS" },
];

let view = null;
let level = 1;
let pendingLogic = null;

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

export function cellLogic(name) {
  const n = String(name || "");
  const rules = [
    [/inv|not|inverter/i, "inverter", "Y = !A"],
    [/nand/i, "nand", "Y = !(A & B)"],
    [/nor/i, "nor", "Y = !(A | B)"],
    [/xor|xnor/i, "xor", "Y = A ^ B"],
    [/mux|mx2/i, "mux", "Y = S ? B : A"],
    [/dff|dfxtp|latch/i, "dff", "Q <= D on clock"],
    [/(^|_)and(_|$)|and2/i, "and", "Y = A & B"],
    [/(^|_)or(_|$)|or2/i, "or", "Y = A | B"],
    [/buf/i, "buffer", "Y = A"],
  ];
  if (/fill|decap|tap|endcap|diode|welltap|conb/i.test(n)) return null;
  for (const [rx, kind, formula] of rules) if (rx.test(n)) return { cell: n, kind, formula };
  return null;
}

export function openCellInSchematic(name) {
  const info = cellLogic(name);
  if (!info) {
    toast.show("That cell is not a logic function (fill, tap, or an unknown name).", "warn");
    return;
  }
  pendingLogic = info;
  const already = document.getElementById("sec-guide")?.classList.contains("section-active");
  go("guide", {}, { link: false });
  if (already && view) paint();
}

async function call(name, payload, timeout) {
  const data = await api.journey(name, payload || {}, timeout);
  view = data;
  level = Math.min(8, data.unlocked || 1);
  paint();
  return data;
}

function paint() {
  const host = document.getElementById("journey-root");
  if (!host || !view) return;
  const open = view.unlocked || 1;
  host.innerHTML =
    `<ol class="jy-rail">${(view.levels || []).map((l) =>
      `<li><button type="button" data-level="${l.id}" class="${l.id === level ? "is-on" : ""}" ${l.open ? "" : "disabled"}>${l.id} ${esc(l.name)}</button></li>`).join("")}</ol>` +
    `<div class="jy-body">${body(level, open)}</div>`;
  if (pendingLogic) {
    host.insertAdjacentHTML("afterbegin",
      `<div class="jy-logic"><b>${esc(pendingLogic.cell)}</b> is a ${esc(pendingLogic.kind)}. <code>${esc(pendingLogic.formula)}</code> <button type="button" class="btn btn-ghost btn-sm" id="jy-logic-x">Dismiss</button></div>`);
  }
  host.querySelectorAll("[data-level]").forEach((b) => b.addEventListener("click", () => { level = +b.dataset.level; paint(); }));
  const dismiss = host.querySelector("#jy-logic-x");
  if (dismiss) dismiss.addEventListener("click", () => { pendingLogic = null; paint(); });
  wire(host);
  if (level === 4) mountWaves(host);
}

function body(n) {
  if (n === 1) return pdkBody();
  if (n === 2) return mcpBody();
  if (n === 3) return chatBody();
  if (n === 4) return simBody();
  if (n === 5) return designBody();
  if (n === 6) return flowBody();
  if (n === 7) return layoutBody();
  return harnessBody();
}

function pdkBody() {
  return `<h2>PDKs</h2>
    <p>Download a pinned PDK, then pick one that is already installed.</p>
    <div class="jy-row">${FAMILIES.map((f) => `<button type="button" class="btn" data-install="${f.id}">${esc(f.label)}</button>`).join("")}</div>
    <label>Installed PDK <select id="jy-pdk"></select></label>
    <label>Library <select id="jy-scl"></select></label>
    <button type="button" class="btn btn-primary" id="jy-pdk-go">Use this PDK</button>
    <p id="jy-pdk-msg" class="muted"></p>`;
}

function providerById(id) {
  return (view.providers || []).find((p) => p.id === id) || null;
}

function choiceOptions(items, selected) {
  const ids = (items || []).map((x) => x.id);
  const current = ids.includes(selected) ? selected : ids[0];
  return (items || []).map((x) => `<option value="${esc(x.id)}" ${x.id === current ? "selected" : ""}>${esc(x.label)}</option>`).join("");
}

function abilityFields(providerId) {
  const p = providerById(providerId) || {};
  const cap = p.context_max || 200000;
  const ctx = Math.min(cap, Math.max(2000, Number(view.context) || Math.min(256000, cap)));
  const effort = (p.efforts || []).length
    ? `<label>Effort <select id="jy-effort">${choiceOptions(p.efforts, view.effort || "xhigh")}</select></label>`
    : "";
  const tier = (p.speeds || []).length
    ? `<label>Speed <select id="jy-tier">${choiceOptions(p.speeds, view.speed_tier || "fast")}</select></label>`
    : `<label>Speed <select id="jy-speed"><option>fast</option><option selected>default</option><option>thorough</option></select></label>`;
  return effort + tier +
    `<label>Context <input id="jy-ctx" type="number" min="2000" max="${cap}" value="${esc(ctx)}"></label>`;
}
function modelOptions(providerId, selected) {
  const models = (providerById(providerId) || {}).models || [];
  const current = models.includes(selected) ? selected : models[0];
  return models.map((m) => `<option value="${esc(m)}" ${m === current ? "selected" : ""}>${esc(m)}</option>`).join("");
}

function connectionLine() {
  const p = providerById(view.provider);
  if (!view.mcp || !view.mcp.connected || !p) return "Not connected. Open AI provider and connect.";
  const effort = ((p.efforts || []).find((e) => e.id === view.effort) || {}).label || "";
  const tier = ((p.speeds || []).find((e) => e.id === view.speed_tier) || {}).label || view.speed || "";
  const ctx = view.context ? `${view.context} tokens` : "";
  return [p.label, view.model, effort, tier, ctx].filter(Boolean).join(" · ");
}

function mcpBody() {
  const providers = view.providers || [];
  const chosen = providers.some((p) => p.id === view.provider) ? view.provider : (providers[0] && providers[0].id);
  const skills = (view.skills || []).map((s) => `<label><input type="checkbox" class="jy-skill" value="${esc(s.id)}" checked> ${esc(s.title)}</label>`).join("");
  const note = (providerById(chosen) || {}).note || "";
  return `<h2>AI provider</h2>
    <p>LanEx speaks MCP ${esc(view.protocol && view.protocol.label)} (${esc(view.protocol && view.protocol.version)}): tools, file upload, and skills.</p>
    <label>Provider <select id="jy-provider">${providers.map((p) => `<option value="${esc(p.id)}" ${p.id === chosen ? "selected" : ""}>${esc(p.label)}</option>`).join("")}</select></label>
    <label>Model <select id="jy-model">${modelOptions(chosen, view.model)}</select></label>
    <div id="jy-ability">${abilityFields(chosen)}</div>
    <p id="jy-provider-note" class="muted">${esc(note)}</p>
    <label>Base URL <input id="jy-base" placeholder="leave blank for the default"></label>
    <label>API key <input id="jy-key" type="password" autocomplete="off"></label>
    <div class="jy-skills">${skills}</div>
    <label>File <input id="jy-file" type="file"></label>
    <button type="button" class="btn btn-primary" id="jy-connect">Connect</button>
    ${sampleCard()}`;
}

function sampleCard() {
  return `<div class="jy-sample">
    <h3>Sample design</h3>
    <p>Four modules: an inverter, a NAND gate, a 4-bit counter, and a top that wires them together. This skips the AI provider and the Verilog question and opens Simulation.</p>
    <button type="button" class="btn" id="jy-sample">Use the sample</button>
  </div>`;
}

function chatBody() {
  const symbols = (view.symbols || []).map((s) => `<figure>${s.svg}<figcaption>${esc(s.module)} · ${esc(s.hint)}</figcaption></figure>`).join("");
  return `<h2>Ask for Verilog</h2>
    <p>The reply is saved as Verilog only. Symbols and a testbench are written for each module.</p>
    <p class="muted">${connectionLine()}</p>
    ${sampleCard()}
    <textarea id="jy-prompt" rows="5" placeholder="A hierarchical FIFO with a counter and a full flag"></textarea>
    <button type="button" class="btn btn-primary" id="jy-ask">Ask</button>
    <button type="button" class="btn" id="jy-savev">Save Verilog</button>
    ${view.last_verilog_error ? `<p class="jy-bad">${esc(view.last_verilog_error)}</p>` : ""}
    <pre id="jy-vlog">${esc(view.last_verilog || "")}</pre>
    <div class="jy-symbols">${symbols}</div>`;
}

function simBody() {
  const rows = (view.sim && view.sim.results || []).map((r) =>
    `<article><h3>${esc(r.module)} ${r.ok ? "passed" : "failed"}</h3><pre>${esc(r.log || "")}</pre>${r.vcd_path ? `<a href="/api/journey/file?rel=${encodeURIComponent(r.vcd_path)}">Download VCD</a>` : ""}</article>`).join("");
  return `<h2>Simulation</h2>
    <p>Each module runs with its testbench in Icarus Verilog. Continue only after every one passes and you have looked at the waves.</p>
    <button type="button" class="btn btn-primary" id="jy-sim">Simulate</button>
    <button type="button" class="btn" id="jy-ack" ${view.sim && view.sim.ok ? "" : "disabled"}>I saw the waveforms</button>
    <div id="jy-waves" class="jy-waves"></div>
    <div>${rows}</div>`;
}

function designBody() {
  const doc = view.design_doc || {};
  const mode = doc.mode || "schematic";
  const sheets = Object.keys(doc.sheets || {});
  return `<h2>Design</h2>
    <p>Schematic, FSM, ASM chart, or Petri net. Schematic sheets were created from the Verilog.</p>
    <div class="jy-row">
      ${["schematic", "fsm", "asm", "petri"].map((m) => `<button type="button" class="btn ${m === mode ? "btn-primary" : ""}" data-mode="${m}">${m}</button>`).join("")}
    </div>
    <p>Sheets: ${esc(sheets.join(", ") || "none yet")}</p>
    <div id="jy-sheet">${sheetSvg(doc)}</div>
    <button type="button" class="btn" id="jy-emit">Write Verilog from this diagram</button>
    <pre>${esc(doc.emitted || view.design_preview && view.design_preview.emitted || "")}</pre>`;
}

function sheetSvg(doc) {
  const mode = doc.mode || "schematic";
  if (mode === "schematic") {
    const first = Object.values(doc.sheets || {})[0];
    if (!first) return "<p class='muted'>No schematic yet.</p>";
    const parts = (first.parts || []).map((p) =>
      `<g transform="translate(${p.x || 0},${p.y || 0})"><rect width="120" height="36" fill="#111827" stroke="#94a3b8"/><text x="8" y="22" fill="#e2e8f0" font-size="12">${esc(p.name)}</text></g>`).join("");
    return `<svg viewBox="0 0 640 360" class="jy-svg">${parts}</svg>`;
  }
  const graph = doc[mode] || {};
  const nodes = graph.states || graph.blocks || graph.places || [];
  const marks = nodes.map((n) => `<circle cx="${n.x || 40}" cy="${n.y || 40}" r="18" fill="#111827" stroke="#38bdf8"/><text x="${n.x || 40}" y="${(n.y || 40) + 4}" text-anchor="middle" fill="#e2e8f0" font-size="10">${esc(n.id || n.text || "")}</text>`).join("");
  return `<svg viewBox="0 0 420 280" class="jy-svg">${marks}</svg>`;
}

function flowBody() {
  const gds = view.flow && view.flow.gds;
  return `<h2>LibreLane</h2>
    <p>Set every flow option on Setup and Flow, then run. Nix is the engine in the run menu. This step unlocks when a GDS appears under runs/…/final/gds.</p>
    <button type="button" class="btn" id="jy-open-flow">Open Flow</button>
    <button type="button" class="btn btn-primary" id="jy-flow">Check for a GDS</button>
    <p>${gds ? `GDS: ${esc(gds)}` : "No final GDS yet."}</p>`;
}

function layoutBody() {
  const doc = view.layout_doc || { boxes: [] };
  const layers = view.layers || [];
  const boxes = (doc.boxes || []).map((b) => {
    const color = (layers.find((l) => l.id === b.layer) || {}).color || "#888";
    return `<rect x="${b.x}" y="${b.y}" width="${b.w}" height="${b.h}" fill="${esc(color)}" fill-opacity="0.65" stroke="#fff"/>`;
  }).join("");
  const drc = (doc.drc || []).map((d) => `<li>${esc(d.rule)}: ${esc(d.what)}</li>`).join("");
  return `<h2>Layout</h2>
    <p>The full KLayout viewer stays on the Layout tab (stage play, 3D, markers, In Cells, In Schematic). This grid adds drawing, a MOSFET PCell, spacing checks, and a Manhattan edge route.</p>
    <div class="jy-row">
      <button type="button" class="btn" id="jy-open-layout">Open Layout tab</button>
      <button type="button" class="btn" id="jy-nmos">NMOS PCell</button>
      <button type="button" class="btn" id="jy-pmos">PMOS PCell</button>
      <button type="button" class="btn" id="jy-m1">Add Metal1</button>
    </div>
    <svg viewBox="0 0 80 40" class="jy-svg">${boxes}</svg>
    <ul>${drc}</ul>
    <p class="muted">Signoff DRC and LVS remain the ones LibreLane writes. These checks are a layout-editor aid.</p>`;
}

function harnessBody() {
  const targets = view.harness_targets || [];
  const files = (view.harness && view.harness.files) || [];
  return `<h2>Harness</h2>
    <p>Pick a shuttle wrapper. The zip and wrapper files download from the project.</p>
    <label>Target <select id="jy-harness">${targets.map((t) => `<option value="${esc(t.id)}">${esc(t.label)}</option>`).join("")}</select></label>
    <button type="button" class="btn btn-primary" id="jy-build">Build harness</button>
    <ul>${files.map((f) => `<li><a href="/api/journey/file?rel=${encodeURIComponent(f)}">${esc(f)}</a></li>`).join("")}</ul>`;
}

function wire(host) {
  const on = (id, fn) => { const el = host.querySelector("#" + id); if (el) el.addEventListener("click", fn); };
  host.querySelectorAll("[data-install]").forEach((b) => b.addEventListener("click", async () => {
    try { await api.installCiel(b.dataset.install, null); toast.show("PDK install started. Watch Tools for progress.", "success"); }
    catch (ex) { toast.show(ex.message, "error"); }
  }));
  if (level === 1) fillPdks();
  const providerSel = host.querySelector("#jy-provider");
  if (providerSel) providerSel.addEventListener("change", () => {
    const modelSel = host.querySelector("#jy-model");
    const ability = host.querySelector("#jy-ability");
    const note = host.querySelector("#jy-provider-note");
    if (modelSel) modelSel.innerHTML = modelOptions(providerSel.value, "");
    if (ability) ability.innerHTML = abilityFields(providerSel.value);
    if (note) note.textContent = (providerById(providerSel.value) || {}).note || "";
  });
  on("jy-pdk-go", async () => {
    const pdk = val("jy-pdk");
    const scl = val("jy-scl");
    try {
      await call("select-pdk", { pdk, scl });
      state.selectedPdk = pdk;
      state.selectedScl = scl;
    } catch (ex) { toast.show(ex.message, "error"); }
  });
  on("jy-sample", async () => {
    try { await call("use-sample", {}); toast.show("Sample loaded. Simulation is open.", "success"); }
    catch (ex) { toast.show(ex.message, "error"); }
  });
  on("jy-connect", async () => {
    const skills = [...host.querySelectorAll(".jy-skill:checked")].map((n) => n.value);
    const provider = val("jy-provider");
    const model = val("jy-model");
    const api_key = val("jy-key");
    const base = val("jy-base");
    const file = host.querySelector("#jy-file");
    const picked = file && file.files && file.files[0];
    let upload = null;
    if (picked) upload = { filename: picked.name, text: await picked.text() };
    try {
      await call("connect", {
        provider, model, effort: val("jy-effort"), speed_tier: val("jy-tier"),
        speed: val("jy-speed"), context: +val("jy-ctx") || 0, api_key, base, skills,
      });
      toast.show(provider === "cursor" ? "Connected to Cursor." : "Provider connected.", "success");
      if (upload) await call("upload", upload);
    } catch (ex) { toast.show(ex.message, "error"); }
  });
  on("jy-ask", async () => {
    try {
      await call("chat", { prompt: val("jy-prompt") }, 180000);
    } catch (ex) { toast.show(ex.message, "error"); }
  });
  on("jy-savev", async () => {
    try { await call("commit-verilog", { verilog: view.last_verilog }); level = 4; paint(); }
    catch (ex) { toast.show(ex.message, "error"); }
  });
  on("jy-sim", async () => { try { await call("simulate", {}, 120000); } catch (ex) { toast.show(ex.message, "error"); } });
  on("jy-ack", async () => { try { await call("ack-waves", {}); level = 5; paint(); } catch (ex) { toast.show(ex.message, "error"); } });
  host.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", async () => {
    try { await call("design-save", { mode: b.dataset.mode }); } catch (ex) { toast.show(ex.message, "error"); }
  }));
  on("jy-emit", async () => { try { await call("diagram", { mode: (view.design_doc || {}).mode || "fsm" }); } catch (ex) { toast.show(ex.message, "error"); } });
  on("jy-open-flow", () => go("pipeline", {}, { link: true }));
  on("jy-flow", async () => { try { await call("flow-status", {}); } catch (ex) { toast.show(ex.message, "error"); } });
  on("jy-open-layout", () => go("layout", {}, { link: true }));
  on("jy-nmos", () => layoutOp({ op: "pcell", kind: "nmos", x: 2, y: 4 }));
  on("jy-pmos", () => layoutOp({ op: "pcell", kind: "pmos", x: 30, y: 4 }));
  on("jy-m1", () => layoutOp({ op: "add", layer: "metal1", x: 4, y: 16, w: 20, h: 4 }));
  on("jy-build", async () => { try { await call("harness", { target: val("jy-harness") }); } catch (ex) { toast.show(ex.message, "error"); } });
}

async function layoutOp(payload) {
  try { await call("layout", payload); } catch (ex) { toast.show(ex.message, "error"); }
}

function val(id) {
  const el = document.getElementById(id);
  return el ? el.value : "";
}

async function mountWaves(host) {
  const slot = host.querySelector("#jy-waves");
  const row = ((view.sim && view.sim.results) || []).find((r) => r.ok && r.vcd_path);
  if (!slot || !row) return;
  try {
    const res = await fetch("/api/journey/file?rel=" + encodeURIComponent(row.vcd_path));
    if (!res.ok) return;
    const text = await res.text();
    const { parseVCD } = await import("./ide/vcd.js");
    const { WaveView } = await import("./ide/waves.js");
    const wave = new WaveView(slot, { idPrefix: "jy-" + row.module, layoutKey: () => "journey:" + row.module });
    wave.load(parseVCD(text));
  } catch (_e) { /* a missing dump still leaves the log and the download link */ }
}

async function fillPdks() {
  const sel = document.getElementById("jy-pdk");
  const scl = document.getElementById("jy-scl");
  if (!sel) return;
  let pdks = [];
  try { pdks = await api.pdks(); } catch (_e) { pdks = []; }
  const list = Array.isArray(pdks) ? pdks : (pdks.items || pdks.pdks || []);
  sel.innerHTML = list.map((p) => `<option value="${esc(p.name || p)}">${esc(p.name || p)}</option>`).join("");
  if (!list.length) {
    const msg = document.getElementById("jy-pdk-msg");
    if (msg) msg.textContent = "No PDK is installed yet. Use a download button, then come back when Tools says it is ready.";
  }
  const loadScl = async () => {
    if (!scl || !sel.value) return;
    let rows = [];
    try { rows = await api.scls(sel.value); } catch (_e) { rows = []; }
    const items = Array.isArray(rows) ? rows : [];
    scl.innerHTML = items.map((s) => {
      const name = (s.variants && s.variants[0] && (s.variants[0][1] || s.variants[0][0])) || s.name || "";
      return `<option value="${esc(name)}">${esc(name)}</option>`;
    }).join("");
  };
  sel.addEventListener("change", loadScl);
  await loadScl();
}

export async function setupJourney() {
  const host = document.getElementById("journey-root");
  if (!host) return;
  try { view = await api.journeyState(); } catch (ex) { host.textContent = ex.message; return; }
  level = view.unlocked || 1;
  paint();
}

if (typeof document !== "undefined") {
  document.addEventListener("g:tab_activated", (e) => {
    if (e.detail && e.detail.tab === "guide") setupJourney();
  });
}
