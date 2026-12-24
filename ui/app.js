"use strict";

const BUTTON_CATALOG = [
  { id: "xbutton1", name: "Side Back (M4)", desc: "Lower thumb side button" },
  { id: "xbutton2", name: "Side Forward (M5)", desc: "Upper thumb side button" },
  { id: "middle", name: "Scroll Click", desc: "Pressing the scroll wheel" },
  { id: "hwheel_left", name: "Tilt Left", desc: "Pushing the scroll wheel left" },
  { id: "hwheel_right", name: "Tilt Right", desc: "Pushing the scroll wheel right" },
  { id: "f13", name: "Extra 1 (F13)", desc: "DPI or Clutch button saved as F13 in onboard memory" },
  { id: "f14", name: "Extra 2 (F14)", desc: "Extra onboard button saved as F14" },
  { id: "f15", name: "Extra 3 (F15)", desc: "Extra onboard button saved as F15" },
];

const ACTION_OPTIONS = [
  { key: "passthrough", label: "Default (No Remap)" },
  { key: "switch_app", label: "Switch to Previous App (Alt+Tab)" },
  { key: "cycle_apps_next", label: "Cycle Open Apps (Next)" },
  { key: "cycle_apps_prev", label: "Cycle Open Apps (Previous)" },
  { key: "task_view", label: "Open Task View (Win+Tab)" },
  { key: "desktop_prev", label: "Previous Virtual Desktop" },
  { key: "desktop_next", label: "Next Virtual Desktop" },
  { key: "focus_app", label: "Focus / Launch Specific App" },
  { key: "hotkey", label: "Custom Hotkey Combo" },
  { key: "media", label: "Media / Volume Control" },
  { key: "mouse", label: "Mouse Action (Double Click / Back / Forward)" },
  { key: "lighting_next", label: "Cycle Mouse RGB Preset" },
];

const MEDIA_OPTIONS = [
  { key: "play_pause", label: "Play / Pause" },
  { key: "next", label: "Next Track" },
  { key: "prev", label: "Previous Track" },
  { key: "vol_up", label: "Volume Up" },
  { key: "vol_down", label: "Volume Down" },
  { key: "mute", label: "Mute Audio" },
  { key: "stop", label: "Stop" },
];

const MOUSE_OPTIONS = [
  { key: "double_click", label: "Double Click" },
  { key: "middle_click", label: "Middle Click" },
  { key: "back", label: "Browser Back" },
  { key: "forward", label: "Browser Forward" },
];

const EFFECTS = [
  {
    key: "static",
    label: "Static",
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3" fill="currentColor"/></svg>',
  },
  {
    key: "breathing",
    label: "Breathing",
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12.8 19.6A2 2 0 1 0 14 16H2"/><path d="M17.5 8a2.5 2.5 0 1 1 2 4H2"/><path d="M9.8 4.4A2 2 0 1 1 11 8H2"/></svg>',
  },
  {
    key: "spectrum",
    label: "Spectrum",
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>',
  },
  {
    key: "wave",
    label: "Wave",
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 6c.6.5 1.2 1 2.5 1C7 7 7 5 9.5 5c2.6 0 2.4 2 5 2 2.5 0 2.5-2 5-2 1.3 0 1.9.5 2.5 1"/><path d="M2 12c.6.5 1.2 1 2.5 1 2.5 0 2.5-2 5-2 2.6 0 2.4 2 5 2 2.5 0 2.5-2 5-2 1.3 0 1.9.5 2.5 1"/><path d="M2 18c.6.5 1.2 1 2.5 1 2.5 0 2.5-2 5-2 2.6 0 2.4 2 5 2 2.5 0 2.5-2 5-2 1.3 0 1.9.5 2.5 1"/></svg>',
  },
  {
    key: "reactive",
    label: "Reactive",
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 14a1 1 0 0 1-.78-1.63l9.9-10.2a.5.5 0 0 1 .86.46l-1.92 6.02A1 1 0 0 0 13 10h7a1 1 0 0 1 .78 1.63l-9.9 10.2a.5.5 0 0 1-.86-.46l1.92-6.02A1 1 0 0 0 11 14z"/></svg>',
  },
  {
    key: "off",
    label: "Off",
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18.36 6.64A9 9 0 0 1 20.77 15"/><path d="M6.16 6.16a9 9 0 1 0 12.68 12.68"/><path d="M12 2v4"/><path d="m2 2 20 20"/></svg>',
  },
];

const QUICK_COLORS = [
  { name: "Razer Green", hex: "#00FF00" },
  { name: "Cyber Cyan", hex: "#00D8FF" },
  { name: "Solar Ember", hex: "#FF6B2B" },
  { name: "Crimson", hex: "#FF2244" },
  { name: "Amber Gold", hex: "#FFBB00" },
  { name: "Cobalt", hex: "#2A7BFF" },
  { name: "Hot Pink", hex: "#FF3399" },
  { name: "Pure White", hex: "#FFFFFF" },
];

