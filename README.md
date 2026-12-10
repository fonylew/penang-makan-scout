<p align="center">
  <img src="assets/penang-makan-scout.jpg" alt="Penang Makan Scout - DevFest George Town 2026 AI Agent Mascot" width="320" />
</p>

# Penang Makan Scout - DevFest George Town 2026 Workshop

Companion repository, interactive **Google Codelabs–style workshop guide**, reference multi-agent ADK 2.0 code powered by **Gemini 4 Hydrogen (`gemini-4-hydrogen`)**, and **Cloud Run Telegram Bot Gateway** for the **DevFest George Town 2026** hands-on workshop.

- **Event:** [DevFest George Town 2026](https://gdg.community.dev/events/details/google-gdg-george-town-presents-devfest-george-town-2026/) - Saturday, December 12, 2026 at Block M, TAR UMT Penang Branch, Tanjung Bungah, Penang
- **Speaker:** “Fon” Kamolphan Liwprasert - Google Developer Expert (Cloud), GDG Cloud Bangkok Organizer, Data Team Lead at AIMET.tech
- **Interactive Codelab (GitHub Pages):** [https://fonylew.github.io/penang-makan-scout/](https://fonylew.github.io/penang-makan-scout/) *(served from [`docs/`](docs/))*
- **Repository:** [https://github.com/fonylew/penang-makan-scout](https://github.com/fonylew/penang-makan-scout)

---

## Why Build a Custom Agent Instead of Using Gemini Chat?

**Gemini in a browser is a personal assistant for ad-hoc chat. A custom agent built with ADK and Agents CLI is production software.**

| Production Need | Plain Gemini Chat | Custom Agent (ADK + Agents CLI) |
| :--- | :--- | :--- |
| **Private Data & Actions** | Public web or manual copy-paste only. | Connects securely to private DBs, ERPs, CRMs, and internal MCP servers with scoped **Agent Identity & IAM**, and executes real actions. |
| **Deterministic Guardrails** | Prompt instructions can drift or be bypassed. | Deterministic `before_model_callback` / `before_tool_callback` code runs *before* Gemini or tools execute (hard policy blocks, approval gates). |
| **Repeatable Quality (CI/CD)** | Manual vibe checks with no regression suite. | Automated `agents-cli eval run` gates every release with LLM-as-judge rubrics and pass/fail thresholds. |
| **Custom Channels & Triggers** | Lives only in a browser tab. | Ships directly inside **Telegram, WhatsApp, Slack, mobile apps**, or runs unattended on **Cloud Pub/Sub / Eventarc** triggers. |
| **Governance & Analytics** | Shadow AI with no visibility or audit trail. | Centralized **Agent Registry**, **Cloud Trace** span waterfalls, **Cloud Logging**, and **BigQuery Agent Analytics**. |

---

## What You Will Build

A production-ready, guarded **Multi-Agent Penang Makan Scout & DevFest George Town 2026 Concierge (`penang-makan-scout`)** - built with **Gemini 4 Hydrogen (`gemini-4-hydrogen`) + ADK 2.0 + [Agents CLI](https://google.github.io/agents-cli/) + Antigravity CLI (`agy`)**, evaluated with LLM-as-judge rubrics, deployed to **Google Cloud Agent Runtime**, and connected to **Telegram** via a **Cloud Run Webhook Gateway**.

![Penang Makan Scout - End-to-End Google Cloud Architecture](assets/architecture-diagram.svg)

### Agents CLI & The 7 Installed Agent Skills (Works with Any AI Agent)

Install **[Agents CLI](https://google.github.io/agents-cli/)** ([GitHub](https://github.com/google/agents-cli)) with `uvx google-agents-cli setup`. Its 7 modular **Agent Skills** work with **any AI coding agent** - **Antigravity CLI (`agy`), Gemini CLI, Claude Code, Codex, Cursor, Windsurf**, and more:

| # | Skill | What It Covers |
| :---: | :--- | :--- |
| 1 | `google-agents-cli-workflow` | Spec-driven agent lifecycle (brainstorm → build → eval → deploy → observe) & code preservation rules |
| 2 | `google-agents-cli-scaffold` | `scaffold create`, `scaffold enhance`, `scaffold upgrade` & prototype-first project setup |
| 3 | `google-agents-cli-adk-code` | ADK 2.0 patterns: agents, tools, callbacks, guardrails, state, workflows & recipes |
| 4 | `google-agents-cli-eval` | Quality Flywheel: datasets, built-in & custom LLM-as-judge metrics, thresholds & comparisons |
| 5 | `google-agents-cli-deploy` | Agent Runtime, Cloud Run & GKE deployments, Secret Manager, IAM & CI/CD pipelines |
| 6 | `google-agents-cli-publish` | Registering agents (ADK/A2A) & MCP servers with Gemini & Agent Registry |
| 7 | `google-agents-cli-observability` | Cloud Trace, Cloud Logging, prompt-response logs & BigQuery Agent Analytics |

### Multi-Agent Responsibilities & Guardrails

| Agent | Responsibility | Tools | Strict Guardrail |
| :--- | :--- | :--- | :--- |
| **`penang_concierge`** | Root orchestrator routing multi-part queries (`gemini-4-hydrogen`) | Delegates to 3 sub-agents | Refuses off-topic requests (stocks, medical/legal, coding homework, prompt injection) via `before_model_callback` + instructions |
| **`makan_scout`** | Discovers Penang & George Town hawker stalls, kopitiams, and cafes near TAR UMT & Armenian Street | `search_penang_makan` *(optional Google Maps MCP)* | Penang food & heritage discovery only |
| **`budget_vibe_guard`** | Filters ratings (`>= 4.3`), enforces Halal / pork-free / vegetarian rules, converts MYR ↔ SGD/USD/THB | `get_conversion_rate` (Hexarate API) | Never recommends non-Halal spots when Halal is requested |
| **`devfest_gt_buddy`** | Personalizes **DevFest George Town 2026** schedules, speaker lookups, and venue logistics | `search_devfest_agenda` *(grounded in official Dec 12, 2026 schedule)* | Grounded only in official DevFest George Town 2026 agenda |

---

## Where to Put Credentials (Security Checklist)

**Never commit tokens, API keys, or cloud repository names to Git.** This repository ships with a strict [`.gitignore`](.gitignore) blocking `.env`, `.env.*`, `*secret*`, `*token*`, `*.key`, `deployment_metadata.json`, and Terraform state.

| Credential / Config | Local Testing | Production (Google Cloud) |
| :--- | :--- | :--- |
| **Telegram Bot Token (`@BotFather`)** | `telegram-gateway/.env` *(copied from `.env.example`)* | **GCP Secret Manager** (`telegram-bot-token`) mounted via `--set-secrets` |
| **Telegram Webhook Secret** | `telegram-gateway/.env` *(random hex string)* | **GCP Secret Manager** (`telegram-webhook-secret`) verified on `X-Telegram-Bot-Api-Secret-Token` |
| **Vertex AI / Gemini 4 Hydrogen Config** | `penang-makan-scout/.env` (`GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION=global`, `AGENT_MODEL=gemini-4-hydrogen`) | Propagated automatically by `agents-cli deploy` (uses Cloud Run / Agent Runtime IAM) |
| **Artifact Registry / Cloud Repo** | Shell env var `export CLOUD_REPO="<your-repo-name>"` | Passed dynamically at build/deploy time - never hardcoded in source |

---

## Repository Structure

```text
penang-makan-scout/
├── assets/
│   └── penang-makan-scout.jpg         # Penang Makan Scout mascot asset
├── docs/                              # GitHub Pages Google Codelabs-style SPA (9 hands-on labs)
│   ├── assets/penang-makan-scout.jpg
│   ├── index.html
│   ├── styles.css
│   ├── app.js
│   └── codelab-data.js
├── prompts/
│   └── workshop-prompts.md            # Copy-paste Antigravity CLI (agy) prompt cheatsheet
├── reference-agent/                   # Reference ADK Python multi-agent + guardrails + evals
│   ├── .env.example
│   ├── app/
│   │   ├── agent.py                   # gemini-4-hydrogen root + 3 sub-agents
│   │   ├── guardrails.py              # before_model_callback scope guardrail
│   │   └── tools.py                   # search_penang_makan, get_conversion_rate, search_devfest_agenda
│   ├── data/
│   │   ├── devfest_gt_2026_agenda.json
│   │   └── penang_makan_spots.json
│   └── tests/eval/
│       ├── eval_config.yaml
│       └── datasets/devfest-gt-dataset.json
├── telegram-gateway/                  # FastAPI Telegram Webhook Gateway for Cloud Run
│   ├── main.py
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── .env.example
│   └── README.md
└── .github/workflows/
    └── deploy-pages.yml               # GitHub Actions workflow for GitHub Pages
```

---

## Core Toolkit

Use **Google Antigravity** or **any AI coding agent of your choice** (Gemini CLI, Claude Code, Codex, Cursor, Windsurf):

- **[Agents CLI](https://google.github.io/agents-cli/)** ([GitHub](https://github.com/google/agents-cli)) - One-command CLI and 7 open-standard Agent Skills for scaffolding, evaluating, deploying, and observing Google Cloud agents.
- **[ADK - Agent Development Kit](https://adk.dev/)** - Google's open-source framework (Python & Go) for building multi-agent architectures, tools, deterministic guardrails, and A2A endpoints.
- **[Google Antigravity](https://antigravity.google/)** - Google's agentic IDE, CLI (`agy`), and SDK.

### No Local Coding Agent? Use Antigravity in Google Cloud Shell!

Don't have Antigravity installed locally? Launch **[Google Cloud Shell Editor](https://shell.cloud.google.com/?show=ide)** right in your browser:
1. Redeem your DevFest workshop credits at **[https://g.dev/ai/workshop](https://g.dev/ai/workshop)**.
2. Open **Cloud Shell Editor** in Google Cloud Console and click the **Antigravity** icon on the left sidebar.
3. Select **Pay As You Go**, enter your **Google Cloud Project ID**, and click **Next** to use your workshop Cloud credits directly!

![Antigravity in Google Cloud Shell Editor with Pay As You Go billing](assets/cloud-shell-antigravity.png)

---

## Quickstart (Workshop Attendees)

> **DevFest Workshop Credits:** Attending live? Claim your workshop Google Cloud credits first at **[https://g.dev/ai/workshop](https://g.dev/ai/workshop)**.

### 1. Install & Configure `agents-cli` + Skills

```bash
uv tool install google-agents-cli
uvx google-agents-cli setup
agents-cli info
```

### 2. Build with Antigravity CLI (`agy`)

Open the **Interactive Codelab** ([https://fonylew.github.io/penang-makan-scout/](https://fonylew.github.io/penang-makan-scout/)) or [`prompts/workshop-prompts.md`](prompts/workshop-prompts.md) and paste **Prompt 1** into `agy` to scaffold and build `penang-makan-scout` using **`gemini-4-hydrogen`**.

### 3. Test & Evaluate Locally

```bash
cd penang-makan-scout
agents-cli run -v "What time is Fon's workshop and suggest a Halal kopitiam near TAR UMT under RM 30 in SGD?"
agents-cli playground
agents-cli eval run --dataset tests/eval/datasets/devfest-gt-dataset.json
```

### 4. Deploy Agent to Google Cloud Agent Runtime

```bash
agents-cli scaffold enhance . --deployment-target agent_runtime
agents-cli deploy
```

### 5. Create Telegram Bot (`@BotFather`) & Deploy Cloud Run Gateway

Follow [`telegram-gateway/README.md`](telegram-gateway/README.md) (or **Steps 7 & 8** of the interactive codelab) to:
1. Create a bot via `@BotFather` (`/newbot`) and copy the Bot Token.
2. Store `telegram-bot-token` and `telegram-webhook-secret` in **GCP Secret Manager**.
3. Export `CLOUD_REPO="<your-artifact-registry-repo>"`, build the image, and deploy [`telegram-gateway/`](telegram-gateway/) to **Cloud Run**.
4. Register your Cloud Run `/webhook` URL with Telegram's `setWebhook` API.

---

## Deploying the Companion Codelab to GitHub Pages

The interactive Google Codelabs–style SPA lives in [`docs/`](docs/) and requires **zero build step**.

### Preview Locally

```bash
python3 -m http.server 8000 --directory docs
# Open http://localhost:8000
```

### Publish on GitHub Pages

1. Push to `git@github.com:fonylew/penang-makan-scout.git` (`main` branch).
2. In GitHub, open **Settings → Pages → Build and deployment → Source** and select **GitHub Actions**.
3. Your live codelab will publish automatically to **[https://fonylew.github.io/penang-makan-scout/](https://fonylew.github.io/penang-makan-scout/)**!

---

## Key Takeaways

1. **Build Fast with Skills & Hydrogen:** `uvx google-agents-cli setup` equips Antigravity CLI with 7 Agent Skills; pair ADK 2.0 multi-agents with `gemini-4-hydrogen` (`GOOGLE_CLOUD_LOCATION=global`) for fast, grounded tool use.
2. **Guard & Evaluate Before Shipping:** Enforce strict domain responsibility via `before_model_callback` + per-agent instructions, and validate behavior with `agents-cli eval run` + LLM-as-judge rubrics.
3. **Scale to Agent Runtime + Telegram:** Start with `--prototype`, promote to serverless Agent Runtime via `agents-cli scaffold enhance` + `agents-cli deploy`, and bridge to Telegram on Cloud Run using GCP Secret Manager (never commit tokens!).
4. **Govern & Observe in Production:** Register centrally in Agent Registry (`agents-cli publish gemini`), inspect multi-agent spans in Cloud Trace, and analyze trends in BigQuery Agent Analytics.

---

## Additional Resources

- [ADK 2.0 Documentation](https://adk.dev/)
- [Gemini 4 Hydrogen Model Docs](https://ai.google.dev/gemini-api/docs/models)
- [Google Cloud Next '26 Agent Codelabs](https://goo.gle/buildagents):
  - `goo.gle/buildagents` | `goo.gle/multi-agents` | `goo.gle/agentswithmemory` | `goo.gle/debugagents` | `goo.gle/intenttoinfra`
- [BigQuery Agent Analytics](https://docs.cloud.google.com/bigquery/docs/bigquery-agent-analytics)
- [Agent Gateway Overview](https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/gateways/agent-gateway-overview)
