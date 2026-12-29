# awharness

The Aither World super agent harness umbrella — one package and CLI composing the kit (`awdk`), the shell daemon (`awsh`), all 7 cognitive bricks (`awpredict`, `awm`, `awgraph`, `awrepl`, `awrecurse`, `awgit`, `awrise`), `awneuron` swarms, `awmodel`, `awengine`, and zero-libc MicroSec (`awpatch` / `awzeal-microsec`).

## Why `awharness` exists

Wiring a sovereign coding agent one brick at a time leads to mismatched versions, missing hooks, and split-brain daemons. `awharness` gives both humans and agents one entry point to inspect installed bricks, check daemon readiness, and bootstrap the full local stack idempotently.

## Install

```bash
# Minimal umbrella CLI
pip install awharness

# Full stack (cognitive bricks + neuron swarms + world model + MicroSec)
pip install 'awharness[all]'
```

## Quickstart

```bash
# List every composed brick, its installed version, and install command
awharness parts

# Read-only health probe of local harness daemons and brick readiness
awharness status

# Preview bootstrap plan without touching files or daemons
awharness up --dry-run

# Bring up the local harness stack (delegates to `adk harness up`)
awharness up
```

## Composed Stack

| Layer | Bricks | Role |
|---|---|---|
| Runtime & shell | `awdk`, `awsh` (`:8362`) | Persistent multi-harness sessions, MCP routing, remote control (`adk rc`) |
| Cognitive bricks | `awpredict`, `awm`, `awgraph`, `awrepl`, `awrecurse`, `awgit`, `awrise` | Prediction, memory, call-graph search, REPL, chunked recall, leased git, scheduled wakes |
| Swarms & world | `awneuron`, `awmodel`, `awengine` | Parallel pre-action neurons, JEPA world-model rollouts, tick simulation |
| Confinement & ops | `awrun`, `awpermit`, `awpatch`, `awrelay` | Sandboxed execution, permissions, MicroSec patching, agent/human relay |

## Documentation

- Integration blueprints: https://developer.aitherium.com/developers/aw-stack-integration
- Mesh & remote control: https://developer.aitherium.com/developers/aithermesh-setup

License: Apache-2.0