const DEFAULT_CONFIG = {
  device: {
    product_id: null,
    transaction_id: null,
    mice_only: true,
    apply_lighting_on_start: true,
    ensure_normal_mode_on_start: true,
  },
  bindings: {
    xbutton1: { type: "switch_app" },
    xbutton2: { type: "cycle_apps", direction: "next" },
    middle: { type: "passthrough" },
    hwheel_left: { type: "passthrough" },
    hwheel_right: { type: "passthrough" },
    f13: { type: "lighting_next" },
  },
  per_app_bindings: {},
  lighting: {
    active_preset: 0,
    presets: [
      { name: "Razer Green Static", effect: "static", color: "#00FF00", direction: "right", speed: 2, zone: "all", brightness: 80 },
      { name: "Cyber Cyan Static", effect: "static", color: "#00D8FF", direction: "right", speed: 2, zone: "all", brightness: 80 },
      { name: "Spectrum Cycle", effect: "spectrum", direction: "right", speed: 2, zone: "all", brightness: 80 },
      { name: "Random Breathing", effect: "breathing", direction: "right", speed: 2, zone: "all", brightness: 80 },
      { name: "Dual Breath (Cyan / Ember)", effect: "breathing", color: "#00D8FF", color2: "#FF6B2B", direction: "right", speed: 2, zone: "all", brightness: 80 },
      { name: "RGB Wave", effect: "wave", direction: "right", speed: 2, zone: "all", brightness: 80 },
      { name: "Reactive Crimson", effect: "reactive", color: "#FF2244", direction: "right", speed: 2, zone: "all", brightness: 80 },
      { name: "Lights Off", effect: "off", direction: "right", speed: 2, zone: "all", brightness: 0 },
    ],
  },
};

// --- Tauri v2 IPC Bridge with graceful browser preview fallback ---

function isTauriRuntime() {
  return Boolean(window.__TAURI__ && window.__TAURI__.core && window.__TAURI__.core.invoke);
}

const mockStore = {
  config: structuredClone(DEFAULT_CONFIG),
  remappingEnabled: true,
  startupEnabled: false,
  isElevated: false,
  elevatedStartupEnabled: false,
};

async function invokeBackend(cmd, args = {}) {
  if (isTauriRuntime()) {
    return window.__TAURI__.core.invoke(cmd, args);
  }
  switch (cmd) {
    case "get_config":
      return structuredClone(mockStore.config);
    case "save_config":
      mockStore.config = structuredClone(args.newConfig);
      return null;
    case "probe_devices":
      return [
        {
          product_name: "Razer DeathAdder Essential (Preview)",
          vendor_id: 0x1532,
          product_id: 0x0098,
          transaction_id: 0x1f,
          firmware_version: "v1.00",
          probed: true,
          looks_like_mouse: true,
        },
      ];
    case "apply_lighting_preset":
    case "set_brightness":
    case "set_normal_mode":
      return true;
    case "get_remapping_enabled":
      return mockStore.remappingEnabled;
    case "set_remapping_enabled":
      mockStore.remappingEnabled = Boolean(args.enabled);
      return mockStore.remappingEnabled;
    case "get_startup_enabled":
      return mockStore.startupEnabled || mockStore.elevatedStartupEnabled;
    case "set_startup_enabled":
      mockStore.startupEnabled = Boolean(args.enabled);
      if (!mockStore.startupEnabled) mockStore.elevatedStartupEnabled = false;
      return mockStore.startupEnabled;
    case "get_elevation_status":
      return {
        is_elevated: mockStore.isElevated,
        startup_enabled: mockStore.startupEnabled || mockStore.elevatedStartupEnabled,
        elevated_startup_enabled: mockStore.elevatedStartupEnabled,
      };
    case "set_elevated_startup_enabled":
      if (!mockStore.isElevated) {
        throw new Error("Click 'Restart as Admin' first to enable UAC-free elevated startup.");
      }
      mockStore.elevatedStartupEnabled = Boolean(args.enabled);
      mockStore.startupEnabled = true;
      return {
        is_elevated: mockStore.isElevated,
        startup_enabled: mockStore.startupEnabled || mockStore.elevatedStartupEnabled,
        elevated_startup_enabled: mockStore.elevatedStartupEnabled,
      };
    case "restart_as_admin":
      mockStore.isElevated = true;
      return null;
    case "get_config_path":
      return "%APPDATA%\\RayzerSynapseLite\\config.json";
    default:
      return null;
  }
}

// --- Application State ---

const state = {
  config: structuredClone(DEFAULT_CONFIG),
  activeProfile: "__global__",
  selectedButton: "xbutton1",
  selectedPresetIdx: 0,
  editingEffect: "static",
  breathMode: "single",
  recordingKeys: false,
};

const $ = (id) => document.getElementById(id);

function setStatus(msg, toastKind = null) {
  const el = $("status-message");
  if (el) el.textContent = msg;
  if (toastKind) showToast(msg, toastKind);
}

function showToast(message, kind = "success") {
  const container = $("toast-container");
  if (!container) return;
  const toast = document.createElement("div");
  toast.className = `toast ${kind}`;
  toast.innerHTML = `<span class="toast-dot"></span><span></span>`;
  toast.querySelector("span:last-child").textContent = message;
  container.appendChild(toast);

  // Keep stack compact
  while (container.children.length > 3) {
    container.firstElementChild.remove();
  }

  setTimeout(() => {
    toast.classList.add("leaving");
    setTimeout(() => toast.remove(), 220);
  }, 2600);
}

function flashLiveTrigger(triggerId) {
  const badge = $("live-click-badge");
  const meta = BUTTON_CATALOG.find((b) => b.id === triggerId);
  if (badge) {
    badge.textContent = `Pressed: ${meta ? meta.name : triggerId}`;
    badge.classList.add("active");
    clearTimeout(badge._timer);
    badge._timer = setTimeout(() => {
      badge.textContent = "Live click test";
      badge.classList.remove("active");
    }, 1100);
  }
  const hotspot = document.querySelector(`.hotspot[data-trigger="${triggerId}"]`);
  if (hotspot) {
    hotspot.classList.add("is-pressed");
    clearTimeout(hotspot._pressTimer);
    hotspot._pressTimer = setTimeout(() => {
      hotspot.classList.remove("is-pressed");
    }, 280);
  }
}

