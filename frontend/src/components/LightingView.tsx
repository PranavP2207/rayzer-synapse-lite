import * as React from "react"
import { cn } from "cn"
import {
  CheckIcon,
  CircleDotIcon,
  InfoIcon,
  PlayIcon,
  PlusIcon,
  PowerOffIcon,
  SunIcon,
  Trash2Icon,
  WavesIcon,
  WindIcon,
  ZapIcon,
} from "lucide-react"
import { toast } from "sonner"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { ScrollArea } from "@/components/ui/scroll-area"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Slider } from "@/components/ui/slider"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import {
  QUICK_COLORS,
  type AppConfig,
  type LightingPresetConfig,
  type RazerDeviceInfo,
} from "@/lib/types"

interface LightingViewProps {
  config: AppConfig
  connectedDevice: RazerDeviceInfo | null
  onSaveConfig: (next: AppConfig) => Promise<void>
  onApplyPreset: (preset: LightingPresetConfig) => Promise<boolean>
  onPreviewChange: (color: string, opacity: number) => void
}

type BreathMode = "single" | "dual" | "random"

const EFFECT_ITEMS = [
  { key: "static", label: "Static", icon: CircleDotIcon },
  { key: "breathing", label: "Breathing", icon: WindIcon },
  { key: "spectrum", label: "Spectrum", icon: SunIcon },
  { key: "wave", label: "Wave", icon: WavesIcon },
  { key: "reactive", label: "Reactive", icon: ZapIcon },
  { key: "off", label: "Off", icon: PowerOffIcon },
] as const

function presetSwatchBackground(p: LightingPresetConfig): string {
  if (p.effect === "off") return "var(--muted)"
  if (p.effect === "spectrum" || p.effect === "wave") {
    return "linear-gradient(135deg,#ff2244,#00ff44,#00d8ff)"
  }
  return p.color || "#00D8FF"
}

