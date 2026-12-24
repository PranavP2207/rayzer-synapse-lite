import {
  DEFAULT_CONFIG,
  type AppConfig,
  type ElevationStatus,
  type LightingPresetConfig,
  type RazerDeviceInfo,
} from "@/lib/types"

interface TauriGlobal {
  core?: {
    invoke: <T = unknown>(cmd: string, args?: Record<string, unknown>) => Promise<T>
  }
  event?: {
    listen: <T = unknown>(
      event: string,
      handler: (e: { payload: T }) => void
    ) => Promise<() => void>
  }
}

declare global {
  interface Window {
    __TAURI__?: TauriGlobal
  }
}

export function isTauriRuntime(): boolean {
  return Boolean(window.__TAURI__?.core?.invoke)
}

const mockStore = {
  config: structuredClone(DEFAULT_CONFIG),
  remappingEnabled: true,
  startupEnabled: false,
  isElevated: false,
  elevatedStartupEnabled: false,
}

export async function invokeBackend<T = unknown>(
  cmd: string,
  args: Record<string, unknown> = {}
): Promise<T> {
  if (isTauriRuntime()) {
    return window.__TAURI__!.core!.invoke<T>(cmd, args)
  }

  switch (cmd) {
    case "get_config":
      return structuredClone(mockStore.config) as T
    case "save_config":
      mockStore.config = structuredClone(args.newConfig as AppConfig)
      return undefined as T
    case "probe_devices":
      return [
        {
          product_name: "Razer DeathAdder Essential",
          vendor_id: 0x1532,
          product_id: 0x0098,
          transaction_id: 0x1f,
          firmware_version: "v1.00",
          probed: true,
          looks_like_mouse: true,
        } satisfies RazerDeviceInfo,
      ] as T
    case "apply_lighting_preset":
    case "set_brightness":
    case "set_normal_mode":
      return true as T
    case "get_remapping_enabled":
      return mockStore.remappingEnabled as T
    case "set_remapping_enabled":
      mockStore.remappingEnabled = Boolean(args.enabled)
      return mockStore.remappingEnabled as T
    case "get_startup_enabled":
      return (mockStore.startupEnabled || mockStore.elevatedStartupEnabled) as T
    case "set_startup_enabled":
      mockStore.startupEnabled = Boolean(args.enabled)
      if (!mockStore.startupEnabled) mockStore.elevatedStartupEnabled = false
      return mockStore.startupEnabled as T
    case "get_elevation_status":
      return {
        is_elevated: mockStore.isElevated,
        startup_enabled: mockStore.startupEnabled || mockStore.elevatedStartupEnabled,
        elevated_startup_enabled: mockStore.elevatedStartupEnabled,
      } satisfies ElevationStatus as T
    case "set_elevated_startup_enabled":
      if (!mockStore.isElevated) {
        throw new Error("Click 'Restart as Admin' first to enable UAC-free elevated startup.")
      }
      mockStore.elevatedStartupEnabled = Boolean(args.enabled)
      mockStore.startupEnabled = true
      return {
        is_elevated: mockStore.isElevated,
        startup_enabled: mockStore.startupEnabled || mockStore.elevatedStartupEnabled,
        elevated_startup_enabled: mockStore.elevatedStartupEnabled,
      } satisfies ElevationStatus as T
    case "restart_as_admin":
      mockStore.isElevated = true
      return undefined as T
    case "get_config_path":
      return "%APPDATA%\\RayzerSynapseLite\\config.json" as T
    default:
      return undefined as T
  }
}

export function subscribeMouseTrigger(onTrigger: (triggerId: string) => void): () => void {
  let unlisten: (() => void) | null = null
  let cancelled = false

  if (window.__TAURI__?.event?.listen) {
    window.__TAURI__.event
      .listen<string>("mouse-trigger", (event) => {
        if (typeof event.payload === "string") {
          onTrigger(event.payload)
        }
      })
      .then((fn) => {
        if (cancelled) {
          fn()
        } else {
          unlisten = fn
        }
      })
      .catch(() => {})
  }

  return () => {
    cancelled = true
    if (unlisten) unlisten()
  }
}

export type { LightingPresetConfig }