function actionToUiKey(action) {
  if (!action || !action.type || action.type === "passthrough") return "passthrough";
  if (action.type === "cycle_apps") {
    return action.direction === "prev" ? "cycle_apps_prev" : "cycle_apps_next";
  }
  return action.type;
}

function summarizeAction(action) {
  const key = actionToUiKey(action);
  if (key === "hotkey") return `${action.keys}${action.hold ? " (Hold)" : ""}`;
  if (key === "focus_app") return `Focus ${action.exe}`;
  if (key === "media") return MEDIA_OPTIONS.find((m) => m.key === action.command)?.label || action.command;
  if (key === "mouse") return MOUSE_OPTIONS.find((m) => m.key === action.command)?.label || action.command;
  return ACTION_OPTIONS.find((o) => o.key === key)?.label || "Default";
}

function getCurrentBindingMap() {
  if (state.activeProfile === "__global__") {
    return state.config.bindings;
  }
  state.config.per_app_bindings[state.activeProfile] ||= {};
  return state.config.per_app_bindings[state.activeProfile];
}

// --- Tab Navigation ---

function initNavigation() {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.tab;
      document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b === btn));
      document.querySelectorAll(".tab-view").forEach((v) => v.classList.toggle("active", v.id === `tab-${target}`));
    });
  });
}

// --- Tab 1: Mouse Buttons ---

function renderProfiles() {
  const sel = $("profile-select");
  const apps = Object.keys(state.config.per_app_bindings || {}).sort();
  sel.innerHTML = "";
  sel.add(new Option("Global (All Apps)", "__global__"));
  for (const app of apps) {
    sel.add(new Option(`App: ${app}`, app));
  }
  if (state.activeProfile !== "__global__" && !apps.includes(state.activeProfile)) {
    state.activeProfile = "__global__";
  }
  sel.value = state.activeProfile;
  $("btn-remove-profile").classList.toggle("hidden", state.activeProfile === "__global__");
}

function renderButtonList() {
  const map = getCurrentBindingMap();
  const list = $("button-list");
  list.innerHTML = "";
  for (const btn of BUTTON_CATALOG) {
    const item = document.createElement("button");
    item.type = "button";
    item.className = `list-item${btn.id === state.selectedButton ? " selected" : ""}`;
    item.innerHTML = `
      <span class="list-item-title">${btn.name}</span>
      <span class="list-item-sub">${summarizeAction(map[btn.id])}</span>
    `;
    item.addEventListener("click", () => selectButton(btn.id));
    list.appendChild(item);
  }

  document.querySelectorAll(".hotspot").forEach((g) => {
    g.classList.toggle("selected", g.dataset.trigger === state.selectedButton);
  });
}

function selectButton(triggerId) {
  state.selectedButton = triggerId;
  stopHotkeyRecording();
  renderButtonList();
  renderButtonEditor();
}

function stopHotkeyRecording() {
  state.recordingKeys = false;
  const recBtn = $("btn-record-hotkey");
  if (recBtn) {
    recBtn.textContent = "Record";
    recBtn.classList.remove("btn-recording");
  }
}

function renderActionSubFields(uiKey, existingAction = {}) {
  const box = $("action-extra-fields");
  box.innerHTML = "";
  stopHotkeyRecording();

  if (uiKey === "hotkey") {
    const keysVal = existingAction.keys || "ctrl+shift+t";
    const holdVal = Boolean(existingAction.hold);
    box.innerHTML = `
      <div class="form-group">
        <label for="input-hotkey">Key Combination</label>
        <div class="hotkey-row">
          <input id="input-hotkey" class="input full-width" type="text" value="${keysVal}" placeholder="e.g. alt+tab, ctrl+shift+t, win+d" />
          <button id="btn-record-hotkey" class="btn btn-subtle" type="button">Record</button>
        </div>
        <label class="checkbox-row">
          <input id="input-hotkey-hold" type="checkbox" ${holdVal ? "checked" : ""} />
          <span>Hold keys down while mouse button is pressed (Push-to-Talk / Alt+Tab hold)</span>
        </label>
      </div>
    `;
    $("btn-record-hotkey").addEventListener("click", () => {
      state.recordingKeys = !state.recordingKeys;
      const b = $("btn-record-hotkey");
      b.textContent = state.recordingKeys ? "Press keys…" : "Record";
      b.classList.toggle("btn-recording", state.recordingKeys);
    });
    return;
  }

  if (uiKey === "focus_app") {
    box.innerHTML = `
      <div class="form-group">
        <label for="input-focus-exe">Target Executable</label>
        <input id="input-focus-exe" class="input full-width" type="text" value="${existingAction.exe || ""}" placeholder="e.g. chrome.exe, Code.exe, Discord.exe" />
      </div>
      <div class="form-group" style="margin-top:10px">
        <label for="input-focus-launch">Optional Launch Command (if app is closed)</label>
        <input id="input-focus-launch" class="input full-width" type="text" value="${existingAction.launch || ""}" placeholder="e.g. code or notepad.exe" />
      </div>
    `;
    return;
  }

  if (uiKey === "media") {
    const cur = existingAction.command || "play_pause";
    const opts = MEDIA_OPTIONS.map((m) => `<option value="${m.key}" ${m.key === cur ? "selected" : ""}>${m.label}</option>`).join("");
    box.innerHTML = `
      <div class="form-group">
        <label for="select-media-cmd">Media / Volume Command</label>
        <select id="select-media-cmd" class="select full-width">${opts}</select>
      </div>
    `;
    return;
  }

  if (uiKey === "mouse") {
    const cur = existingAction.command || "double_click";
    const opts = MOUSE_OPTIONS.map((m) => `<option value="${m.key}" ${m.key === cur ? "selected" : ""}>${m.label}</option>`).join("");
    box.innerHTML = `
      <div class="form-group">
        <label for="select-mouse-cmd">Mouse Action</label>
        <select id="select-mouse-cmd" class="select full-width">${opts}</select>
      </div>
    `;
    return;
  }

  const hints = {
    switch_app: "Instantly toggles between your two most recent desktop or UWP windows using Win32 activation (with Alt+Tab fallback).",
    cycle_apps_next: "Walks forward through every open visible window without bouncing between the top two.",
    cycle_apps_prev: "Walks backward through every open visible window.",
    task_view: "Opens Windows Task View (Win+Tab) to pick any window or virtual desktop.",
    desktop_prev: "Switches to the Virtual Desktop on the left (Win+Ctrl+Left).",
    desktop_next: "Switches to the Virtual Desktop on the right (Win+Ctrl+Right).",
    lighting_next: "Cycles your Razer mouse to the next saved RGB lighting preset immediately.",
    passthrough: "Leaves this button untouched so Windows and apps receive the default click.",
  };
  box.innerHTML = `<div class="hint-box">${hints[uiKey] || ""}</div>`;
}

