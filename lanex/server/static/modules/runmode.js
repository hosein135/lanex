// runmode.js — pick the engine the flow runs on.
//
//   • Nix (default): the same in-process flow, started from scripts/run-lanex-nix.sh
//     so the tools come from Nix 2.28.5 and the pinned nixpkgs.
//   • Container: shells out to `librelane --dockerized`. Every EDA tool ships in
//     the version-matched image, so the host only needs Docker or Podman.
//   • Local tools: drives LibreLane in-process against tools already on PATH.
//
// Step-by-step works in both modes: locally the in-process flow pauses between
// steps; in container mode the GUI runs one `--only <step>` invocation per step,
// resuming the same run tag (heavier — a container starts per step — but it
// genuinely steps, which advanced users want for inspecting intermediate state).

import { state } from "./state.js";

const KEY = "ll.runMode";

export function getRunMode() {
  if (state.runMode === "local" || state.runMode === "nix" || state.runMode === "container") return state.runMode;
  return "nix";
}

export function setRunMode(mode) {
  const m = mode === "local" || mode === "nix" || mode === "container" ? mode : "nix";
  state.runMode = m;
  try { localStorage.setItem(KEY, m); } catch (_e) {}
  paint();
}

export function toggleRunMode() {
  const order = ["nix", "container", "local"];
  const i = order.indexOf(getRunMode());
  setRunMode(order[(i + 1) % order.length]);
}

function paint() {
  const m = getRunMode();
  import("./shell.js").then((sh) => sh.paintRunSettings()).catch(() => {});
  import("./tools.js").then((t) => t.repaintToolBadge()).catch(() => {});
  document.querySelectorAll(".engine-btn").forEach((b) =>
    b.classList.toggle("engine-btn-active", b.dataset.runmode === m),
  );
  // Step-by-step is available in both modes now. In container mode it costs a
  // container start per step, so note that in the tooltip but keep it enabled.
  const semi = document.querySelector('.mode-btn[data-mode="semi"]');
  if (semi) {
    semi.disabled = false;
    semi.classList.remove("mode-btn-disabled");
    semi.title = m === "container"
      ? "Run one step at a time in the container (a container starts per step). Inspect each result, then Resume."
      : "Pick the next step yourself; inspect each result before continuing.";
  }
}

export function setupRunMode() {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved === "local" || saved === "container" || saved === "nix") state.runMode = saved;
  } catch (_e) {}
  document.querySelectorAll(".engine-btn").forEach((btn) => {
    btn.addEventListener("click", () => setRunMode(btn.dataset.runmode));
  });
  paint();
}
