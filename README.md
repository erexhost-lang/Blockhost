# ☁️ Blockhost: The Next-Gen Developer PaaS & Cloud Core

> **The Central Compute, Ingress, and Identity Backbone of the Blockhost Ecosystem.**  
> *Deploy Docker Web Apps, Managed Databases, and High-Density Game Servers with Heroku simplicity, zero-downtime blue/green cutovers, and instant TLS.*

[![Buy on Lemon Squeezy](https://img.shields.io/badge/Lemon%20Squeezy-Get%20BlockHost%20Pro%20Kit%20($49%20One--Time)-blue?style=for-the-badge&logo=lemon)](https://blockhost.lemonsqueezy.com/checkout/buy/blockhost-pro)

> [!TIP]
> **Commercial Self-Hosted Release Available:** Want to self-host your own cloud on any VPS or local machine?  
> Get the **[BlockHost Pro Kit on Lemon Squeezy](https://blockhost.lemonsqueezy.com/checkout/buy/blockhost-pro)** (100% One-Time Purchase, Unlimited Personal & Client Apps, Cython C-compiled binaries, 1-Click Multi-OS Installer).

---

## 🌐 The Blockhost Ecosystem at a Glance

Blockhost is an integrated, developer-first cloud platform engineered to take software from natural language prompts to production infrastructure without friction. The platform is composed of four interconnected pillars:

```
┌───────────────────────────────────────────────────────────────────────────────────┐
│                           CENTRAL IDENTITY & WALLET                               │
│         Argon2id SSO • 6-Digit Email OTP • RS256/HMAC JWT • Platform Credits      │
└────────────────────────────────────────┬──────────────────────────────────────────┘
                                         │
        ┌────────────────────────────────┼────────────────────────────────┐
        ▼                                ▼                                ▼
┌──────────────────────┐      ┌──────────────────────┐      ┌──────────────────────┐
│   BLOCKHOST STUDIO   │      │    BLOCKHOST CLI     │      │   BLOCKHOST CLOUD    │
│  (AI Vibe-Coding IDE)│      │  (Terminal AI & Dev) │      │  (Core PaaS Engine)  │
│                      │      │                      │      │                      │
│ • Natural Language UI│      │ • Terminal AI (`bh`) │      │ • Dynamic Ingress    │
│ • Docker Sandboxes   │◄────►│ • Local Dev Server   │◄────►│ • Blue/Green Deploys │
│ • Live Web Preview   │ sync │ • 1-Command Deploy   │ push │ • Managed Databases  │
│ • 1-Click Publishing │      │ • Context Memory     │      │ • Rate-Limit Guards  │
└──────────────────────┘      └──────────────────────┘      └──────────┬───────────┘
                                                                       │
                                                                       ▼
                                                            ┌──────────────────────┐
                                                            │ BLOCKHOST CLOUD VPS  │
                                                            │ (Dedicated Compute)  │
                                                            │                      │
                                                            │ • Bare-Metal / VPS   │
                                                            │ • Automated SSH/UFW  │
                                                            │ • In-VM Metrics Agent│
                                                            │ • Abuse Mitigation   │
                                                            └──────────────────────┘
```

### The 4 Pillars:
1. **[Blockhost PaaS (Core)](file:///home/seems/blockhost)** *(this repository)*: Central control plane, worker node agents, dynamic Caddy ingress, blue/green deployment cutover, managed databases, and credit wallet.
2. **[Blockhost CLI (`bh`)](file:///home/seems/Tiaga)**: Terminal AI pair programmer, local hot-reloading dev server, project synchronizer (`bh pull`), and cloud deployment runner (`bh deploy`).
3. **[Blockhost Studio](file:///home/seems/trivia)**: Web-based AI vibe-coding IDE with live sandboxes, AST code synthesis, visual diff inspection, and 1-click cloud publishing.
4. **[Blockhost Cloud VPS](file:///home/seems/blockhost-vps)**: Managed infrastructure tier that provisions, bootstraps, and hardens dedicated cloud VPS instances backed by the central wallet.

---

## 🏗️ High-Level PaaS Architecture

```mermaid
graph TD
    classDef client fill:#0f172a,stroke:#38bdf8,stroke-width:2px,color:#fff;
    classDef proxy fill:#1e293b,stroke:#06b6d4,stroke-width:2px,color:#fff;
    classDef control fill:#18181b,stroke:#f59e0b,stroke-width:2px,color:#fff;
    classDef node fill:#14532d,stroke:#22c55e,stroke-width:2px,color:#fff;
    classDef db fill:#3b0764,stroke:#a855f7,stroke-width:2px,color:#fff;

    Users["👨‍💻 Developers / End-Users"]:::client
    CLI["⚡ Blockhost CLI (bh)"]:::client
    Studio["🎨 Blockhost Studio"]:::client

    subgraph edgeRouting ["🌐 Global Ingress & Routing"]
        Caddy["Caddy Edge Proxy (Automated TLS & Admin API)"]:::proxy
        GameProxy["TCP / UDP Game Proxy"]:::proxy
    end

    subgraph controlPlane ["⚙️ Control Plane (FastAPI + Celery)"]
        API["FastAPI Backend (:8080)"]:::control
        Worker["Celery Worker (Provisioning & Billing)"]:::control
        PG[("PostgreSQL\n(Users, Apps, Revisions, Domains)")]:::db
        Redis[("Redis\n(Rate Limiting & Cooldowns)")]:::db
    end

    subgraph workerFleet ["🖥️ Node Fleet (Worker Instances)"]
        Node1["Worker Node 1 (:9000 Agent)"]:::node
        Node2["Worker Node 2 (:9000 Agent)"]:::node
        Volumes[("Persistent Volume Mounts (/data)")]:::db
    end

    Users -->|HTTPS| Caddy
    CLI -->|REST / WebSockets| API
    Studio -->|REST API| API
    Users -->|TCP/UDP| GameProxy

    Caddy -->|Internal Reverse Proxy| Node1
    Caddy -->|Internal Reverse Proxy| Node2
    GameProxy --> Node1

    API --> PG
    API --> Redis
    Worker --> PG
    Worker --> Redis
    Worker -->|HTTP Commands| Node1
    Worker -->|HTTP Commands| Node2

    Node1 --> Volumes
    Node2 --> Volumes
    Node1 -.->|Heartbeat / Stats| API
    Node2 -.->|Heartbeat / Stats| API
```

---

## 🚀 Key Features

### 1. Zero-Downtime Blue/Green Deployments
- When an updated bundle is deployed, Blockhost spins up the new container version on a distinct dynamic port (`32768–60999`).
- The system executes health probes against the new instance. Once passing, Caddy traffic cuts over instantly.
- The node agent automatically stops and cleans up (`docker rm -f`) the retired container, releasing RAM and CPU with zero leaks.

### 2. Abuse Prevention & Cooldown Rate Limiting
- **Concurrency Lock**: Prevents duplicate concurrent builds on the same application (`HTTP 409 Conflict`).
- **2-Minute Cooldown**: Enforces a strict 120-second Redis-backed rate limit per app. Attempts within the cooldown window return `HTTP 429 Too Many Requests` with the exact remaining wait time and `Retry-After` header.

### 3. Dynamic Ingress & Instant TLS
- Driven by Caddy's dynamic Admin API.
- Automatically handles wildcard platform subdomains (`*.blockhost.nx.kg`), local loopback addresses (`http://127.0.0.1:<port>`), and user custom domains with automated Let's Encrypt SSL.

### 4. Managed Databases
- 1-click provisioning of dedicated containerized databases: **PostgreSQL, MySQL, Redis, MongoDB**.
- Automatic credentials generation, internal DNS hostname assignment, and AES-encrypted connection strings.

### 5. Unified Identity & Wallet (SSO)
- Primary source of truth for all users in the ecosystem:
  - Password hashing with **Argon2id**.
  - 6-digit email OTP verification.
  - Unified credit balance (`1 credit = $0.01`).

---

## 📁 Repository Structure

```text
blockhost/
├── src/
│   ├── blockhost_backend/        # FastAPI Control Plane
│   │   ├── api/                  # REST routes (auth, apps, nodes, projects, databases)
│   │   ├── config/               # Settings, production hardening, environment flags
│   │   ├── database/             # SQLAlchemy ORM models (AppDeployment, DeploymentRevision)
│   │   ├── runtime/              # Multi-framework Docker runtime generators
│   │   ├── services/             # Ingress, billing, rate limiting, and node capacity
│   │   └── worker/               # Celery async provisioning tasks
│   ├── blockhost_agent/          # Python daemon running on worker nodes
│   │   └── agent.py              # Docker container lifecycle, health checks, cleanup
│   └── website/                  # Next.js customer web console (:3001)
├── tests/                        # Comprehensive pytest test suite
└── docker-compose.yml            # Local dev orchestration (PostgreSQL, Redis, Caddy)
```

---

## 🛠️ Quickstart (Local Development)

### 1. Prerequisites
- Python 3.12+ & `uv` (or `virtualenv`)
- Docker Engine & Docker Compose
- Node.js 20+ (for the web console)

### 2. Start Supporting Services
```bash
docker compose up -d blockhost-local-postgres blockhost-local-redis
```

### 3. Setup Backend Environment
```bash
python3 -m venv .venv
source .venv/bin/activate
uv pip install -e ".[dev]"
```

Configure your `.env` (or copy from `.env.example`):
```env
DATABASE_URL=postgresql+psycopg2://postgres:postgres@127.0.0.1:5432/blockhost
REDIS_URL=redis://127.0.0.1:6379/0
JWT_SECRET_KEY=your-secure-jwt-secret-key-32-chars-minimum
INTERNAL_API_TOKEN=internal-cluster-secret-token
RATE_LIMIT_DEPLOY_COOLDOWN_SECONDS=120
```

### 4. Run the Control Plane & Node Agent
```bash
# Terminal 1: FastAPI Control Plane
uvicorn blockhost_backend.main:app --host 127.0.0.1 --port 8080 --reload

# Terminal 2: Celery Worker
celery -A blockhost_backend.worker.celery_app worker -Q provisioning,billing,maintenance -l info

# Terminal 3: Node Agent
uvicorn blockhost_agent.agent:app --host 127.0.0.1 --port 9000 --reload
```

---

## 📡 Core API Reference

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/api/auth/register` | `POST` | Register user; issues 6-digit OTP verification email |
| `/api/auth/verify-email` | `POST` | Confirm email OTP; returns bearer token |
| `/api/auth/login` | `POST` | Authenticate with email and password |
| `/api/apps` | `GET` / `POST` | List user apps or create a new app deployment |
| `/api/apps/{id}` | `GET` | App status, assigned host port, and live public URL |
| `/api/apps/{id}/source` | `POST` | Upload `.tar.gz` application workspace bundle |
| `/api/apps/{id}/deploy` | `POST` | Trigger build & run (enforces 120s cooldown & concurrency lock) |
| `/api/apps/{id}/revisions` | `GET` | List all historical deployment revisions |
| `/api/apps/{id}/rollback` | `POST` | Roll back instantly to a previous revision image |
| `/api/databases` | `GET` / `POST` | Manage PostgreSQL, MySQL, Redis, or Mongo instances |

---

## 📄 License
Proprietary © Seems Engineering. All rights reserved.