function renderButtonEditor() {
  const meta = BUTTON_CATALOG.find((b) => b.id === state.selectedButton) || BUTTON_CATALOG[0];
  const action = getCurrentBindingMap()[meta.id] || { type: "passthrough" };
  const uiKey = actionToUiKey(action);

  $("editor-trigger-badge").textContent = meta.id;
  $("editor-btn-title").textContent = meta.name;
  $("editor-btn-desc").textContent = meta.desc;
  $("action-type-select").value = uiKey;
  renderActionSubFields(uiKey, action);
}

function readActionFromEditor() {
  const uiKey = $("action-type-select").value;
  if (uiKey === "passthrough") return { type: "passthrough" };
  if (uiKey === "cycle_apps_next") return { type: "cycle_apps", direction: "next" };
  if (uiKey === "cycle_apps_prev") return { type: "cycle_apps", direction: "prev" };
  if (["switch_app", "task_view", "desktop_prev", "desktop_next", "lighting_next"].includes(uiKey)) {
    return { type: uiKey };
  }
  if (uiKey === "hotkey") {
    const keys = ($("input-hotkey")?.value || "").trim();
    if (!keys) throw new Error("Please enter or record a key combination.");
    return { type: "hotkey", keys, hold: Boolean($("input-hotkey-hold")?.checked) };
  }
  if (uiKey === "focus_app") {
    const exe = ($("input-focus-exe")?.value || "").trim();
    if (!exe) throw new Error("Please enter a target executable (e.g. chrome.exe).");
    const launch = ($("input-focus-launch")?.value || "").trim();
    return launch ? { type: "focus_app", exe, launch } : { type: "focus_app", exe };
  }
  if (uiKey === "media") return { type: "media", command: $("select-media-cmd").value };
  if (uiKey === "mouse") return { type: "mouse", command: $("select-mouse-cmd").value };
  return { type: "passthrough" };
}

// Global keyboard listener for the interactive Hotkey Recorder
window.addEventListener("keydown", (evt) => {
  if (!state.recordingKeys) return;
  evt.preventDefault();
  evt.stopPropagation();

  const mods = [];
  if (evt.ctrlKey) mods.push("ctrl");
  if (evt.altKey) mods.push("alt");
  if (evt.shiftKey) mods.push("shift");
  if (evt.metaKey) mods.push("win");

  const keyMap = {
    " ": "space",
    Escape: "esc",
    ArrowLeft: "left",
    ArrowRight: "right",
    ArrowUp: "up",
    ArrowDown: "down",
    Enter: "enter",
    Tab: "tab",
    Backspace: "backspace",
    Delete: "delete",
  };

  if (["Control", "Alt", "Shift", "Meta"].includes(evt.key)) return;
  const mainKey = keyMap[evt.key] || evt.key.toLowerCase();
  const combo = [...mods, mainKey].join("+");
  const inp = $("input-hotkey");
  if (inp) inp.value = combo;
  stopHotkeyRecording();
});

// --- Tab 2: RGB Lighting ---

function presetDotColor(p) {
  if (p.effect === "off") return "#252b34";
  if (p.effect === "spectrum" || p.effect === "wave") return "linear-gradient(135deg,#ff2244,#00ff44,#00d8ff)";
  return p.color || "#00d8ff";
}

function renderPresetList() {
  const list = $("preset-list");
  const presets = state.config.lighting.presets;
  const activeIdx = state.config.lighting.active_preset;
  list.innerHTML = "";

  presets.forEach((p, idx) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `list-item${idx === state.selectedPresetIdx ? " selected" : ""}`;
    btn.innerHTML = `
      <span class="list-item-main">
        <span class="preset-dot" style="background:${presetDotColor(p)}"></span>
        <span class="list-item-title">${p.name}</span>
      </span>
      ${idx === activeIdx ? '<span class="active-pill">ACTIVE</span>' : ""}
    `;
    btn.addEventListener("click", () => {
      state.selectedPresetIdx = idx;
      renderPresetList();
      loadPresetIntoEditor(idx);
    });
    list.appendChild(btn);
  });
}

