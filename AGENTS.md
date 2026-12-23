# Rayzer Synapse Lite

Lightweight, zero-dependency Windows utility for Razer mouse button remapping, app switching, and direct USB HID Protocol 2.5 RGB lighting control without Razer Synapse.

## Verification

```bash
python3 -m unittest discover -s tests -v
python3 razer_lite.py check-config
```

## Agent skills

### Issue tracker

GitHub Issues on `PranavP2207/rayzer-synapse-lite` via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Five canonical triage roles (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout (`GLOSSARY.md` and `docs/adr/` at the repo root). See `docs/agents/domain.md`.
