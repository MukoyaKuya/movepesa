# Lipia Online 💳

**M-Pesa Payment Gateway** — Simplifying the Safaricom Daraja API.

A full-stack payment platform that allows businesses to accept M-Pesa payments online via STK Push, payment links, and a developer-friendly REST API.

## Architecture

```
lipia-online/
├── frontend/          # Next.js (React) — Dashboard, landing page, payment UI
├── server/            # Django REST Framework — API, business logic, Daraja integration
├── docker-compose.yml # PostgreSQL + Redis services
├── .env.example       # Environment variable template
└── README.md
```

## Tech Stack

| Layer | Technology |
|-------|-----------|
| **Frontend** | Next.js, React, TypeScript, Tailwind CSS |
| **Backend** | Django, Django REST Framework, Python |
| **Database** | PostgreSQL 16 |
| **Cache/Queue** | Redis 7, Celery |
| **Payments** | Safaricom Daraja API (M-Pesa) |
| **Auth** | JWT (SimpleJWT), API Keys |
| **Docs** | drf-spectacular (Swagger/OpenAPI) |

## Quick Start

### Prerequisites

- Python 3.12+
- Node.js 20+
- Docker & Docker Compose (for PostgreSQL + Redis)

### 1. Clone & Setup

```bash
git clone <your-repo-url>
cd lipia-online
cp .env.example .env
```

### 2. Start Services (PostgreSQL + Redis)

```bash
docker compose up -d
```

### 3. Backend Setup

```bash
cd server
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

### 4. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

### 5. Open the App

- **Frontend:** http://localhost:3000
- **API Docs (Swagger):** http://localhost:8000/api/docs/
- **Admin Panel:** http://localhost:8000/admin/

## Features

- ✅ **STK Push** — Trigger M-Pesa payment prompt on customer's phone
- ✅ **Payment Links** — Generate shareable payment links (no API needed)
- ✅ **Developer API** — REST API with API key authentication
- ✅ **Webhooks** — Receive real-time payment notifications
- ✅ **Transaction History** — Track all payments in the dashboard
- ✅ **API Documentation** — Interactive Swagger docs
- ✅ **User Authentication** — JWT-based auth with email/password

## API Endpoints

| Endpoint | Description |
|----------|-------------|
| `POST /api/auth/` | Login |
| `POST /api/auth/registration/` | Register |
| `POST /api/payments/stk-push/` | Initiate STK Push |
| `POST /api/payments/stk-push/query/` | Query STK Push status |
| `GET /api/transactions/` | List transactions |
| `POST /api/daraja/callback/` | Safaricom callback webhook |
| `POST /api/payment-links/` | Create payment link |
| `GET/PUT/DELETE /api/api-keys/<id>/` | Manage API keys |
| `POST /api/webhooks/` | Register webhook |

## License

MIT