function syncBrightnessSliderTrack(val) {
  const slider = $("brightness-range");
  if (slider) slider.style.setProperty("--pct", `${val}%`);
}

function loadPresetIntoEditor(idx) {
  const p = state.config.lighting.presets[idx];
  if (!p) return;
  state.editingEffect = p.effect || "static";
  $("preset-name-input").value = p.name || "";
  const c1 = p.color || "#00FF00";
  const c2 = p.color2 || "#FF6B2B";
  $("color1-hex").value = c1.toUpperCase();
  $("color1-picker").value = c1.toLowerCase();
  $("color2-hex").value = c2.toUpperCase();
  $("color2-picker").value = c2.toLowerCase();

  if (state.editingEffect === "breathing") {
    state.breathMode = p.color ? (p.color2 ? "dual" : "single") : "random";
  } else {
    state.breathMode = "single";
  }

  const br = p.brightness ?? 80;
  $("brightness-range").value = String(br);
  $("brightness-value").textContent = `${br}%`;
  syncBrightnessSliderTrack(br);
  $("zone-select").value = p.zone || "all";
  $("direction-select").value = p.direction || "right";
  $("speed-select").value = String(p.speed || 2);
  syncLightingUiVisibility();
  updateLightingPreview();
}

function syncLightingUiVisibility() {
  document.querySelectorAll(".effect-pill").forEach((el) => {
    el.classList.toggle("active", el.dataset.effect === state.editingEffect);
  });
  document.querySelectorAll(".seg-btn").forEach((el) => {
    el.classList.toggle("active", el.dataset.breath === state.breathMode);
  });

  const eff = state.editingEffect;
  $("breath-mode-row").classList.toggle("hidden", eff !== "breathing");
  const needsColor = eff === "static" || eff === "reactive" || (eff === "breathing" && state.breathMode !== "random");
  $("color-controls").classList.toggle("hidden", !needsColor);
  $("color2-wrap").classList.toggle("hidden", !(eff === "breathing" && state.breathMode === "dual"));
  $("direction-group").classList.toggle("hidden", eff !== "wave");
  $("speed-group").classList.toggle("hidden", eff !== "wave" && eff !== "reactive");
}

function buildPresetFromEditor() {
  const eff = state.editingEffect;
  const preset = {
    name: ($("preset-name-input").value || "").trim() || `${eff} Preset`,
    effect: eff,
    direction: $("direction-select").value,
    speed: Number($("speed-select").value) || 2,
    zone: $("zone-select").value,
    brightness: Number($("brightness-range").value),
  };
  if (eff === "static" || eff === "reactive") {
    preset.color = $("color1-hex").value.trim().toUpperCase();
  } else if (eff === "breathing" && state.breathMode !== "random") {
    preset.color = $("color1-hex").value.trim().toUpperCase();
    if (state.breathMode === "dual") {
      preset.color2 = $("color2-hex").value.trim().toUpperCase();
    }
  }
  return preset;
}

function updateLightingPreview() {
  const bar = $("lighting-preview-bar");
  const label = $("lighting-preview-label");
  const logoLed = $("svg-logo-led");
  const scrollLed = $("svg-scroll-led");
  const underglow = $("svg-underglow");
  const ambient = $("mouse-ambient-glow");

  const eff = state.editingEffect;
  const br = Number($("brightness-range").value);
  const c1 = /^#[0-9A-Fa-f]{6}$/.test($("color1-hex").value.trim()) ? $("color1-hex").value.trim() : "#00FF00";
  const c2 = /^#[0-9A-Fa-f]{6}$/.test($("color2-hex").value.trim()) ? $("color2-hex").value.trim() : "#FF6B2B";

  bar.classList.remove("is-off", "anim-wave", "anim-breath");

  let mouseGlow = c1;
  if (eff === "off" || br === 0) {
    bar.classList.add("is-off");
    label.textContent = "LEDS OFF";
    mouseGlow = "#242a33";
  } else if (eff === "spectrum" || eff === "wave") {
    bar.style.background = "linear-gradient(90deg, #ff2244, #ffaa00, #00ff44, #00d8ff, #2a7bff, #ff3399, #ff2244)";
    bar.classList.add("anim-wave");
    label.textContent = `${eff.toUpperCase()} · ${br}%`;
    mouseGlow = "#00d8ff";
  } else if (eff === "breathing") {
    if (state.breathMode === "dual") {
      bar.style.background = `linear-gradient(90deg, ${c1}, ${c2})`;
      label.textContent = `DUAL BREATHING · ${br}%`;
    } else if (state.breathMode === "random") {
      bar.style.background = "linear-gradient(90deg, #00ff44, #00d8ff, #ff6b2b)";
      label.textContent = `RANDOM BREATHING · ${br}%`;
      mouseGlow = "#00ff44";
    } else {
      bar.style.background = c1;
      label.textContent = `BREATHING · ${br}%`;
    }
    bar.classList.add("anim-breath");
  } else {
    bar.style.background = c1;
    label.textContent = `${eff.toUpperCase()} · ${br}%`;
  }

  const opacity = eff === "off" ? 0.15 : Math.max(0.2, br / 100);
  if (logoLed) {
    logoLed.setAttribute("fill", mouseGlow);
    logoLed.setAttribute("opacity", String(opacity));
  }
  if (scrollLed) scrollLed.setAttribute("stroke", mouseGlow);
  if (underglow) {
    underglow.setAttribute("stroke", mouseGlow);
    underglow.setAttribute("opacity", String(opacity * 0.8));
  }
  if (ambient) {
    ambient.style.background = mouseGlow;
    ambient.style.opacity = eff === "off" ? "0.02" : String(Math.max(0.05, (br / 100) * 0.16));
  }
}

