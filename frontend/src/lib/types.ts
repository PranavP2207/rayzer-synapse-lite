export type ActionConfig =
  | { type: "passthrough" }
  | { type: "switch_app" }
  | { type: "app_switcher" }
  | { type: "cycle_apps"; direction: "next" | "prev" }
  | { type: "task_view" }
  | { type: "desktop_prev" }
  | { type: "desktop_next" }
  | { type: "focus_app"; exe: string; launch?: string }
  | { type: "hotkey"; keys: string; hold?: boolean }
  | { type: "media"; command: string }
  | { type: "mouse"; command: string }
  | { type: "lighting_next" }

export interface DeviceConfig {
  product_id: string | null
  transaction_id: string | null
  mice_only: boolean
  apply_lighting_on_start: boolean
  ensure_normal_mode_on_start: boolean
}

export interface LightingPresetConfig {
  name: string
  effect: "static" | "breathing" | "spectrum" | "wave" | "reactive" | "off"
  color?: string
  color2?: string
  direction: "left" | "right"
  speed: number
  zone: "all" | "logo" | "scroll" | "backlight" | "left" | "right"
  brightness?: number
}

export interface LightingConfig {
  active_preset: number
  presets: LightingPresetConfig[]
}

export interface AppConfig {
  device: DeviceConfig
  bindings: Record<string, ActionConfig>
  per_app_bindings: Record<string, Record<string, ActionConfig>>
  lighting: LightingConfig
}

export interface RazerDeviceInfo {
  product_name: string
  vendor_id: number
  product_id: number
  transaction_id: number
  firmware_version?: string | null
  probed: boolean
  looks_like_mouse: boolean
}

export interface ElevationStatus {
  is_elevated: boolean
  startup_enabled: boolean
  elevated_startup_enabled: boolean
}

export interface ButtonMeta {
  id: string
  shortLabel: string
  name: string
  desc: string
}

export const BUTTON_CATALOG: ButtonMeta[] = [
  { id: "xbutton1", shortLabel: "M4", name: "Side Back (M4)", desc: "Lower thumb side button" },
  { id: "xbutton2", shortLabel: "M5", name: "Side Forward (M5)", desc: "Upper thumb side button" },
  { id: "middle", shortLabel: "M3", name: "Scroll Click", desc: "Pressing the scroll wheel" },
  { id: "hwheel_left", shortLabel: "Tilt L", name: "Tilt Left", desc: "Pushing the scroll wheel left" },
  { id: "hwheel_right", shortLabel: "Tilt R", name: "Tilt Right", desc: "Pushing the scroll wheel right" },
  { id: "f13", shortLabel: "F13", name: "Extra 1 (F13)", desc: "DPI or Clutch button saved as F13 in onboard memory" },
  { id: "f14", shortLabel: "F14", name: "Extra 2 (F14)", desc: "Extra onboard button saved as F14" },
  { id: "f15", shortLabel: "F15", name: "Extra 3 (F15)", desc: "Extra onboard button saved as F15" },
]

export const ACTION_OPTIONS = [
  { key: "passthrough", label: "Default (No Remap)" },
  { key: "switch_app", label: "Switch to Previous App (Alt+Tab)" },
  { key: "app_switcher", label: "App Switcher Overlay (Ctrl+Alt+Tab)" },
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
] as const

export const MEDIA_OPTIONS = [
  { key: "play_pause", label: "Play / Pause" },
  { key: "next", label: "Next Track" },
  { key: "prev", label: "Previous Track" },
  { key: "vol_up", label: "Volume Up" },
  { key: "vol_down", label: "Volume Down" },
  { key: "mute", label: "Mute Audio" },
  { key: "stop", label: "Stop" },
] as const

export const MOUSE_OPTIONS = [
  { key: "double_click", label: "Double Click" },
  { key: "middle_click", label: "Middle Click" },
  { key: "back", label: "Browser Back" },
  { key: "forward", label: "Browser Forward" },
] as const

export const QUICK_COLORS = [
  { name: "Razer Green", hex: "#00FF00" },
  { name: "Cyber Cyan", hex: "#00D8FF" },
  { name: "Solar Ember", hex: "#FF6B2B" },
  { name: "Crimson", hex: "#FF2244" },
  { name: "Amber Gold", hex: "#FFBB00" },
  { name: "Cobalt", hex: "#2A7BFF" },
  { name: "Hot Pink", hex: "#FF3399" },
  { name: "Pure White", hex: "#FFFFFF" },
] as const

export const DEFAULT_CONFIG: AppConfig = {
  device: {
    product_id: null,
    transaction_id: null,
    mice_only: true,
    apply_lighting_on_start: true,
    ensure_normal_mode_on_start: true,
  },
  bindings: {
    xbutton1: { type: "switch_app" },
    xbutton2: { type: "app_switcher" },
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
}

export function actionToUiKey(action?: ActionConfig): string {
  if (!action || action.type === "passthrough") return "passthrough"
  if (action.type === "cycle_apps") {
    return action.direction === "prev" ? "cycle_apps_prev" : "cycle_apps_next"
  }
  return action.type
}

export function summarizeAction(action?: ActionConfig): string {
  const key = actionToUiKey(action)
  if (action?.type === "hotkey") return `${action.keys}${action.hold ? " (Hold)" : ""}`
  if (action?.type === "focus_app") return `Focus ${action.exe}`
  if (action?.type === "media") {
    return MEDIA_OPTIONS.find((m) => m.key === action.command)?.label ?? action.command
  }
  if (action?.type === "mouse") {
    return MOUSE_OPTIONS.find((m) => m.key === action.command)?.label ?? action.command
  }
  return ACTION_OPTIONS.find((o) => o.key === key)?.label ?? "Default"
}
