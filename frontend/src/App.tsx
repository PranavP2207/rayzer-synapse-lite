import * as React from "react"
import { cn } from "cn"
import {
  CpuIcon,
  MouseIcon,
  RefreshCwIcon,
  ShieldCheckIcon,
  SlidersHorizontalIcon,
  SparklesIcon,
} from "lucide-react"
import { toast } from "sonner"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Separator } from "@/components/ui/separator"
import { Toaster } from "@/components/ui/sonner"
import { Switch } from "@/components/ui/switch"
import { ButtonsView } from "@/components/ButtonsView"
import { LightingView } from "@/components/LightingView"
import { SettingsView } from "@/components/SettingsView"
import {
  invokeBackend,
  isTauriRuntime,
  subscribeMouseTrigger,
} from "@/lib/backend"
import {
  DEFAULT_CONFIG,
  type AppConfig,
  type ElevationStatus,
  type LightingPresetConfig,
  type RazerDeviceInfo,
} from "@/lib/types"

type TabId = "buttons" | "lighting" | "settings"

const NAV_ITEMS: { id: TabId; label: string; icon: React.ComponentType }[] = [
  { id: "buttons", label: "Mouse Buttons", icon: MouseIcon },
  { id: "lighting", label: "RGB Lighting", icon: SparklesIcon },
  { id: "settings", label: "Settings", icon: SlidersHorizontalIcon },
]

