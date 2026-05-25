# Hermes HR Manager

**Profile lifecycle management + centralized constraint system for Hermes Agent.**

[![Version](https://img.shields.io/badge/version-4.7.1-blue.svg)](https://github.com/nousresearch/hermes-hr-manager)
[![License](https://img.shields.io/badge/license-Apache--2.0-green.svg)](./LICENSE)

---

## 🎯 What Is Hermes HR Manager?

Hermes HR Manager is a production-grade tool for creating, managing, and securing **Profiles** — isolated AI agent instances running on top of the [Hermes Agent](https://github.com/nousresearch/hermes-agent) framework.

It solves one critical problem: **Profiles are not born clean**. Out of the box, every new Profile inherits the main Hermes's Skills, Hooks, and Plugins through Hermes's fallback mechanism — causing cross-contamination of memory, skills, and configuration. Hermes HR Manager fixes this at the architecture level with a **3-layer constraint system** deployed once to the main Hermes, protecting every Profile globally and automatically.

---

## 👥 Who Is This For?

| Audience | Use Case |
|----------|----------|
| **AI Developers** | Deploy multi-agent systems where each Profile must be behaviorally isolated |
| **Prompt Engineers** | Test prompts in clean, reproducible Profile environments |
| **Teams** | Run multiple Profiles for different clients or tasks on the same server without interference |
| **Security-Conscious Devs** | Enforce Skill visibility policies, path access controls, and resource quotas at the gateway level |

---

## 😤 The Problem: 5 Pain Points

Profiles running on Hermes suffer from **fallback contamination** — a fundamental architectural issue where empty Profile directories automatically inherit the main Hermes's runtime components:

| # | Pain Point | Symptom | Impact |
|---|-----------|---------|--------|
| 1 | **Fallback Skill Pollution** | `memory-vault`, `token-optimize`, and other Hermes-exclusive Skills are accessible to all Profiles | Profile AI behavior is unpredictably modified |
| 2 | **Fallback Hook Pollution** | `agent-end` and other Hooks execute in the main Hermes context, writing memory summaries to the wrong location | Confidential conversation data leaks into the main Hermes |
| 3 | **Fallback Plugin Pollution** | All main Hermes Plugins load in every Profile context | Security and path plugins can be bypassed |
| 4 | **Impure Profile Creation** | New Profiles inherit `.env`, `gateway.port`, `terminal.cwd` defaults from the main Hermes | Conflicts, credential leaks, and workspace contamination |
| 5 | **No Centralized Constraints** | Each Profile must independently deploy sandbox overrides — easy to miss, impossible to rely on | Entire security model collapses on first forgotten deployment |

---

## 🧠 The Teacher–Student–Assistant Analogy

Understanding the Hermes ecosystem through a classroom metaphor:

```
┌─────────────────────────────────────────────────────────┐
│                     HERMES (Teacher)                     │
│   Runs the class. Owns all knowledge (Skills/Hooks).   │
│   Students (Profiles) may only access what they need.   │
└─────────────────────────────────────────────────────────┘
                            │
              ┌─────────────┼─────────────┐
              ▼             ▼             ▼
        ┌──────────┐ ┌──────────┐ ┌──────────┐
        │ Profile  │ │ Profile  │ │ Profile  │
        │  Alice   │ │   Bob    │ │  Carol   │
        └──────────┘ └──────────┘ └──────────┘
                            │
              ┌─────────────▼─────────────┐
              │   HERMES HR (Assistant)   │
              │  • Creates clean Students │
              │  • Sets their permissions │
              │  • Guards the door        │
              └───────────────────────────┘
```

- **Hermes** = The Teacher. Runs the school, owns all materials.
- **Profile** = The Student. Should only access what's on their reading list.
- **Hermes HR** = The Assistant. Creates Students, assigns their permissions, and stands at the door to enforce rules.

Without an assistant, Students wander into the Teacher's office and use the Teacher's materials freely. With Hermes HR, the door is guarded — once.

---

## 🚀 Quick Start

### Prerequisites

- Python `>=3.10`
- Hermes Agent installed (`pip install hermes-agent`)
- Feishu bot credentials (App ID + App Secret)

### Step 1 — Deploy the Constraint System

```bash
# One-time deployment to the main Hermes
hermes-hr deploy

# Verify deployment status
hermes-hr deploy status
```

This installs the 3-layer constraint system into `~/.hermes/`:

- **Hook** → `~/.hermes/hooks/hr-constraint-hook/`
- **Path Constraint Plugin** → `~/.hermes/plugins/hr-path-constraint/`
- **Skill Constraint Plugin** → `~/.hermes/plugins/hr-skill-constraint/`

Restart the gateway after deployment:

```bash
hermes my-bot gateway restart
```

### Step 2 — Create a Clean Profile

```bash
# Interactive guided creation (recommended)
hermes-hr create --guide

# Or non-interactive with all arguments
hermes-hr create --name my-bot \
  --app-id cli_xxxxxxxxxxxxxxxxxx \
  --app-secret xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

### Step 3 — List and Verify Profiles

```bash
# View all profiles
hermes-hr list

# Check a profile's purity
hermes-hr check --name my-bot
```

### Step 4 — Run Your Profile

```bash
# Use the Hermes CLI with your profile
hermes --profile my-bot gateway run
```

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| 📋 **Guided Profile Creation** | Interactive step-by-step form — enter App ID/Secret, everything else is automatic |
| 🧼 **100% Pure Profile Creation** | Brand-new Profiles with zero inherited configuration |
| 🔁 **Profile Cloning** | Exact replica of an existing Profile with automatic port reassignment |
| 🚀 **One-Command Constraint Deploy** | `hermes-hr deploy` pushes the entire constraint system to the main Hermes |
| 🛡️ **Centralized Path Constraints** | Gateway-level path access control — Profiles cannot escape their workspace |
| 🎯 **Centralized Skill Visibility** | Main Hermes filters Skill lists per-Profile at the gateway level |
| 📝 **Purity Verification Framework** | Automated checks confirm a Profile is truly clean after creation |
| 🔄 **Transactional Rollback** | Failed creation automatically cleans up all artifacts |
| 🔥 **Hot-Reload Constraints** | Constraint changes take effect immediately — no restart required |
| 📊 **Quota Management** | Per-Profile resource usage limits (memory, sessions, etc.) |
| 📋 **Path Whitelist Management** | CLI tool for managing filesystem access per Profile |
| 🔍 **Audit Logging** | All constraint violations and profile operations are logged |
| 🗑️ **Safe Profile Deletion** | Removes Profile + its constraint rules, preserves project files |

---

## 🏗️ Constraint System Architecture

The constraint system uses a **3-layer interception model** at the main Hermes gateway level:

```
┌──────────────────────────────────────────────────────────┐
│                     MAIN HERMES                          │
│                                                          │
│  ┌─────────────┐   ┌─────────────┐   ┌──────────────┐  │
│  │  PLUGIN     │   │   HOOK      │   │  GATEWAY     │  │
│  │  (pre-call) │   │  (lifecycle)│   │  (routing)   │  │
│  └──────┬──────┘   └──────┬──────┘   └──────┬───────┘  │
│         │                  │                  │          │
│  ┌──────▼──────────────────▼──────────────────▼───────┐  │
│  │              hr-constraint-hook/                  │  │
│  │                                                  │  │
│  │  1. PathConstraintPlugin  ──► Blocks file access  │  │
│  │                               outside whitelist  │  │
│  │                                                  │  │
│  │  2. SkillConstraintPlugin ──► Filters Skill list  │  │
│  │                               per Profile         │  │
│  │                                                  │  │
│  │  3. SessionConstraintPlugin                      │  │
│  │  4. MemoryConstraintPlugin                       │  │
│  │  5. ToolConstraintPlugin                         │  │
│  │  6. ScriptConstraintPlugin                       │  │
│  │  7. AgentsConstraintPlugin                       │  │
│  │                                                  │  │
│  └──────────────────────────────────────────────────┘  │
│                         │                               │
│           All Profiles: Alice, Bob, Carol, ...          │
└──────────────────────────────────────────────────────────┘
```

### Layer Descriptions

| Layer | Trigger Point | What It Does |
|-------|--------------|--------------|
| **Plugin** | `pre-tool-call` | Intercepts every tool invocation before execution; validates path access and resource quotas |
| **Hook** | `agent-start`, `agent-step`, `agent-end` | Lifecycle-level filtering of Skills and session data at each conversation phase |
| **Gateway** | Message routing | Central routing enforcement; dispatches constraint-verified requests to Profile handlers |

---

## ⚖️ Comparison: Hermes HR vs. Alternatives

| Feature | Hermes HR | Greywall | SmolVM | Clawdstrike | YoloAI |
|---------|-----------|----------|--------|-------------|--------|
| **Constraint Model** | Gateway-level centralized | Per-VM | Per-container | Host-level agent | Cloud-proxied |
| **Container Required** | ❌ No | ✅ Yes | ✅ Yes | ❌ No | ✅ Yes |
| **VM Required** | ❌ No | ✅ Yes | ❌ No | ✅ Yes | ✅ Yes |
| **Hot-Reload** | ✅ Yes | ❌ No | ⚠️ Partial | ⚠️ Partial | ❌ No |
| **Profile Isolation** | ✅ Full | ✅ Full | ⚠️ Shared kernel | ⚠️ Shared host | ⚠️ Shared cloud |
| **Fallback Pollution Fix** | ✅ Yes | N/A | N/A | N/A | N/A |
| **Deployment Complexity** | Low | High | Medium | High | High |
| **Overhead** | Minimal | Heavy | Medium | Heavy | Heavy |
| **License** | Apache-2.0 | Proprietary | MIT | Proprietary | Proprietary |

**Hermes HR is lighter** — it runs as a Python CLI tool on any machine with Python 3.10+, requires no containers or VMs, and deploys its constraint system directly into the existing Hermes Agent runtime.

---

## 📁 Project Structure

```
hermes-hr-manager/
├── bin/
│   └── hermes-hr                 # CLI entry point (symlinked to /usr/local/bin/)
├── src/
│   ├── main.py                   # CLI main entry (argparse)
│   ├── cli/
│   │   ├── constraints_cli.py   # Constraint system management
│   │   ├── deploy_cli.py        # Deploy command
│   │   ├── paths_cli.py         # Path whitelist management
│   │   ├── quota_cli.py         # Resource quota management
│   │   └── create_profile.py    # Profile creation logic
│   ├── core/
│   │   ├── create_mode.py       # Pure profile creation
│   │   ├── clone_mode.py        # Profile cloning
│   │   ├── constraint_manager.py  # Constraint rule manager
│   │   ├── purity_check.py      # Purity verification
│   │   ├── profile_manager.py   # Profile listing & details
│   │   ├── runtime_manager.py   # Start/stop/restart profiles
│   │   ├── security_sandbox.py  # Sandbox validation
│   │   ├── verify_framework.py  # Verification framework
│   │   ├── form_engine.py       # Interactive forms
│   │   └── ...
│   └── utils/
│       ├── template_resolver.py # Template path resolution
│       ├── hook_deployer.py     # Hook deployment
│       ├── rollback.py          # Transaction rollback
│       └── ...
├── templates/
│   ├── profiles/                 # Profile config templates
│   │   ├── standard.yaml
│   │   ├── minimal.yaml
│   │   └── restricted.yaml
│   └── constraints/              # Constraint system templates
│       ├── hooks/hr-constraint-hook/
│       ├── plugins/
│       │   ├── path-constraint/
│       │   ├── skill-constraint/
│       │   ├── session-constraint/
│       │   ├── memory-constraint/
│       │   ├── tool-constraint/
│       │   ├── script-constraint/
│       │   └── agents-constraint/
│       ├── config/
│       └── templates/
├── docs/                         # Project documentation
├── pyproject.toml                # Package metadata
└── README.md
```

---

## 📦 Installation

### Option 1: pip (recommended, once published)

```bash
pip install hermes-hr-manager
hermes-hr --help
```

> **Note:** The package is in preparation for PyPI release. For now, use source installation below.

### Option 2: Source Install

```bash
# Clone the repository
git clone https://github.com/nousresearch/hermes-hr-manager.git
cd hermes-hr-manager

# Install in development mode
pip install -e .

# Verify
hermes-hr version
```

### Option 3: Direct binary execution

```bash
# Run directly without installation
/path/to/hermes-hr-manager/bin/hermes-hr version

# Or create a symlink
sudo ln -s /path/to/hermes-hr-manager/bin/hermes-hr /usr/local/bin/hermes-hr
```

---

## 📚 Documentation

| Document | Description |
|----------|-------------|
| [User Guide v4.0](./docs/用户使用指南-v4.0.md) | Full operational guide |
| [Architecture & Constraints](./docs/第四阶段-主hermes约束-项目需求.md) | Detailed architecture design and requirements |
| [Hermes Profile Mechanism](./docs/hermes与profile运作机制对照详解.md) | Deep dive into Hermes/Profile internals |
| [Rollback Tutorial](./docs/回滚教程-v4.7.1.md) | How to recover from failed deployments |
| [v3.2 Architecture](./docs/v3.2-architecture.md) | Historical architecture reference |

---

## ⚙️ CLI Reference

```bash
hermes-hr create              # Interactive profile creation
hermes-hr create --guide     # Guided step-by-step creation
hermes-hr clone               # Clone an existing profile
hermes-hr check --name <n>   # Verify profile purity
hermes-hr list                # List all profiles
hermes-hr status --name <n>  # Show profile runtime status
hermes-hr start --name <n>    # Start profile gateway
hermes-hr stop --name <n>     # Stop profile gateway
hermes-hr restart --name <n>  # Restart profile gateway
hermes-hr deploy              # Deploy constraint system
hermes-hr deploy status       # Show deployment status
hermes-hr deploy --force      # Force redeploy
hermes-hr constraints list    # List all constraint configs
hermes-hr constraints verify  # Verify constraint system
hermes-hr constraints enable   # Enable constraints
hermes-hr constraints disable  # Disable constraints
hermes-hr paths list           # List path whitelist
hermes-hr paths add --name <n> --path /allowed/path
hermes-hr paths remove ...
hermes-hr quota list           # List quota configs
hermes-hr audit               # View audit logs
hermes-hr delete --name <n>   # Delete profile + constraints
hermes-hr version             # Show version
```

---

## 📄 License

**Apache License 2.0** — see [LICENSE](./LICENSE) for full text.

---

## 🤝 Contributing

Contributions are welcome! Please read the documentation in `docs/` before submitting PRs. Key areas for contribution:

- Additional constraint plugin types
- Enhanced purity verification tests
- Profile migration tooling from v3.x
- Integration tests for the constraint system

---

## 📌 Version History

| Version | Date | Status |
|---------|------|--------|
| **v4.7.1** | 2026-05-25 | ✅ Current — Hot-reload constraints, quota system, rollback tutor |
| v4.2 | 2026-05-21 | ✅ Previous — Centralized constraint system, one-command deploy |
| v3.2 | 2026-05-19 | ✅ Legacy — Profile self-sandbox model |

---

*Hermes HR Manager is a Nous Research open-source project.*