// --- Tab 3: Settings ---

function renderSettings() {
  const d = state.config.device;
  $("setting-mice-only").checked = Boolean(d.mice_only);
  $("setting-apply-light").checked = Boolean(d.apply_lighting_on_start);
  $("setting-normal-mode").checked = Boolean(d.ensure_normal_mode_on_start);
  $("setting-pid").value = d.product_id || "";
  $("setting-tx").value = d.transaction_id || "";
}

function renderElevationStatus(status) {
  const elevated = Boolean(status && status.is_elevated);
  const startupOn = Boolean(status && status.startup_enabled);
  const elevStartupOn = Boolean(status && status.elevated_startup_enabled);

  const pill = $("admin-status-pill");
  pill.textContent = elevated ? "Administrator" : "Standard";
  pill.classList.toggle("elevated", elevated);

  const btn = $("btn-restart-admin");
  btn.textContent = elevated ? "Running as Admin" : "Restart as Admin";
  btn.disabled = elevated;

  $("setting-startup").checked = startupOn;
  const elevToggle = $("setting-elevated-startup");
  elevToggle.checked = elevStartupOn;
  elevToggle.disabled = !elevated;

  $("elevated-startup-desc").textContent = elevated
    ? "Registers a Windows Task Scheduler logon task with highest privileges so Admin mode starts silently on boot (even on battery)."
    : "Click 'Restart as Admin' above first to enable UAC-free elevated startup at login.";

  const badge = $("runtime-badge");
  const baseText = isTauriRuntime() ? "Tauri v2 · Rust Core" : "Browser Preview Mode";
  badge.textContent = elevated ? `${baseText} · Admin` : baseText;
  badge.classList.toggle("elevated", elevated);
}

// --- Hardware Probe ---

async function probeMouse(notify = false) {
  setStatus("Probing connected Razer USB HID mouse…");
  try {
    const devices = await invokeBackend("probe_devices");
    const dot = $("device-dot");
    if (devices && devices.length > 0) {
      const d = devices[0];
      dot.classList.add("connected");
      $("device-name").textContent = d.product_name;
      $("device-meta").textContent = `PID 0x${d.product_id.toString(16).toUpperCase().padStart(4, "0")} · ${d.firmware_version || "HID"} · tx 0x${d.transaction_id.toString(16).toUpperCase().padStart(2, "0")}`;
      setStatus(`Connected: ${d.product_name}`, notify ? "success" : null);
    } else {
      dot.classList.remove("connected");
      $("device-name").textContent = "No Razer mouse found";
      $("device-meta").textContent = "Plug in mouse and click Probe";
      setStatus("No Razer Protocol 2.5 HID interface detected.", notify ? "error" : null);
    }
  } catch (err) {
    setStatus(`Probe error: ${err}`, notify ? "error" : null);
  }
}

// --- Initialization ---

