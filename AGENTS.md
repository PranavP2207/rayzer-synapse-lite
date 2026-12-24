# Rayzer Synapse Lite

Lightweight native **Rust + Tauri v2** Windows desktop app for Razer mouse button remapping, app switching, and direct USB HID Protocol 2.5 RGB lighting control without Razer Synapse.

## Verification

```bash
# Core protocol & keycode tests (works offline on Linux/Windows/macOS)
cargo test -p razer-core

# Frontend typecheck & production build (Vite + React + Tailwind v4 + shadcn/ui)
cd frontend && npm run build

# Full Windows desktop build (requires Node.js + Windows MSVC toolchain + Tauri v2 CLI)
.\build.ps1
```

## Agent skills

### Issue tracker

GitHub Issues on `PranavP2207/rayzer-synapse-lite` via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Five canonical triage roles (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout (`GLOSSARY.md` and `docs/adr/` at the repo root). See `docs/agents/domain.md`.
