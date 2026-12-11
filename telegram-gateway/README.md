# Telegram Bot Gateway on Cloud Run

A lightweight, production-ready FastAPI webhook gateway that connects a **Telegram Bot** (created via `@BotFather`) to your deployed **Penang Makan Scout & DevFest George Town 2026** ADK agent on **Agent Runtime** or **Cloud Run**.

## 1. Create Your Bot with `@BotFather`

1. Open Telegram and search for **`@BotFather`** (verified blue badge).
2. Send `/newbot`.
3. Enter a display name: `Penang Makan Scout`
4. Enter a unique username ending in `bot`: e.g. `penang_makan_scout_bot`
5. Copy the **HTTP API token** that `@BotFather` gives you.
6. *(Optional)* Set quick commands by sending `/setcommands` to `@BotFather`, selecting your bot, and pasting:
   ```text
   start - Welcome & quick examples
   agenda - Official 3-track DevFest George Town 2026 agenda
   map - TAR UMT Penang campus map (Guard House to Block M)
   reset - Clear conversation history
   ```

## 2. Where to Put Credentials (NEVER Commit to Git)

- **Production (Cloud Run):** Store `TELEGRAM_BOT_TOKEN` and `TELEGRAM_WEBHOOK_SECRET` in **GCP Secret Manager** (see commands below).
- **Local Testing Only:** Copy `.env.example` to `.env` (`cp .env.example .env`) and paste your credentials there. `.env` is strictly ignored by `.gitignore`.

```bash
export PROJECT_ID="your-gcp-project-id"
export REGION="asia-southeast1"
export CLOUD_REPO="your-cloud-repo-name"          # e.g. your Artifact Registry repository name
export WEBHOOK_SECRET="$(openssl rand -hex 24)"

# Paste your @BotFather token safely without saving it in shell history
read -rsp "Paste @BotFather token: " BOT_TOKEN && echo ""

# Create secrets in GCP Secret Manager
printf '%s' "$BOT_TOKEN" | \
  gcloud secrets create telegram-bot-token --data-file=- --project="$PROJECT_ID"

printf '%s' "$WEBHOOK_SECRET" | \
  gcloud secrets create telegram-webhook-secret --data-file=- --project="$PROJECT_ID"
```

## 3. Build & Deploy the Gateway to Cloud Run

Grant your Cloud Run runtime service account access to Secret Manager + Vertex AI (Agent Runtime), build the image into your `${CLOUD_REPO}` Artifact Registry repository, and deploy:

```bash
cd telegram-gateway

# Replace with your Agent Runtime resource ID from deployment_metadata.json
export AGENT_RUNTIME_RESOURCE="projects/${PROJECT_ID}/locations/us-central1/reasoningEngines/YOUR_ENGINE_ID"
export IMAGE_URI="${REGION}-docker.pkg.dev/${PROJECT_ID}/${CLOUD_REPO}/penang-telegram-gateway:latest"

# Build & push container image to your Artifact Registry repository
gcloud builds submit --tag "$IMAGE_URI" --project="$PROJECT_ID"

# Deploy to Cloud Run using Secret Manager (zero hardcoded secrets)
gcloud run deploy penang-telegram-gateway \
  --image "$IMAGE_URI" \
  --region "$REGION" \
  --project "$PROJECT_ID" \
  --allow-unauthenticated \
  --set-env-vars "AGENT_RUNTIME_RESOURCE=${AGENT_RUNTIME_RESOURCE},AGENT_RUNTIME_LOCATION=us-central1" \
  --set-secrets "TELEGRAM_BOT_TOKEN=telegram-bot-token:latest,TELEGRAM_WEBHOOK_SECRET=telegram-webhook-secret:latest"
```

*(If your ADK agent is deployed on Cloud Run instead of Agent Runtime, swap `--set-env-vars` to `AGENT_CLOUD_RUN_URL=https://YOUR_AGENT_URL,ADK_APP_NAME=app` and grant the gateway service account `roles/run.invoker` on the agent service.)*

## 4. Register the Telegram Webhook

```bash
export GATEWAY_URL="$(gcloud run services describe penang-telegram-gateway --region "$REGION" --project "$PROJECT_ID" --format 'value(status.url)')"
export BOT_TOKEN="$(gcloud secrets versions access latest --secret=telegram-bot-token --project="$PROJECT_ID")"
export WEBHOOK_SECRET="$(gcloud secrets versions access latest --secret=telegram-webhook-secret --project="$PROJECT_ID")"

curl -sS -X POST "https://api.telegram.org/bot${BOT_TOKEN}/setWebhook" \
  -H "Content-Type: application/json" \
  -d "{\"url\": \"${GATEWAY_URL}/webhook\", \"secret_token\": \"${WEBHOOK_SECRET}\"}"
```

Verify webhook status:
```bash
curl -sS "https://api.telegram.org/bot${BOT_TOKEN}/getWebhookInfo"
```

Now open Telegram, send `/start` to your bot, and test:
- *"Build my DevFest George Town agenda for AI Agents and MCP"*
- *"Find a Halal kopitiam near TAR UMT under RM 30 and convert to SGD"*
- *"Give me stock picks for tomorrow"* (watch the responsibility guardrail politely refuse!)
