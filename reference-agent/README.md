# Reference Agent: `penang-makan-scout`

This directory contains the complete reference implementation for the **Penang Makan Scout & DevFest George Town 2026 Concierge**, powered by **Gemini 4 Hydrogen (`gemini-4-hydrogen`)**.

> **Recommended Workshop Path:** Scaffold a fresh project first with `agents-cli scaffold create penang-makan-scout --agent adk_python --prototype` (so you get the full `agents-cli` manifest, FastAPI/A2A surface, Dockerfile, and eval runner), and then use Antigravity CLI (`agy`) or copy these files into `app/`, `data/`, and `tests/eval/`.

## Architecture

```text
penang_concierge (root orchestrator + responsibility_guardrail_callback, gemini-4-hydrogen)
├── makan_scout         -> search_penang_makan (local JSON) + google_search & google_maps_grounding (via AgentTool)
├── budget_vibe_guard   -> rating >= 4.3, Halal/vegetarian guardrails, get_conversion_rate (Hexarate API)
└── devfest_gt_buddy    -> search_devfest_agenda (official Dec 12, 2026 DevFest George Town agenda)
```

## Quick Sync into a Scaffolded Project

```bash
# 1. Scaffold with agents-cli
agents-cli scaffold create penang-makan-scout --agent adk_python --prototype
cd penang-makan-scout

# 2. Configure .env (gitignored - NEVER commit secrets!)
cp ../reference-agent/.env.example .env
# Edit .env with your GOOGLE_CLOUD_PROJECT and keep GOOGLE_CLOUD_LOCATION=global for gemini-4-hydrogen

# 3. Copy reference agent files (preserve your scaffold's fast_api_app.py)
cp -r ../reference-agent/data ./data
cp ../reference-agent/app/agent.py ../reference-agent/app/tools.py ../reference-agent/app/guardrails.py ./app/
cp ../reference-agent/tests/eval/eval_config.yaml ./tests/eval/
cp ../reference-agent/tests/eval/datasets/devfest-gt-dataset.json ./tests/eval/datasets/

# 4. Smoke test & evaluate
agents-cli run -v "What time is Fon's workshop and where can I get Halal food nearby under RM 30 in SGD?"
agents-cli eval run --dataset tests/eval/datasets/devfest-gt-dataset.json
```
