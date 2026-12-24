import * as React from "react"
import {
  CheckIcon,
  CopyIcon,
  MonitorIcon,
  MoonIcon,
  ShieldCheckIcon,
  SunIcon,
} from "lucide-react"
import { toast } from "sonner"

import { useTheme } from "@/components/theme-provider"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  Field,
  FieldContent,
  FieldDescription,
  FieldGroup,
  FieldLabel,
  FieldTitle,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
  InputGroupInput,
} from "@/components/ui/input-group"
import { Separator } from "@/components/ui/separator"
import { Switch } from "@/components/ui/switch"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import type { AppConfig, ElevationStatus } from "@/lib/types"

interface SettingsViewProps {
  config: AppConfig
  configPath: string
  elevation: ElevationStatus
  onSaveConfig: (next: AppConfig) => Promise<void>
  onRestartAsAdmin: () => Promise<void>
  onToggleStartup: (enabled: boolean) => Promise<void>
  onToggleElevatedStartup: (enabled: boolean) => Promise<void>
}

export function SettingsView({
  config,
  configPath,
  elevation,
  onSaveConfig,
  onRestartAsAdmin,
  onToggleStartup,
  onToggleElevatedStartup,
}: SettingsViewProps) {
  const { theme, setTheme } = useTheme()

  const [miceOnly, setMiceOnly] = React.useState(config.device.mice_only)
  const [applyLight, setApplyLight] = React.useState(config.device.apply_lighting_on_start)
  const [normalMode, setNormalMode] = React.useState(
    config.device.ensure_normal_mode_on_start
  )
  const [pidOverride, setPidOverride] = React.useState(config.device.product_id ?? "")
  const [txOverride, setTxOverride] = React.useState(config.device.transaction_id ?? "")

  React.useEffect(() => {
    setMiceOnly(config.device.mice_only)
    setApplyLight(config.device.apply_lighting_on_start)
    setNormalMode(config.device.ensure_normal_mode_on_start)
    setPidOverride(config.device.product_id ?? "")
    setTxOverride(config.device.transaction_id ?? "")
  }, [config.device])

  async function handleSaveDeviceSettings() {
    const next = structuredClone(config)
    next.device.mice_only = miceOnly
    next.device.apply_lighting_on_start = applyLight
    next.device.ensure_normal_mode_on_start = normalMode
    next.device.product_id = pidOverride.trim() || null
    next.device.transaction_id = txOverride.trim() || null
    try {
      await onSaveConfig(next)
      toast.success("Device settings saved")
    } catch (err) {
      toast.error(err instanceof Error ? err.message : String(err))
    }
  }

  async function handleCopyPath() {
    try {
      await navigator.clipboard.writeText(configPath)
      toast.info("Copied config file path")
    } catch {
      toast.info(configPath)
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col gap-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-xl font-semibold tracking-tight">Settings &amp; Startup</h1>
          <p className="text-sm text-muted-foreground">
            Closing this window destroys WebView2 completely, leaving only the ~4 MB Rust tray engine active.
          </p>
        </div>

        <Button onClick={handleSaveDeviceSettings}>
          <CheckIcon data-icon="inline-start" />
          Save Settings
        </Button>
      </div>

      <div className="flex max-w-3xl flex-col gap-4 pb-6">
        {/* Permissions & Startup */}
        <Card>
          <CardHeader>
            <CardTitle>Permissions &amp; Startup</CardTitle>
            <CardDescription>
              Run as Administrator to work over elevated windows (Task Manager, Admin terminals, games).
            </CardDescription>
          </CardHeader>
          <CardContent>
            <FieldGroup>
              <Field orientation="horizontal">
                <FieldContent>
                  <div className="flex items-center gap-2">
                    <FieldTitle>Administrator Mode</FieldTitle>
                    <Badge variant={elevation.is_elevated ? "default" : "secondary"}>
                      {elevation.is_elevated ? "Administrator" : "Standard"}
                    </Badge>
                  </div>
                  <FieldDescription>
                    Required by Windows UIPI so mouse remapping &amp; app switching work while Admin windows are focused.
                  </FieldDescription>
                </FieldContent>
                <Button
                  variant={elevation.is_elevated ? "secondary" : "outline"}
                  size="sm"
                  disabled={elevation.is_elevated}
                  onClick={onRestartAsAdmin}
                >
                  <ShieldCheckIcon data-icon="inline-start" />
                  {elevation.is_elevated ? "Running as Admin" : "Restart as Admin"}
                </Button>
              </Field>

              <Separator />

              <Field orientation="horizontal">
                <FieldContent>
                  <FieldLabel htmlFor="setting-startup">
                    Start silently with Windows
                  </FieldLabel>
                  <FieldDescription>
                    Boots straight to the system tray (--minimized) at ~4 MB RAM without opening WebView2.
                  </FieldDescription>
                </FieldContent>
                <Switch
                  id="setting-startup"
                  checked={elevation.startup_enabled}
                  onCheckedChange={onToggleStartup}
                />
              </Field>

              <Separator />

              <Field orientation="horizontal" data-disabled={!elevation.is_elevated || undefined}>
                <FieldContent>
                  <FieldLabel htmlFor="setting-elevated-startup">
                    Start elevated at login (no UAC prompt)
                  </FieldLabel>
                  <FieldDescription>
                    {elevation.is_elevated
                      ? "Registers a Windows Task Scheduler logon task with highest privileges (works on battery too)."
                      : "Click 'Restart as Admin' above first to enable UAC-free elevated startup at login."}
                  </FieldDescription>
                </FieldContent>
                <Switch
                  id="setting-elevated-startup"
                  checked={elevation.elevated_startup_enabled}
                  disabled={!elevation.is_elevated}
                  onCheckedChange={onToggleElevatedStartup}
                />
              </Field>
            </FieldGroup>
          </CardContent>
        </Card>

        {/* Hardware & Device */}
        <Card>
          <CardHeader>
            <CardTitle>Hardware &amp; Device</CardTitle>
            <CardDescription>
              Configure USB HID detection and launch behavior for your Razer mouse.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <FieldGroup>
              <Field orientation="horizontal">
                <FieldContent>
                  <FieldLabel htmlFor="setting-mice-only">Target Razer mice only</FieldLabel>
                  <FieldDescription>
                    Skips Razer keyboards, headsets, and mats unless a Product ID is set below.
                  </FieldDescription>
                </FieldContent>
                <Switch
                  id="setting-mice-only"
                  checked={miceOnly}
                  onCheckedChange={setMiceOnly}
                />
              </Field>

              <Separator />

              <Field orientation="horizontal">
                <FieldContent>
                  <FieldLabel htmlFor="setting-apply-light">
                    Apply active RGB lighting on launch
                  </FieldLabel>
                  <FieldDescription>
                    Restores your selected lighting preset automatically when the tray app starts.
                  </FieldDescription>
                </FieldContent>
                <Switch
                  id="setting-apply-light"
                  checked={applyLight}
                  onCheckedChange={setApplyLight}
                />
              </Field>

              <Separator />

              <Field orientation="horizontal">
                <FieldContent>
                  <FieldLabel htmlFor="setting-normal-mode">
                    Ensure Normal (Onboard) mouse mode on launch
                  </FieldLabel>
                  <FieldDescription>
                    Keeps hardware buttons and onboard DPI working cleanly without Razer Synapse running.
                  </FieldDescription>
                </FieldContent>
                <Switch
                  id="setting-normal-mode"
                  checked={normalMode}
                  onCheckedChange={setNormalMode}
                />
              </Field>
            </FieldGroup>
          </CardContent>
        </Card>

        {/* Appearance & Advanced */}
        <Card>
          <CardHeader>
            <CardTitle>Appearance &amp; Advanced Overrides</CardTitle>
            <CardDescription>
              Theme preference, optional USB HID overrides, and local configuration path.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <FieldGroup>
              <Field orientation="horizontal">
                <FieldContent>
                  <FieldTitle id="theme-label">Theme</FieldTitle>
                  <FieldDescription>
                    Choose the visual theme for the Settings window.
                  </FieldDescription>
                </FieldContent>
                <ToggleGroup
                  type="single"
                  variant="outline"
                  spacing={2}
                  aria-labelledby="theme-label"
                  value={theme}
                  onValueChange={(v) => {
                    if (v === "dark" || v === "light" || v === "system") setTheme(v)
                  }}
                >
                  <ToggleGroupItem value="dark">
                    <MoonIcon />
                    Dark
                  </ToggleGroupItem>
                  <ToggleGroupItem value="light">
                    <SunIcon />
                    Light
                  </ToggleGroupItem>
                  <ToggleGroupItem value="system">
                    <MonitorIcon />
                    System
                  </ToggleGroupItem>
                </ToggleGroup>
              </Field>

              <Separator />

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <Field>
                  <FieldLabel htmlFor="setting-pid">Product ID Override (hex)</FieldLabel>
                  <Input
                    id="setting-pid"
                    value={pidOverride}
                    onChange={(e) => setPidOverride(e.target.value)}
                    placeholder="Auto-detect (e.g. 0x0098)"
                    className="font-mono"
                  />
                </Field>
                <Field>
                  <FieldLabel htmlFor="setting-tx">Transaction ID Override (hex)</FieldLabel>
                  <Input
                    id="setting-tx"
                    value={txOverride}
                    onChange={(e) => setTxOverride(e.target.value)}
                    placeholder="Auto-probe (e.g. 0x1F or 0x3F)"
                    className="font-mono"
                  />
                </Field>
              </div>

              <Field>
                <FieldLabel htmlFor="config-path">Configuration File</FieldLabel>
                <InputGroup>
                  <InputGroupInput
                    id="config-path"
                    readOnly
                    value={configPath}
                    className="font-mono text-xs"
                  />
                  <InputGroupAddon align="inline-end">
                    <InputGroupButton variant="secondary" onClick={handleCopyPath}>
                      <CopyIcon data-icon="inline-start" />
                      Copy
                    </InputGroupButton>
                  </InputGroupAddon>
                </InputGroup>
              </Field>
            </FieldGroup>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
