import * as React from "react"
import { cn } from "cn"
import {
  CheckIcon,
  InfoIcon,
  KeyboardIcon,
  PlusIcon,
  RotateCcwIcon,
  Trash2Icon,
} from "lucide-react"
import { toast } from "sonner"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import {
  Field,
  FieldDescription,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
  InputGroupInput,
} from "@/components/ui/input-group"
import { ScrollArea } from "@/components/ui/scroll-area"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { MouseDiagram } from "@/components/MouseDiagram"
import {
  ACTION_OPTIONS,
  BUTTON_CATALOG,
  MEDIA_OPTIONS,
  MOUSE_OPTIONS,
  actionToUiKey,
  summarizeAction,
  type ActionConfig,
  type AppConfig,
} from "@/lib/types"

interface ButtonsViewProps {
  config: AppConfig
  activeTrigger: string | null
  ledColor: string
  ledOpacity: number
  onSaveConfig: (next: AppConfig) => Promise<void>
}

const ACTION_HINTS: Record<string, string> = {
  switch_app:
    "Sends a native Windows Alt+Tab shortcut to cleanly flip between your two most recent apps with zero taskbar flashing.",
  app_switcher:
    "Opens the native Windows Alt+Tab overlay (Ctrl+Alt+Tab) and keeps it open until you click a window or press Esc.",
  cycle_apps_next:
    "Walks forward through every open visible window without bouncing between the top two.",
  cycle_apps_prev: "Walks backward through every open visible window.",
  task_view: "Opens Windows Task View (Win+Tab) to pick any window or virtual desktop.",
  desktop_prev: "Switches to the Virtual Desktop on the left (Win+Ctrl+Left).",
  desktop_next: "Switches to the Virtual Desktop on the right (Win+Ctrl+Right).",
  lighting_next: "Cycles your Razer mouse to the next saved RGB lighting preset immediately.",
  passthrough: "Leaves this button untouched so Windows and apps receive the default click.",
}