export function LightingView({
  config,
  connectedDevice,
  onSaveConfig,
  onApplyPreset,
  onPreviewChange,
}: LightingViewProps) {
  const [selectedIdx, setSelectedIdx] = React.useState<number>(
    Math.min(config.lighting.active_preset || 0, Math.max(0, config.lighting.presets.length - 1))
  )

  const currentPreset =
    config.lighting.presets[selectedIdx] ?? config.lighting.presets[0]

  const [name, setName] = React.useState(currentPreset?.name ?? "Razer Green Static")
  const [effect, setEffect] = React.useState<LightingPresetConfig["effect"]>(
    currentPreset?.effect ?? "static"
  )
  const [breathMode, setBreathMode] = React.useState<BreathMode>("single")
  const [color1, setColor1] = React.useState(currentPreset?.color ?? "#00FF00")
  const [color2, setColor2] = React.useState(currentPreset?.color2 ?? "#FF6B2B")
  const [brightness, setBrightness] = React.useState(currentPreset?.brightness ?? 80)
  const [zone, setZone] = React.useState<LightingPresetConfig["zone"]>(
    currentPreset?.zone ?? "all"
  )
  const [direction, setDirection] = React.useState<"left" | "right">(
    currentPreset?.direction ?? "right"
  )
  const [speed, setSpeed] = React.useState<string>(String(currentPreset?.speed ?? 2))

  React.useEffect(() => {
    const p = config.lighting.presets[selectedIdx]
    if (!p) return
    setName(p.name)
    setEffect(p.effect)
    setColor1((p.color || "#00FF00").toUpperCase())
    setColor2((p.color2 || "#FF6B2B").toUpperCase())
    if (p.effect === "breathing") {
      setBreathMode(p.color ? (p.color2 ? "dual" : "single") : "random")
    } else {
      setBreathMode("single")
    }
    setBrightness(p.brightness ?? 80)
    setZone(p.zone || "all")
    setDirection(p.direction || "right")
    setSpeed(String(p.speed || 2))
  }, [selectedIdx, config.lighting.presets])

  const validC1 = /^#[0-9A-Fa-f]{6}$/.test(color1) ? color1 : "#00FF00"
  const validC2 = /^#[0-9A-Fa-f]{6}$/.test(color2) ? color2 : "#FF6B2B"

  React.useEffect(() => {
    const glow =
      effect === "off" || brightness === 0
        ? "#262626"
        : effect === "spectrum" || effect === "wave"
          ? "#00D8FF"
          : effect === "breathing" && breathMode === "random"
            ? "#00FF44"
            : validC1
    const opacity = effect === "off" ? 0.15 : Math.max(0.2, brightness / 100)
    onPreviewChange(glow, opacity)
  }, [effect, breathMode, brightness, validC1, onPreviewChange])

  function buildPreset(): LightingPresetConfig {
    const preset: LightingPresetConfig = {
      name: name.trim() || `${effect} Preset`,
      effect,
      direction,
      speed: Number(speed) || 2,
      zone,
      brightness,
    }
    if (effect === "static" || effect === "reactive") {
      preset.color = validC1.toUpperCase()
    } else if (effect === "breathing" && breathMode !== "random") {
      preset.color = validC1.toUpperCase()
      if (breathMode === "dual") {
        preset.color2 = validC2.toUpperCase()
      }
    }
    return preset
  }

  async function handleApplyLive() {
    try {
      const preset = buildPreset()
      const ok = await onApplyPreset(preset)
      if (ok) {
        toast.success(`Applied '${preset.name}' live to mouse`)
      } else {
        toast.error("Mouse did not respond (click Probe in the sidebar)")
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : String(err))
    }
  }

  async function handleSavePreset() {
    try {
      const preset = buildPreset()
      const next = structuredClone(config)
      next.lighting.presets[selectedIdx] = preset
      next.lighting.active_preset = selectedIdx
      await onSaveConfig(next)
      const ok = await onApplyPreset(preset)
      if (ok) {
        toast.success(`Saved & applied '${preset.name}'`)
      } else {
        toast.info(`Saved '${preset.name}' (mouse offline)`)
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : String(err))
    }
  }

  function handleNewPreset() {
    const next = structuredClone(config)
    next.lighting.presets.push({
      name: `Custom Preset ${next.lighting.presets.length + 1}`,
      effect: "static",
      color: "#00FF00",
      direction: "right",
      speed: 2,
      zone: "all",
      brightness: 80,
    })
    const newIdx = next.lighting.presets.length - 1
    onSaveConfig(next)
      .then(() => {
        setSelectedIdx(newIdx)
        toast.info("Created new lighting preset")
      })
      .catch((err) => toast.error(String(err)))
  }

  async function handleDeletePreset() {
    if (config.lighting.presets.length <= 1) {
      toast.error("Keep at least one lighting preset.")
      return
    }
    const next = structuredClone(config)
    next.lighting.presets.splice(selectedIdx, 1)
    const nextIdx = Math.max(0, selectedIdx - 1)
    next.lighting.active_preset = Math.min(
      next.lighting.active_preset,
      next.lighting.presets.length - 1
    )
    try {
      await onSaveConfig(next)
      setSelectedIdx(nextIdx)
      toast.info("Deleted lighting preset")
    } catch (err) {
      toast.error(err instanceof Error ? err.message : String(err))
    }
  }

  const needsColor =
    effect === "static" ||
    effect === "reactive" ||
    (effect === "breathing" && breathMode !== "random")

  const previewStyle: React.CSSProperties =
    effect === "off" || brightness === 0
      ? {}
      : effect === "spectrum" || effect === "wave"
        ? {
            background:
              "linear-gradient(90deg,#ff2244,#ffaa00,#00ff44,#00d8ff,#2a7bff,#ff3399,#ff2244)",
          }
        : effect === "breathing" && breathMode === "dual"
          ? { background: `linear-gradient(90deg, ${validC1}, ${validC2})` }
          : effect === "breathing" && breathMode === "random"
            ? { background: "linear-gradient(90deg, #00ff44, #00d8ff, #ff6b2b)" }
            : { background: validC1 }

  const previewLabel =
    effect === "off" || brightness === 0
      ? "LEDS OFF"
      : effect === "breathing" && breathMode === "dual"
        ? `DUAL BREATHING · ${brightness}%`
        : effect === "breathing" && breathMode === "random"
          ? `RANDOM BREATHING · ${brightness}%`
          : `${effect.toUpperCase()} · ${brightness}%`

  const isSingleColorLogoMouse = connectedDevice?.product_id === 0x0098

  return (
    <div className="flex h-full min-h-0 flex-col gap-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-xl font-semibold tracking-tight">RGB Lighting</h1>
          <p className="text-sm text-muted-foreground">
            Control your Razer mouse LEDs directly over USB HID Protocol 2.5 — no Synapse required.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button variant="outline" onClick={handleApplyLive}>
            <PlayIcon data-icon="inline-start" />
            Apply Live
          </Button>
          <Button onClick={handleSavePreset}>
            <CheckIcon data-icon="inline-start" />
            Save &amp; Apply
          </Button>
        </div>
      </div>

      <div className="grid min-h-0 flex-1 grid-cols-1 gap-5 md:grid-cols-[240px_1fr]">
        {/* Left: Saved Presets */}
        <Card className="flex min-h-0 flex-col">
          <CardHeader className="pb-3">
            <div className="flex items-center justify-between gap-2">
              <CardTitle className="text-sm">Saved Presets</CardTitle>
              <div className="flex items-center gap-1">
                <Button variant="outline" size="sm" onClick={handleNewPreset}>
                  <PlusIcon data-icon="inline-start" />
                  New
                </Button>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  aria-label="Delete preset"
                  className="text-destructive"
                  onClick={handleDeletePreset}
                >
                  <Trash2Icon />
                </Button>
              </div>
            </div>
          </CardHeader>
          <CardContent className="min-h-0 flex-1 pt-0">
            <ScrollArea className="h-full pr-2">
              <div className="flex flex-col gap-1.5">
                {config.lighting.presets.map((p, idx) => (
                  <button
                    key={`${p.name}-${idx}`}
                    type="button"
                    onClick={() => setSelectedIdx(idx)}
                    className={cn(
                      "flex w-full items-center justify-between gap-2 rounded-lg border px-2.5 py-2 text-left text-sm transition-colors",
                      idx === selectedIdx
                        ? "border-primary/60 bg-accent text-accent-foreground"
                        : "border-transparent hover:border-border hover:bg-accent/50"
                    )}
                  >
                    <span className="flex min-w-0 items-center gap-2">
                      <span
                        className="size-2.5 shrink-0 rounded-full border border-border"
                        style={{ background: presetSwatchBackground(p) }}
                      />
                      <span className="truncate font-medium">{p.name}</span>
                    </span>
                    {idx === config.lighting.active_preset && (
                      <Badge variant="secondary">Active</Badge>
                    )}
                  </button>
                ))}
              </div>
            </ScrollArea>
          </CardContent>
        </Card>

        {/* Right: Lighting Editor */}
        <Card className="flex min-h-0 flex-col">
          <CardHeader className="pb-3">
            <CardTitle>Lighting Editor</CardTitle>
            <CardDescription>
              Configure pattern, brightness, color, and target LED zone.
            </CardDescription>
          </CardHeader>

          <CardContent className="flex flex-1 flex-col gap-5 overflow-y-auto">
            {/* Live Preview Strip */}
            <div
              className={cn(
                "flex h-11 items-center justify-center rounded-lg border text-xs font-semibold tracking-wider",
                effect === "off" || brightness === 0
                  ? "bg-muted text-muted-foreground"
                  : "text-primary-foreground",
                (effect === "spectrum" || effect === "wave") &&
                  brightness > 0 &&
                  "animate-lighting-wave",
                effect === "breathing" && brightness > 0 && "animate-lighting-breath"
              )}
              style={previewStyle}
            >
              {previewLabel}
            </div>

            {isSingleColorLogoMouse && (
              <Alert>
                <InfoIcon />
                <AlertTitle>Razer DeathAdder Essential (PID 0x0098)</AlertTitle>
                <AlertDescription>
                  This mouse has a single-color Logo LED — Static, Breathing, Brightness, and Off are supported in hardware.
                </AlertDescription>
              </Alert>
            )}

            <FieldGroup>
              <Field>
                <FieldLabel htmlFor="preset-name">Preset Name</FieldLabel>
                <Input
                  id="preset-name"
                  value={name}
                  maxLength={48}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Razer Green Static"
                />
              </Field>

              <Field>
                <FieldLabel>Effect Pattern</FieldLabel>
                <ToggleGroup
                  type="single"
                  variant="outline"
                  spacing={2}
                  value={effect}
                  onValueChange={(v) => {
                    if (v) setEffect(v as LightingPresetConfig["effect"])
                  }}
                  className="grid w-full grid-cols-3"
                >
                  {EFFECT_ITEMS.map(({ key, label, icon: Icon }) => (
                    <ToggleGroupItem key={key} value={key} className="w-full justify-center">
                      <Icon />
                      {label}
                    </ToggleGroupItem>
                  ))}
                </ToggleGroup>
              </Field>

              {effect === "breathing" && (
                <Field>
                  <FieldLabel>Breathing Style</FieldLabel>
                  <ToggleGroup
                    type="single"
                    variant="outline"
                    spacing={2}
                    value={breathMode}
                    onValueChange={(v) => {
                      if (v) setBreathMode(v as BreathMode)
                    }}
                    className="grid w-full grid-cols-3"
                  >
                    <ToggleGroupItem value="single" className="w-full">
                      Single Color
                    </ToggleGroupItem>
                    <ToggleGroupItem value="dual" className="w-full">
                      Dual Color
                    </ToggleGroupItem>
                    <ToggleGroupItem value="random" className="w-full">
                      Random Colors
                    </ToggleGroupItem>
                  </ToggleGroup>
                </Field>
              )}

              {needsColor && (
                <Field>
                  <FieldLabel>LED Colors</FieldLabel>
                  <div className="flex flex-wrap items-center gap-3">
                    <div className="flex items-center gap-2">
                      <input
                        type="color"
                        value={validC1.toLowerCase()}
                        onChange={(e) => setColor1(e.target.value.toUpperCase())}
                        aria-label="Primary color picker"
                        className="size-9 cursor-pointer rounded-md border border-input bg-background p-0.5"
                      />
                      <Input
                        value={color1}
                        maxLength={7}
                        onChange={(e) => setColor1(e.target.value.toUpperCase())}
                        className="w-28 font-mono uppercase"
                        aria-label="Primary hex color"
                      />
                    </div>

                    {effect === "breathing" && breathMode === "dual" && (
                      <div className="flex items-center gap-2">
                        <span className="text-xs text-muted-foreground">to</span>
                        <input
                          type="color"
                          value={validC2.toLowerCase()}
                          onChange={(e) => setColor2(e.target.value.toUpperCase())}
                          aria-label="Secondary color picker"
                          className="size-9 cursor-pointer rounded-md border border-input bg-background p-0.5"
                        />
                        <Input
                          value={color2}
                          maxLength={7}
                          onChange={(e) => setColor2(e.target.value.toUpperCase())}
                          className="w-28 font-mono uppercase"
                          aria-label="Secondary hex color"
                        />
                      </div>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    {QUICK_COLORS.map((sw) => (
                      <button
                        key={sw.hex}
                        type="button"
                        title={sw.name}
                        aria-label={sw.name}
                        onClick={() => {
                          setColor1(sw.hex)
                          if (effect === "breathing" && breathMode === "random") {
                            setBreathMode("single")
                          }
                        }}
                        className="size-6 cursor-pointer rounded-full border border-border transition-transform hover:scale-110"
                        style={{ background: sw.hex }}
                      />
                    ))}
                  </div>
                </Field>
              )}

              <Field>
                <div className="flex items-center justify-between">
                  <FieldLabel>Brightness</FieldLabel>
                  <Badge variant="outline" className="font-mono">
                    {brightness}%
                  </Badge>
                </div>
                <Slider
                  value={[brightness]}
                  min={0}
                  max={100}
                  step={1}
                  onValueChange={(v) => setBrightness(v[0] ?? 80)}
                />
              </Field>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <Field>
                  <FieldLabel htmlFor="zone-select">LED Zone</FieldLabel>
                  <Select
                    value={zone}
                    onValueChange={(v) => setZone(v as LightingPresetConfig["zone"])}
                  >
                    <SelectTrigger id="zone-select" className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectGroup>
                        <SelectItem value="all">All Zones</SelectItem>
                        <SelectItem value="logo">Logo</SelectItem>
                        <SelectItem value="scroll">Scroll Wheel</SelectItem>
                        <SelectItem value="backlight">Underglow / Backlight</SelectItem>
                        <SelectItem value="left">Left Side</SelectItem>
                        <SelectItem value="right">Right Side</SelectItem>
                      </SelectGroup>
                    </SelectContent>
                  </Select>
                </Field>

                {effect === "wave" && (
                  <Field>
                    <FieldLabel htmlFor="dir-select">Wave Direction</FieldLabel>
                    <Select
                      value={direction}
                      onValueChange={(v) => setDirection(v as "left" | "right")}
                    >
                      <SelectTrigger id="dir-select" className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectGroup>
                          <SelectItem value="right">Right</SelectItem>
                          <SelectItem value="left">Left</SelectItem>
                        </SelectGroup>
                      </SelectContent>
                    </Select>
                  </Field>
                )}

                {(effect === "wave" || effect === "reactive") && (
                  <Field>
                    <FieldLabel htmlFor="speed-select">Speed</FieldLabel>
                    <Select value={speed} onValueChange={setSpeed}>
                      <SelectTrigger id="speed-select" className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectGroup>
                          <SelectItem value="1">1 — Fast</SelectItem>
                          <SelectItem value="2">2 — Medium</SelectItem>
                          <SelectItem value="3">3 — Relaxed</SelectItem>
                          <SelectItem value="4">4 — Slow</SelectItem>
                        </SelectGroup>
                      </SelectContent>
                    </Select>
                  </Field>
                )}
              </div>
            </FieldGroup>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