async function init() {
  if (!isTauriRuntime()) {
    document.documentElement.classList.add("browser-preview");
  }

  initNavigation();

  // Populate action dropdown
  const actSel = $("action-type-select");
  for (const o of ACTION_OPTIONS) actSel.add(new Option(o.label, o.key));
  actSel.addEventListener("change", () => {
    const existing = getCurrentBindingMap()[state.selectedButton] || {};
    renderActionSubFields(actSel.value, existing);
  });

  // Populate effect cards with Lucide icons
  const effGrid = $("effect-grid");
  for (const ef of EFFECTS) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "effect-pill";
    b.dataset.effect = ef.key;
    b.innerHTML = `${ef.icon}<span>${ef.label}</span>`;
    b.addEventListener("click", () => {
      state.editingEffect = ef.key;
      syncLightingUiVisibility();
      updateLightingPreview();
    });
    effGrid.appendChild(b);
  }

  // Breathing segmented buttons
  document.querySelectorAll(".seg-btn").forEach((b) => {
    b.addEventListener("click", () => {
      state.breathMode = b.dataset.breath;
      syncLightingUiVisibility();
      updateLightingPreview();
    });
  });

  // Quick color swatches
  const swRow = $("quick-swatches");
  for (const sw of QUICK_COLORS) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "swatch";
    b.title = sw.name;
    b.style.background = sw.hex;
    b.addEventListener("click", () => {
      $("color1-hex").value = sw.hex;
      $("color1-picker").value = sw.hex.toLowerCase();
      if (state.editingEffect === "breathing" && state.breathMode === "random") {
        state.breathMode = "single";
        syncLightingUiVisibility();
      }
      updateLightingPreview();
    });
    swRow.appendChild(b);
  }

  // Color picker <-> hex input sync
  $("color1-picker").addEventListener("input", (e) => {
    $("color1-hex").value = e.target.value.toUpperCase();
    updateLightingPreview();
  });
  $("color1-hex").addEventListener("input", (e) => {
    if (/^#[0-9A-Fa-f]{6}$/.test(e.target.value.trim())) {
      $("color1-picker").value = e.target.value.trim().toLowerCase();
      updateLightingPreview();
    }
  });
  $("color2-picker").addEventListener("input", (e) => {
    $("color2-hex").value = e.target.value.toUpperCase();
    updateLightingPreview();
  });
  $("color2-hex").addEventListener("input", (e) => {
    if (/^#[0-9A-Fa-f]{6}$/.test(e.target.value.trim())) {
      $("color2-picker").value = e.target.value.trim().toLowerCase();
      updateLightingPreview();
    }
  });

  $("brightness-range").addEventListener("input", (e) => {
    const val = Number(e.target.value);
    $("brightness-value").textContent = `${val}%`;
    syncBrightnessSliderTrack(val);
    updateLightingPreview();
  });

  // Mouse SVG hotspots
  document.querySelectorAll(".hotspot").forEach((g) => {
    g.addEventListener("click", () => selectButton(g.dataset.trigger));
    g.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        selectButton(g.dataset.trigger);
      }
    });
  });

  // Profile actions
  $("profile-select").addEventListener("change", (e) => {
    state.activeProfile = e.target.value;
    $("btn-remove-profile").classList.toggle("hidden", state.activeProfile === "__global__");
    renderButtonList();
    renderButtonEditor();
  });

  $("btn-add-profile").addEventListener("click", () => {
    const raw = window.prompt("Enter Windows app executable name (e.g. chrome.exe, Code.exe):");
    if (!raw || !raw.trim()) return;
    let exe = raw.trim();
    if (!exe.toLowerCase().endsWith(".exe")) exe += ".exe";
    state.config.per_app_bindings[exe] ||= {};
    state.activeProfile = exe;
    renderProfiles();
    renderButtonList();
    renderButtonEditor();
    setStatus(`Editing per-app overrides for ${exe}.`, "info");
  });

  $("btn-remove-profile").addEventListener("click", async () => {
    if (state.activeProfile === "__global__") return;
    const removed = state.activeProfile;
    delete state.config.per_app_bindings[removed];
    state.activeProfile = "__global__";
    renderProfiles();
    renderButtonList();
    renderButtonEditor();
    try {
      await invokeBackend("save_config", { newConfig: state.config });
      setStatus(`Removed per-app overrides for ${removed}.`, "info");
    } catch (err) {
      setStatus(`Save error: ${err.message || err}`, "error");
    }
  });

  // Save / Reset button binding
  $("btn-reset-binding").addEventListener("click", async () => {
    getCurrentBindingMap()[state.selectedButton] = { type: "passthrough" };
    renderButtonList();
    renderButtonEditor();
    try {
      await invokeBackend("save_config", { newConfig: state.config });
      setStatus(`Reset ${state.selectedButton} to default.`, "info");
    } catch (err) {
      setStatus(`Save error: ${err.message || err}`, "error");
    }
  });

  $("btn-save-binding").addEventListener("click", async () => {
    try {
      const action = readActionFromEditor();
      getCurrentBindingMap()[state.selectedButton] = action;
      await invokeBackend("save_config", { newConfig: state.config });
      renderButtonList();
      setStatus(`Saved ${state.selectedButton} → ${summarizeAction(action)}`, "success");
    } catch (err) {
      setStatus(`Error: ${err.message || err}`, "error");
    }
  });

  // Lighting preset actions
  $("btn-new-preset").addEventListener("click", () => {
    const presets = state.config.lighting.presets;
    presets.push({
      name: `Custom Preset ${presets.length + 1}`,
      effect: "static",
      color: "#00FF00",
      direction: "right",
      speed: 2,
      zone: "all",
      brightness: 80,
    });
    state.selectedPresetIdx = presets.length - 1;
    renderPresetList();
    loadPresetIntoEditor(state.selectedPresetIdx);
    setStatus("Created new lighting preset.", "info");
  });

  $("btn-del-preset").addEventListener("click", async () => {
    const presets = state.config.lighting.presets;
    if (presets.length <= 1) {
      setStatus("Keep at least one lighting preset.", "error");
      return;
    }
    presets.splice(state.selectedPresetIdx, 1);
    state.selectedPresetIdx = Math.max(0, state.selectedPresetIdx - 1);
    state.config.lighting.active_preset = Math.min(state.config.lighting.active_preset, presets.length - 1);
    try {
      await invokeBackend("save_config", { newConfig: state.config });
      renderPresetList();
      loadPresetIntoEditor(state.selectedPresetIdx);
      setStatus("Deleted lighting preset.", "info");
    } catch (err) {
      setStatus(`Delete error: ${err.message || err}`, "error");
    }
  });

  $("btn-apply-live").addEventListener("click", async () => {
    try {
      const preset = buildPresetFromEditor();
      const ok = await invokeBackend("apply_lighting_preset", { preset });
      setStatus(
        ok ? `Applied '${preset.name}' live to mouse.` : "Mouse did not respond (click Probe to check connection).",
        ok ? "success" : "error"
      );
    } catch (err) {
      setStatus(`Lighting error: ${err}`, "error");
    }
  });

  $("btn-save-preset").addEventListener("click", async () => {
    try {
      const preset = buildPresetFromEditor();
      state.config.lighting.presets[state.selectedPresetIdx] = preset;
      state.config.lighting.active_preset = state.selectedPresetIdx;
      await invokeBackend("save_config", { newConfig: state.config });
      renderPresetList();
      const ok = await invokeBackend("apply_lighting_preset", { preset });
      setStatus(
        ok ? `Saved & applied '${preset.name}'.` : `Saved '${preset.name}' (mouse offline).`,
        ok ? "success" : "info"
      );
    } catch (err) {
      setStatus(`Error: ${err}`, "error");
    }
  });

  // Remapper & device actions
  $("remap-enabled-toggle").addEventListener("change", async (e) => {
    try {
      const enabled = await invokeBackend("set_remapping_enabled", { enabled: e.target.checked });
      $("remap-state-text").textContent = enabled ? "Active in tray" : "Paused";
      setStatus(enabled ? "Mouse button remapping enabled." : "Mouse button remapping paused.", "info");
    } catch (err) {
      setStatus(`Remapper toggle error: ${err.message || err}`, "error");
    }
  });

  $("btn-probe").addEventListener("click", () => probeMouse(true));
  $("btn-onboard").addEventListener("click", async () => {
    try {
      const ok = await invokeBackend("set_normal_mode");
      setStatus(
        ok ? "Mouse switched to Normal (Onboard) mode." : "Could not change mode (check Probe).",
        ok ? "success" : "error"
      );
    } catch (err) {
      setStatus(`Mode switch error: ${err.message || err}`, "error");
    }
  });

  // Settings actions
  $("btn-restart-admin").addEventListener("click", async () => {
    setStatus("Requesting Administrator permission…");
    try {
      await invokeBackend("restart_as_admin");
      if (!isTauriRuntime()) {
        renderElevationStatus(await invokeBackend("get_elevation_status"));
        setStatus("Preview switched to Administrator mode.", "success");
      }
    } catch (err) {
      setStatus(`Elevation failed: ${err.message || err}`, "error");
    }
  });

  $("setting-startup").addEventListener("change", async (e) => {
    try {
      const enabled = await invokeBackend("set_startup_enabled", { enabled: e.target.checked });
      renderElevationStatus(await invokeBackend("get_elevation_status"));
      setStatus(enabled ? "Auto-start with Windows enabled." : "Auto-start with Windows disabled.", "success");
    } catch (err) {
      e.target.checked = !e.target.checked;
      setStatus(`Startup toggle failed: ${err.message || err}`, "error");
    }
  });

  $("setting-elevated-startup").addEventListener("change", async (e) => {
    try {
      const status = await invokeBackend("set_elevated_startup_enabled", { enabled: e.target.checked });
      renderElevationStatus(status);
      setStatus(
        status.elevated_startup_enabled
          ? "Elevated startup enabled (no UAC prompt at login)."
          : "Elevated startup disabled (reverted to standard startup).",
        "success"
      );
    } catch (err) {
      e.target.checked = !e.target.checked;
      setStatus(`Elevated startup failed: ${err.message || err}`, "error");
    }
  });

  $("btn-save-settings").addEventListener("click", async () => {
    try {
      state.config.device.mice_only = $("setting-mice-only").checked;
      state.config.device.apply_lighting_on_start = $("setting-apply-light").checked;
      state.config.device.ensure_normal_mode_on_start = $("setting-normal-mode").checked;
      state.config.device.product_id = $("setting-pid").value.trim() || null;
      state.config.device.transaction_id = $("setting-tx").value.trim() || null;
      await invokeBackend("save_config", { newConfig: state.config });
      setStatus("Device settings saved.", "success");
    } catch (err) {
      setStatus(`Invalid settings: ${err}`, "error");
    }
  });

  $("btn-copy-config-path").addEventListener("click", async () => {
    const pathText = $("config-path-value").textContent || "";
    try {
      await navigator.clipboard.writeText(pathText);
      setStatus("Copied config path to clipboard.", "info");
    } catch {
      setStatus(pathText, "info");
    }
  });

  // Subscribe to live physical mouse button events from Rust backend
  if (window.__TAURI__ && window.__TAURI__.event && window.__TAURI__.event.listen) {
    window.__TAURI__.event.listen("mouse-trigger", (event) => {
      if (typeof event.payload === "string") {
        flashLiveTrigger(event.payload);
      }
    }).catch(() => {});
  }

  // Render defaults immediately so the UI is clickable even before backend IPC finishes
  renderProfiles();
  renderButtonList();
  renderButtonEditor();
  renderPresetList();
  loadPresetIntoEditor(state.selectedPresetIdx);
  renderSettings();

  // Load initial backend state
  $("runtime-badge").textContent = isTauriRuntime() ? "Tauri v2 · Rust Core" : "Browser Preview Mode";
  try {
    state.config = await invokeBackend("get_config");
    const remapOn = await invokeBackend("get_remapping_enabled");
    $("remap-enabled-toggle").checked = Boolean(remapOn);
    $("remap-state-text").textContent = remapOn ? "Active in tray" : "Paused";
    renderElevationStatus(await invokeBackend("get_elevation_status"));
    $("config-path-value").textContent = await invokeBackend("get_config_path");

    state.selectedPresetIdx = Math.min(
      state.config.lighting.active_preset || 0,
      Math.max(0, state.config.lighting.presets.length - 1)
    );

    renderProfiles();
    renderButtonList();
    renderButtonEditor();
    renderPresetList();
    loadPresetIntoEditor(state.selectedPresetIdx);
    renderSettings();
  } catch (err) {
    setStatus(`Backend init error: ${err.message || err}`, "error");
  }
  probeMouse(false);
}

window.addEventListener("error", (e) => {
  const el = document.getElementById("status-message");
  if (el) el.textContent = `UI error: ${e.message}`;
});
window.addEventListener("unhandledrejection", (e) => {
  const el = document.getElementById("status-message");
  if (el) el.textContent = `Async error: ${e.reason?.message || e.reason}`;
});

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", init);
} else {
  init();
}
