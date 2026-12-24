import { cn } from "cn"
import { Badge } from "@/components/ui/badge"
import { BUTTON_CATALOG } from "@/lib/types"

interface MouseDiagramProps {
  selectedButton: string
  activeTrigger: string | null
  ledColor: string
  ledOpacity: number
  onSelect: (triggerId: string) => void
}

const HOTSPOTS = [
  { id: "middle", x: 118, y: 48, w: 24, h: 48, rx: 11, label: "M", tx: 130, ty: 76 },
  { id: "hwheel_left", x: 84, y: 60, w: 26, h: 24, rx: 7, label: "◄", tx: 97, ty: 76 },
  { id: "hwheel_right", x: 150, y: 60, w: 26, h: 24, rx: 7, label: "►", tx: 163, ty: 76 },
  { id: "xbutton2", x: 30, y: 100, w: 34, h: 42, rx: 9, label: "M5", tx: 47, ty: 125 },
  { id: "xbutton1", x: 30, y: 148, w: 34, h: 42, rx: 9, label: "M4", tx: 47, ty: 173 },
  { id: "f13", x: 106, y: 126, w: 48, h: 24, rx: 8, label: "F13", tx: 130, ty: 142 },
] as const

export function MouseDiagram({
  selectedButton,
  activeTrigger,
  ledColor,
  ledOpacity,
  onSelect,
}: MouseDiagramProps) {
  const activeMeta = activeTrigger
    ? BUTTON_CATALOG.find((b) => b.id === activeTrigger)
    : null

  return (
    <div className="relative flex flex-col items-center justify-center rounded-xl border bg-muted/30 p-3">
      <div className="flex w-full items-center justify-between px-1 pb-1">
        <span className="text-xs font-medium text-muted-foreground">
          Interactive Map
        </span>
        <Badge variant={activeTrigger ? "default" : "secondary"}>
          {activeMeta ? `Pressed: ${activeMeta.shortLabel}` : "Live click test"}
        </Badge>
      </div>

      <svg
        className="h-56 w-52"
        viewBox="0 0 260 310"
        role="img"
        aria-label="Interactive Razer mouse button selector"
      >
        <defs>
          <filter id="mouse-led-glow" x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur stdDeviation="5" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* Underglow */}
        <path
          d="M68 234 C82 286, 178 286, 192 234"
          fill="none"
          stroke={ledColor}
          strokeWidth="4.5"
          strokeLinecap="round"
          opacity={ledOpacity * 0.7}
          filter="url(#mouse-led-glow)"
        />

        {/* Mouse Shell */}
        <path
          d="M130 20 C85 20, 56 58, 56 130 C56 214, 72 284, 130 284 C188 284, 204 214, 204 130 C204 58, 175 20, 130 20 Z"
          className="fill-card stroke-border"
          strokeWidth="1.8"
        />
        <line
          x1="130"
          y1="21"
          x2="130"
          y2="110"
          className="stroke-border"
          strokeWidth="1.4"
        />
        <path
          d="M60 112 Q130 123 200 112"
          fill="none"
          className="stroke-border"
          strokeWidth="1.2"
        />

        {/* Logo LED */}
        <circle
          cx="130"
          cy="210"
          r="15"
          fill={ledColor}
          opacity={ledOpacity}
          filter="url(#mouse-led-glow)"
        />
        <circle cx="130" cy="210" r="8.5" className="fill-card" opacity="0.65" />

        {/* Interactive Hotspots */}
        {HOTSPOTS.map((spot) => {
          const isSelected = selectedButton === spot.id
          const isPressed = activeTrigger === spot.id
          return (
            <g
              key={spot.id}
              tabIndex={0}
              role="button"
              aria-label={`Select ${spot.label}`}
              className="cursor-pointer outline-none"
              onClick={() => onSelect(spot.id)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault()
                  onSelect(spot.id)
                }
              }}
            >
              <rect
                x={spot.x}
                y={spot.y}
                width={spot.w}
                height={spot.h}
                rx={spot.rx}
                strokeWidth={isPressed || isSelected ? 2 : 1.4}
                className={cn(
                  "transition-colors",
                  isPressed
                    ? "fill-primary stroke-primary"
                    : isSelected
                      ? "fill-primary/20 stroke-primary"
                      : "fill-muted stroke-border hover:fill-accent"
                )}
              />
              <text
                x={spot.tx}
                y={spot.ty}
                textAnchor="middle"
                className={cn(
                  "pointer-events-none text-[10.5px] font-semibold",
                  isPressed
                    ? "fill-primary-foreground"
                    : isSelected
                      ? "fill-primary"
                      : "fill-foreground"
                )}
              >
                {spot.label}
              </text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}