export function App() {
  const [activeTab, setActiveTab] = React.useState<TabId>("buttons")
  const [config, setConfig] = React.useState<AppConfig>(() =>
    structuredClone(DEFAULT_CONFIG)
  )
  const [remappingEnabled, setRemappingEnabled] = React.useState<boolean>(true)
  const [elevation, setElevation] = React.useState<ElevationStatus>({
    is_elevated: false,
    startup_enabled: false,
    elevated_startup_enabled: false,
  })
  const [configPath, setConfigPath] = React.useState<string>(
    "%APPDATA%\\RayzerSynapseLite\\config.json"
  )
  const [device, setDevice] = React.useState<RazerDeviceInfo | null>(null)
  const [probing, setProbing] = React.useState<boolean>(false)
  const [activeTrigger, setActiveTrigger] = React.useState<string | null>(null)
  const [ledPreview, setLedPreview] = React.useState({
    color: "#44D62C",
    opacity: 0.85,
  })

  const triggerTimerRef = React.useRef<number | null>(null)

  const handlePreviewChange = React.useCallback((color: string, opacity: number) => {
    setLedPreview({ color, opacity })
  }, [])

  const probeMouse = React.useCallback(async (notify: boolean) => {
    setProbing(true)
    try {
      const devices = await invokeBackend<RazerDeviceInfo[]>("probe_devices")
      if (devices && devices.length > 0) {
        setDevice(devices[0])
        if (notify) toast.success(`Connected: ${devices[0].product_name}`)
      } else {
        setDevice(null)
        if (notify) toast.error("No Razer Protocol 2.5 mouse detected")
      }
    } catch (err) {
      if (notify) toast.error(`Probe failed: ${err}`)
    } finally {
      setProbing(false)
    }
  }, [])

  React.useEffect(() => {
    let active = true
    async function load() {
      try {
        const [cfg, remapOn, elev, cfgPath] = await Promise.all([
          invokeBackend<AppConfig>("get_config"),
          invokeBackend<boolean>("get_remapping_enabled"),
          invokeBackend<ElevationStatus>("get_elevation_status"),
          invokeBackend<string>("get_config_path"),
        ])
        if (!active) return
        if (cfg) setConfig(cfg)
        setRemappingEnabled(Boolean(remapOn))
        if (elev) setElevation(elev)
        if (cfgPath) setConfigPath(cfgPath)
      } catch (err) {
        toast.error(`Backend init error: ${err}`)
      }
      if (active) probeMouse(false)
    }
    load()
    return () => {
      active = false
    }
  }, [probeMouse])

  React.useEffect(() => {
    return subscribeMouseTrigger((triggerId) => {
      setActiveTrigger(triggerId)
      if (triggerTimerRef.current) window.clearTimeout(triggerTimerRef.current)
      triggerTimerRef.current = window.setTimeout(() => {
        setActiveTrigger(null)
      }, 900)
    })
  }, [])

  async function handleSaveConfig(next: AppConfig) {
    await invokeBackend("save_config", { newConfig: next })
    setConfig(next)
  }

  async function handleApplyPreset(preset: LightingPresetConfig): Promise<boolean> {
    return invokeBackend<boolean>("apply_lighting_preset", { preset })
  }

  async function handleToggleRemap(checked: boolean) {
    try {
      const enabled = await invokeBackend<boolean>("set_remapping_enabled", {
        enabled: checked,
      })
      setRemappingEnabled(Boolean(enabled))
      toast.info(enabled ? "Button remapping active" : "Button remapping paused")
    } catch (err) {
      toast.error(`Remapper toggle error: ${err}`)
    }
  }

  async function handleSetOnboardMode() {
    try {
      const ok = await invokeBackend<boolean>("set_normal_mode")
      if (ok) {
        toast.success("Switched mouse to Normal (Onboard) mode")
      } else {
        toast.error("Could not switch mode — click Probe to check connection")
      }
    } catch (err) {
      toast.error(`Mode switch error: ${err}`)
    }
  }

  async function handleRestartAsAdmin() {
    try {
      await invokeBackend("restart_as_admin")
      if (!isTauriRuntime()) {
        const nextElev = await invokeBackend<ElevationStatus>("get_elevation_status")
        setElevation(nextElev)
        toast.success("Preview switched to Administrator mode")
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : String(err))
    }
  }

  async function handleToggleStartup(enabled: boolean) {
    try {
      await invokeBackend<boolean>("set_startup_enabled", { enabled })
      const nextElev = await invokeBackend<ElevationStatus>("get_elevation_status")
      setElevation(nextElev)
      toast.success(
        enabled ? "Auto-start with Windows enabled" : "Auto-start with Windows disabled"
      )
    } catch (err) {
      toast.error(err instanceof Error ? err.message : String(err))
    }
  }

  async function handleToggleElevatedStartup(enabled: boolean) {
    try {
      const nextElev = await invokeBackend<ElevationStatus>(
        "set_elevated_startup_enabled",
        { enabled }
      )
      setElevation(nextElev)
      toast.success(
        nextElev.elevated_startup_enabled
          ? "Elevated startup enabled (no UAC prompt at login)"
          : "Elevated startup disabled (reverted to standard startup)"
      )
    } catch (err) {
      toast.error(err instanceof Error ? err.message : String(err))
    }
  }

  return (
    <div className="grid h-screen grid-cols-[244px_1fr] overflow-hidden bg-background text-foreground">
      {/* Sidebar */}
      <aside className="flex flex-col gap-4 border-r bg-sidebar p-3.5 text-sidebar-foreground">
        {/* Brand */}
        <div className="flex items-center gap-2.5 px-1.5 py-1">
          <div className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-primary text-sm font-bold text-primary-foreground">
            R
          </div>
          <div className="flex min-w-0 flex-col">
            <span className="truncate text-sm font-semibold leading-tight">
              Rayzer Lite
            </span>
            <span className="text-xs text-muted-foreground">v0.2.1 · Native Rust</span>
          </div>
        </div>

        {/* Navigation */}
        <nav className="flex flex-col gap-1" aria-label="Primary navigation">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const isActive = activeTab === id
            return (
              <Button
                key={id}
                variant={isActive ? "secondary" : "ghost"}
                className={cn(
                  "w-full justify-start",
                  isActive && "font-semibold text-foreground"
                )}
                onClick={() => setActiveTab(id)}
              >
                <Icon data-icon="inline-start" />
                {label}
              </Button>
            )
          })}
        </nav>

        {/* Bottom Status Cards */}
        <div className="mt-auto flex flex-col gap-2.5">
          <Card>
            <CardContent className="flex items-center justify-between gap-2 p-3">
              <div className="flex flex-col">
                <span className="text-xs font-semibold">Button Remapper</span>
                <span className="text-xs text-muted-foreground">
                  {remappingEnabled ? "Active in tray" : "Paused"}
                </span>
              </div>
              <Switch
                checked={remappingEnabled}
                onCheckedChange={handleToggleRemap}
                aria-label="Toggle button remapping"
              />
            </CardContent>
          </Card>

          <Card>
            <CardContent className="flex flex-col gap-2.5 p-3">
              <div className="flex flex-col gap-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-medium text-muted-foreground">
                    Razer HID Mouse
                  </span>
                  <Badge variant={device ? "default" : "secondary"}>
                    {device ? "Online" : "Offline"}
                  </Badge>
                </div>
                <span className="text-xs font-semibold leading-snug">
                  {device ? device.product_name : "No Razer mouse found"}
                </span>
              </div>
              <span className="truncate font-mono text-[11px] text-muted-foreground">
                {device
                  ? `PID 0x${device.product_id.toString(16).toUpperCase().padStart(4, "0")} · ${device.firmware_version || "HID"} · tx 0x${device.transaction_id.toString(16).toUpperCase().padStart(2, "0")}`
                  : "USB HID Protocol 2.5"}
              </span>
              <div className="grid grid-cols-2 gap-1.5">
                <Button
                  variant="outline"
                  size="sm"
                  disabled={probing}
                  onClick={() => probeMouse(true)}
                >
                  <RefreshCwIcon
                    data-icon="inline-start"
                    className={cn(probing && "animate-spin")}
                  />
                  Probe
                </Button>
                <Button variant="outline" size="sm" onClick={handleSetOnboardMode}>
                  <CpuIcon data-icon="inline-start" />
                  Onboard
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-col overflow-hidden">
        <main className="min-h-0 flex-1 overflow-y-auto p-6">
          {activeTab === "buttons" && (
            <ButtonsView
              config={config}
              activeTrigger={activeTrigger}
              ledColor={ledPreview.color}
              ledOpacity={ledPreview.opacity}
              onSaveConfig={handleSaveConfig}
            />
          )}
          {activeTab === "lighting" && (
            <LightingView
              config={config}
              connectedDevice={device}
              onSaveConfig={handleSaveConfig}
              onApplyPreset={handleApplyPreset}
              onPreviewChange={handlePreviewChange}
            />
          )}
          {activeTab === "settings" && (
            <SettingsView
              config={config}
              configPath={configPath}
              elevation={elevation}
              onSaveConfig={handleSaveConfig}
              onRestartAsAdmin={handleRestartAsAdmin}
              onToggleStartup={handleToggleStartup}
              onToggleElevatedStartup={handleToggleElevatedStartup}
            />
          )}
        </main>

        <Separator />
        <footer className="flex items-center justify-between px-6 py-2 text-xs text-muted-foreground">
          <span>
            {device
              ? `Connected to ${device.product_name}`
              : "Ready — click Probe to detect a Razer mouse"}
          </span>
          <div className="flex items-center gap-2">
            {elevation.is_elevated && (
              <Badge variant="outline">
                <ShieldCheckIcon data-icon="inline-start" />
                Administrator
              </Badge>
            )}
            <span className="font-mono">
              {isTauriRuntime() ? "Tauri v2 · Rust Core" : "Browser Preview"}
            </span>
          </div>
        </footer>
      </div>

      <Toaster position="bottom-right" />
    </div>
  )
}

export default App