export function ButtonsView({
  config,
  activeTrigger,
  ledColor,
  ledOpacity,
  onSaveConfig,
}: ButtonsViewProps) {
  const [activeProfile, setActiveProfile] = React.useState<string>("__global__")
  const [selectedButton, setSelectedButton] = React.useState<string>("xbutton1")

  const [uiActionKey, setUiActionKey] = React.useState<string>("switch_app")
  const [hotkeyText, setHotkeyText] = React.useState<string>("ctrl+shift+t")
  const [hotkeyHold, setHotkeyHold] = React.useState<boolean>(false)
  const [recordingKeys, setRecordingKeys] = React.useState<boolean>(false)
  const [focusExe, setFocusExe] = React.useState<string>("")
  const [focusLaunch, setFocusLaunch] = React.useState<string>("")
  const [mediaCmd, setMediaCmd] = React.useState<string>("play_pause")
  const [mouseCmd, setMouseCmd] = React.useState<string>("double_click")

  const [addDialogOpen, setAddDialogOpen] = React.useState<boolean>(false)
  const [newAppExe, setNewAppExe] = React.useState<string>("")

  const apps = React.useMemo(
    () => Object.keys(config.per_app_bindings || {}).sort(),
    [config.per_app_bindings]
  )

  React.useEffect(() => {
    if (activeProfile !== "__global__" && !apps.includes(activeProfile)) {
      setActiveProfile("__global__")
    }
  }, [activeProfile, apps])

  const currentMap: Record<string, ActionConfig> =
    activeProfile === "__global__"
      ? config.bindings
      : (config.per_app_bindings[activeProfile] ?? {})

  const storedAction = currentMap[selectedButton]

  React.useEffect(() => {
    const action = storedAction ?? { type: "passthrough" as const }
    const key = actionToUiKey(action)
    setUiActionKey(key)
    setRecordingKeys(false)
    if (action.type === "hotkey") {
      setHotkeyText(action.keys || "ctrl+shift+t")
      setHotkeyHold(Boolean(action.hold))
    } else if (action.type === "focus_app") {
      setFocusExe(action.exe || "")
      setFocusLaunch(action.launch || "")
    } else if (action.type === "media") {
      setMediaCmd(action.command || "play_pause")
    } else if (action.type === "mouse") {
      setMouseCmd(action.command || "double_click")
    }
  }, [selectedButton, activeProfile, storedAction])

  React.useEffect(() => {
    if (!recordingKeys) return
    const onKeyDown = (evt: KeyboardEvent) => {
      evt.preventDefault()
      evt.stopPropagation()
      if (["Control", "Alt", "Shift", "Meta"].includes(evt.key)) return

      const mods: string[] = []
      if (evt.ctrlKey) mods.push("ctrl")
      if (evt.altKey) mods.push("alt")
      if (evt.shiftKey) mods.push("shift")
      if (evt.metaKey) mods.push("win")

      const keyMap: Record<string, string> = {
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
      }
      const mainKey = keyMap[evt.key] ?? evt.key.toLowerCase()
      setHotkeyText([...mods, mainKey].join("+"))
      setRecordingKeys(false)
    }
    window.addEventListener("keydown", onKeyDown, true)
    return () => window.removeEventListener("keydown", onKeyDown, true)
  }, [recordingKeys])

  const selectedMeta =
    BUTTON_CATALOG.find((b) => b.id === selectedButton) ?? BUTTON_CATALOG[0]

  function buildEditedAction(): ActionConfig {
    switch (uiActionKey) {
      case "passthrough":
        return { type: "passthrough" }
      case "cycle_apps_next":
        return { type: "cycle_apps", direction: "next" }
      case "cycle_apps_prev":
        return { type: "cycle_apps", direction: "prev" }
      case "switch_app":
      case "app_switcher":
      case "task_view":
      case "desktop_prev":
      case "desktop_next":
      case "lighting_next":
        return { type: uiActionKey }
      case "hotkey": {
        const keys = hotkeyText.trim()
        if (!keys) throw new Error("Please enter or record a key combination.")
        return { type: "hotkey", keys, hold: hotkeyHold }
      }
      case "focus_app": {
        const exe = focusExe.trim()
        if (!exe) throw new Error("Please enter a target executable (e.g. chrome.exe).")
        const launch = focusLaunch.trim()
        return launch ? { type: "focus_app", exe, launch } : { type: "focus_app", exe }
      }
      case "media":
        return { type: "media", command: mediaCmd }
      case "mouse":
        return { type: "mouse", command: mouseCmd }
      default:
        return { type: "passthrough" }
    }
  }

  async function handleSaveBinding() {
    try {
      const action = buildEditedAction()
      const next = structuredClone(config)
      if (activeProfile === "__global__") {
        next.bindings[selectedButton] = action
      } else {
        next.per_app_bindings[activeProfile] ||= {}
        next.per_app_bindings[activeProfile][selectedButton] = action
      }
      await onSaveConfig(next)
      toast.success(`Saved ${selectedMeta.shortLabel} → ${summarizeAction(action)}`)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : String(err))
    }
  }

  async function handleResetBinding() {
    try {
      const next = structuredClone(config)
      if (activeProfile === "__global__") {
        next.bindings[selectedButton] = { type: "passthrough" }
      } else if (next.per_app_bindings[activeProfile]) {
        next.per_app_bindings[activeProfile][selectedButton] = { type: "passthrough" }
      }
      await onSaveConfig(next)
      toast.info(`Reset ${selectedMeta.shortLabel} to default`)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : String(err))
    }
  }

  async function handleAddProfile(e: React.FormEvent) {
    e.preventDefault()
    const raw = newAppExe.trim()
    if (!raw) return
    const exe = raw.toLowerCase().endsWith(".exe") ? raw : `${raw}.exe`
    const next = structuredClone(config)
    next.per_app_bindings[exe] ||= {}
    try {
      await onSaveConfig(next)
      setActiveProfile(exe)
      setNewAppExe("")
      setAddDialogOpen(false)
      toast.success(`Created per-app profile for ${exe}`)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : String(err))
    }
  }

  async function handleRemoveProfile() {
    if (activeProfile === "__global__") return
    const removed = activeProfile
    const next = structuredClone(config)
    delete next.per_app_bindings[removed]
    try {
      await onSaveConfig(next)
      setActiveProfile("__global__")
      toast.info(`Removed overrides for ${removed}`)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : String(err))
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col gap-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-xl font-semibold tracking-tight">Mouse Buttons</h1>
          <p className="text-sm text-muted-foreground">
            Select a button or press it on your mouse to bind app switching, hotkeys, or per-app overrides.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Select value={activeProfile} onValueChange={setActiveProfile}>
            <SelectTrigger className="w-48" aria-label="Profile scope">
              <SelectValue placeholder="Select profile" />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="__global__">Global (All Apps)</SelectItem>
                {apps.map((app) => (
                  <SelectItem key={app} value={app}>
                    App: {app}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>

          <Dialog open={addDialogOpen} onOpenChange={setAddDialogOpen}>
            <DialogTrigger asChild>
              <Button variant="outline" size="sm">
                <PlusIcon data-icon="inline-start" />
                Add App
              </Button>
            </DialogTrigger>
            <DialogContent>
              <form onSubmit={handleAddProfile} className="flex flex-col gap-4">
                <DialogHeader>
                  <DialogTitle>Add Per-App Override</DialogTitle>
                  <DialogDescription>
                    Enter the Windows executable name to override button bindings when that app is focused.
                  </DialogDescription>
                </DialogHeader>
                <FieldGroup>
                  <Field>
                    <FieldLabel htmlFor="new-app-exe">Executable Name</FieldLabel>
                    <Input
                      id="new-app-exe"
                      value={newAppExe}
                      onChange={(e) => setNewAppExe(e.target.value)}
                      placeholder="e.g. chrome.exe, Code.exe, Discord.exe"
                      autoFocus
                    />
                  </Field>
                </FieldGroup>
                <DialogFooter>
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => setAddDialogOpen(false)}
                  >
                    Cancel
                  </Button>
                  <Button type="submit">Create Profile</Button>
                </DialogFooter>
              </form>
            </DialogContent>
          </Dialog>

          {activeProfile !== "__global__" && (
            <Button
              variant="ghost"
              size="sm"
              className="text-destructive"
              onClick={handleRemoveProfile}
            >
              <Trash2Icon data-icon="inline-start" />
              Remove
            </Button>
          )}
        </div>
      </div>

      <div className="grid min-h-0 flex-1 grid-cols-1 gap-5 md:grid-cols-[295px_1fr]">
        {/* Left Column: Diagram + Button List */}
        <div className="flex min-h-0 flex-col gap-3">
          <MouseDiagram
            selectedButton={selectedButton}
            activeTrigger={activeTrigger}
            ledColor={ledColor}
            ledOpacity={ledOpacity}
            onSelect={setSelectedButton}
          />

          <ScrollArea className="min-h-0 flex-1 pr-2">
            <div className="flex flex-col gap-1.5">
              {BUTTON_CATALOG.map((btn) => {
                const selected = btn.id === selectedButton
                const pressed = btn.id === activeTrigger
                return (
                  <button
                    key={btn.id}
                    type="button"
                    onClick={() => setSelectedButton(btn.id)}
                    className={cn(
                      "flex w-full items-center justify-between gap-2 rounded-lg border px-3 py-2 text-left text-sm transition-colors",
                      pressed
                        ? "border-primary bg-primary/15 text-foreground"
                        : selected
                          ? "border-primary/60 bg-accent text-accent-foreground"
                          : "border-transparent bg-card hover:border-border hover:bg-accent/50"
                    )}
                  >
                    <span className="truncate font-medium">{btn.name}</span>
                    <span className="max-w-36 truncate text-xs text-muted-foreground">
                      {summarizeAction(currentMap[btn.id])}
                    </span>
                  </button>
                )
              })}
            </div>
          </ScrollArea>
        </div>

        {/* Right Column: Inspector Card */}
        <Card className="flex min-h-0 flex-col">
          <CardHeader>
            <div className="flex items-center gap-2">
              <Badge variant="secondary" className="font-mono">
                {selectedMeta.id}
              </Badge>
              {activeProfile !== "__global__" && (
                <Badge variant="outline">{activeProfile}</Badge>
              )}
            </div>
            <CardTitle>{selectedMeta.name}</CardTitle>
            <CardDescription>{selectedMeta.desc}</CardDescription>
          </CardHeader>

          <CardContent className="flex flex-1 flex-col gap-5 overflow-y-auto">
            <FieldGroup>
              <Field>
                <FieldLabel htmlFor="action-type">Assigned Function</FieldLabel>
                <Select value={uiActionKey} onValueChange={setUiActionKey}>
                  <SelectTrigger id="action-type" className="w-full">
                    <SelectValue placeholder="Choose function" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      {ACTION_OPTIONS.map((opt) => (
                        <SelectItem key={opt.key} value={opt.key}>
                          {opt.label}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>

              {uiActionKey === "hotkey" && (
                <>
                  <Field>
                    <FieldLabel htmlFor="hotkey-input">Key Combination</FieldLabel>
                    <InputGroup>
                      <InputGroupInput
                        id="hotkey-input"
                        value={hotkeyText}
                        onChange={(e) => setHotkeyText(e.target.value)}
                        placeholder="e.g. alt+tab, ctrl+shift+t, win+d"
                      />
                      <InputGroupAddon align="inline-end">
                        <InputGroupButton
                          variant={recordingKeys ? "default" : "secondary"}
                          onClick={() => setRecordingKeys((v) => !v)}
                        >
                          <KeyboardIcon data-icon="inline-start" />
                          {recordingKeys ? "Press keys…" : "Record"}
                        </InputGroupButton>
                      </InputGroupAddon>
                    </InputGroup>
                    <FieldDescription>
                      Click Record and press any key combo on your keyboard.
                    </FieldDescription>
                  </Field>

                  <Field orientation="horizontal">
                    <Checkbox
                      id="hotkey-hold"
                      checked={hotkeyHold}
                      onCheckedChange={(v) => setHotkeyHold(Boolean(v))}
                    />
                    <FieldLabel htmlFor="hotkey-hold" className="font-normal">
                      Hold keys down while mouse button is pressed (Push-to-Talk / Alt+Tab hold)
                    </FieldLabel>
                  </Field>
                </>
              )}

              {uiActionKey === "focus_app" && (
                <>
                  <Field>
                    <FieldLabel htmlFor="focus-exe">Target Executable</FieldLabel>
                    <Input
                      id="focus-exe"
                      value={focusExe}
                      onChange={(e) => setFocusExe(e.target.value)}
                      placeholder="e.g. chrome.exe, Code.exe, Discord.exe"
                    />
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="focus-launch">
                      Optional Launch Command
                    </FieldLabel>
                    <Input
                      id="focus-launch"
                      value={focusLaunch}
                      onChange={(e) => setFocusLaunch(e.target.value)}
                      placeholder="e.g. code or notepad.exe"
                    />
                    <FieldDescription>
                      Launched automatically if the app is not currently open.
                    </FieldDescription>
                  </Field>
                </>
              )}

              {uiActionKey === "media" && (
                <Field>
                  <FieldLabel htmlFor="media-cmd">Media / Volume Command</FieldLabel>
                  <Select value={mediaCmd} onValueChange={setMediaCmd}>
                    <SelectTrigger id="media-cmd" className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectGroup>
                        {MEDIA_OPTIONS.map((m) => (
                          <SelectItem key={m.key} value={m.key}>
                            {m.label}
                          </SelectItem>
                        ))}
                      </SelectGroup>
                    </SelectContent>
                  </Select>
                </Field>
              )}

              {uiActionKey === "mouse" && (
                <Field>
                  <FieldLabel htmlFor="mouse-cmd">Mouse Action</FieldLabel>
                  <Select value={mouseCmd} onValueChange={setMouseCmd}>
                    <SelectTrigger id="mouse-cmd" className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectGroup>
                        {MOUSE_OPTIONS.map((m) => (
                          <SelectItem key={m.key} value={m.key}>
                            {m.label}
                          </SelectItem>
                        ))}
                      </SelectGroup>
                    </SelectContent>
                  </Select>
                </Field>
              )}

              {ACTION_HINTS[uiActionKey] && (
                <Alert>
                  <InfoIcon />
                  <AlertTitle>How it works</AlertTitle>
                  <AlertDescription>{ACTION_HINTS[uiActionKey]}</AlertDescription>
                </Alert>
              )}
            </FieldGroup>
          </CardContent>

          <CardFooter className="justify-between border-t pt-4">
            <Button variant="outline" onClick={handleResetBinding}>
              <RotateCcwIcon data-icon="inline-start" />
              Reset Default
            </Button>
            <Button onClick={handleSaveBinding}>
              <CheckIcon data-icon="inline-start" />
              Save &amp; Apply
            </Button>
          </CardFooter>
        </Card>
      </div>
    </div>
  )
}
