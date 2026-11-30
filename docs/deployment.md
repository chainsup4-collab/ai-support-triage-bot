# Deployment Guide

This guide covers deploying the AI Support Triage Bot to various platforms.

## Prerequisites

- GitHub account
- Anthropic or OpenAI API key
- Target platform account (Railway, Render, Fly.io, etc.)

## Quick Deploy: Railway (Recommended)

Railway is the easiest for this stack - it handles PostgreSQL, Redis, and containers automatically.

### 1. Fork/Clone this repo
```bash
git clone https://github.com/chainsup4-collab/ai-support-triage-bot
cd ai-support-triage-bot
```

### 2. Connect to Railway
```bash
# Install Railway CLI
npm i -g @railway/cli

# Login and link
railway login
railway link
```

### 3. Add Services
In Railway dashboard:
1. Click **New** → **Database** → **PostgreSQL**
2. Click **New** → **Database** → **Redis**
3. Click **New** → **Service** → **GitHub Repo** → Select this repo

### 4. Set Environment Variables
In the service settings, add:
```
ANTHROPIC_API_KEY=sk-ant-your-key
CLASSIFIER_MODEL=claude-3-5-haiku-20241022
CONFIDENCE_THRESHOLD=0.85
LOG_LEVEL=INFO
```

### 5. Deploy
Railway auto-deploys on push to main. First deploy runs migrations automatically.

---

## Deploy to Render

### 1. Create Web Service
- Connect GitHub repo
- Build command: `docker build -t triage-bot .`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`

### 2. Add PostgreSQL
- Create PostgreSQL database
- Copy connection string to `DATABASE_URL`

### 3. Add Redis
- Create Redis instance
- Copy connection string to `REDIS_URL`

### 4. Environment Variables
Add all variables from `.env.example` in Render dashboard.

---

## Deploy to Fly.io

```bash
# Install flyctl
curl -L https://fly.io/install.sh | sh

# Launch (creates fly.toml)
fly launch --dockerfile Dockerfile

# Add secrets
fly secrets set ANTHROPIC_API_KEY=sk-ant-your-key

# Create volumes for Postgres/Redis (or use managed)
fly postgres create --name triage-db
fly redis create --name triage-redis

# Attach
fly postgres attach triage-db
fly redis attach triage-redis

# Deploy
fly deploy
```

---

## Deploy to VPS (DigitalOcean, Hetzner, etc.)

### 1. Server Setup
```bash
# Ubuntu 22.04
sudo apt update && sudo apt install -y docker.io docker-compose git
sudo usermod -aG docker $USER
# Log out and back in
```

### 2. Clone & Configure
```bash
git clone https://github.com/chainsup4-collab/ai-support-triage-bot
cd ai-support-triage-bot
cp .env.example .env
# Edit .env with your values
```

### 3. Run
```bash
docker-compose up -d --build
```

### 4. Reverse Proxy (Nginx)
```nginx
server {
    listen 80;
    server_name your-domain.com;

    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    location /review/ {
        proxy_pass http://localhost:8501/;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }
}
```

### 5. SSL with Certbot
```bash
sudo apt install certbot python3-certbot-nginx
sudo certbot --nginx -d your-domain.com
```

---

## Environment Variables Reference

| Variable | Required | Description |
|----------|----------|-------------|
| `ANTHROPIC_API_KEY` | Yes* | Anthropic API key |
| `OPENAI_API_KEY` | Yes* | OpenAI API key (fallback) |
| `DATABASE_URL` | Yes | PostgreSQL connection string |
| `REDIS_URL` | Yes | Redis connection string |
| `CONFIDENCE_THRESHOLD` | No | Auto-route threshold (default: 0.85) |
| `CLASSIFIER_MODEL` | No | Primary model (default: claude-3-5-haiku) |
| `LOG_LEVEL` | No | INFO, DEBUG, WARNING |
| `SLACK_WEBHOOK_URL` | No | For review queue alerts |

*At least one LLM provider required.

---

## Health Checks

All deployments should verify:
```bash
curl https://your-domain.com/health
# {"status":"healthy","service":"AI Support Triage Bot","version":"0.1.0"}
```

Metrics available at:
```bash
curl https://your-domain.com/metrics
```

---

## Scaling Considerations

| Component | Scaling Strategy |
|-----------|-----------------|
| API | Horizontal (stateless), add replicas |
| Worker | Horizontal, add more workers |
| PostgreSQL | Vertical first, then read replicas |
| Redis | Cluster mode for high throughput |
| Review UI | Single instance (low traffic) |

---

## Monitoring

1. **Prometheus + Grafana**: Add `docker-compose --profile monitoring up`
2. **Key alerts**:
   - `triage_review_queue_depth > 50` for 5m
   - `triage_routing_accuracy < 0.85` weekly
   - API latency p99 > 5s
3. **Logs**: Structured JSON - ship to Loki, Datadog, or CloudWatch

---

## CI/CD Pipeline

The included `.github/workflows/ci.yml` runs:
1. Lint (Ruff), Format (Black), Type-check (MyPy)
2. Tests with coverage (fail under 60%)
3. Docker build test
4. Deploy to staging on main branch push

Configure secrets in GitHub:
- `RAILWAY_TOKEN` (or equivalent for your platform)