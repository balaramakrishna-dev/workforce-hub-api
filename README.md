# Project Management API (Backend)

A FastAPI service for an internal **employee, project and resource management platform**. It is the backend for [workforce-hub-ui](https://github.com/balaramakrishna-dev/workforce-hub-ui) and also acts as a **central identity hub**: other internal applications can check user tokens and per-application roles against it.

> Branding in this repository is a placeholder (`Northwind Technologies`). Set your own through environment variables (see [Configuration](#configuration)).
>
> **Just want to see it?** The frontend has a built-in demo mode that runs the whole UI on sample data with no backend. Clone the UI repo and run `npm install && npm run dev`.

---

## What it does

| Domain | Capabilities |
|---|---|
| **Identity & sessions** | Microsoft Entra ID (Azure AD) single sign-on, JWT access/refresh tokens, multiple sessions per device, revoke one session or all of them |
| **Employees** | Users synced from the Microsoft 365 directory (Graph API), system roles, activate/deactivate, soft delete, profile data |
| **Organization** | Practices (business units / departments) with a Practice Head, members assigned to practices |
| **Invitations** | Invite people by email with a role (and optional practice). The token expires after 7 days and the role is applied automatically on first login |
| **Clients** | The customers that projects are delivered for |
| **Projects** | Projects linked to a client, one or more practices, a delivery/project/technical manager, status, priority, billing type and dates |
| **Project members** | Team allocation (billable / buffer / contract buffer), substitutes, start and end dates, and a full **audit history** of joins, exits, and role or allocation changes |
| **Resource tracking** | A view across the organization of who is allocated where, filterable by practice, project, allocation type and status. It also shows people on the bench (no project) |
| **Applications (SSO hub)** | Register other internal apps, issue API keys, define per-app roles, assign users. External apps call `/auth/verify` to get the user's role in their app |
| **Notifications** | HTML emails sent through Microsoft Graph for invitations, welcome, role upgrades, practice-head assignment, deactivation and reactivation |

---

## Tech stack

- **Python 3.11**, **FastAPI**, **Uvicorn**
- **PostgreSQL** with **SQLAlchemy 2.0 (async, `asyncpg`)**
- **Alembic** for schema migrations
- **Pydantic v2** / `pydantic-settings` for validation and configuration
- **python-jose** for JWT, **httpx** for the Microsoft identity platform and Graph API
- **Docker**, deployed to **Google Cloud Run** by GitHub Actions (Cloud SQL Unix socket supported)

---

## Architecture

The code is layered so that each concern lives in one place:

```
HTTP request
   │
   ▼
app/api/v1/endpoints/*   ← Routers: input validation, permission checks, HTTP responses
   │   uses
   ├── app/core/dependencies.py  ← Auth dependencies (JWT user, API key, role guards)
   ▼
app/services/*           ← Business logic and DB queries (stateless classes, one per domain)
   │
   ▼
app/models/*             ← SQLAlchemy ORM models (tables, indexes, relationships)
   │
   ▼
PostgreSQL               ← Schema versioned by alembic/versions/*
```

```
app/
├── main.py                 # App factory, CORS, exception handlers, lifespan (auto-migrate in PROD)
├── api/v1/
│   ├── router.py           # Mounts every router under /api/v1
│   └── endpoints/          # auth, auth_verify, user, organization, practice, invitation,
│                           # client, project, project_member, resource_tracking,
│                           # application, application_role, user_application_role, seed
├── core/
│   ├── config.py           # Settings loaded from env/.env (DB, JWT, Microsoft, branding)
│   ├── security.py         # JWT create/verify, token hashing
│   ├── dependencies.py     # get_current_user, require_role(...), verify_api_key, get_user_or_api_key
│   ├── exceptions.py       # AuthException / AppException + JSON handlers
│   ├── constants.py        # Central constants (token types, OAuth, pagination, messages)
│   └── logging.py          # Console + rotating file logging
├── db/database.py          # Async engine, session factory, get_db (commit/rollback per request)
├── models/                 # ORM models and enums
├── schemas/                # Pydantic request/response models
├── services/               # Domain services (see below)
└── utils/role_setup.py     # Default app roles and the job-title → role mapping
```

### Key design decisions

- **Async end to end.** Routers, services and DB access are `async`. `get_db` opens one session per request, commits on success and rolls back on any exception.
- **Service layer.** Routers stay thin. Services such as `project_service` and `auth_service` are module-level singletons with static async methods, so they are easy to reuse across routers (for example, the `auth/verify` flow uses four services).
- **Soft deletes with partial unique indexes.** Most entities carry `is_deleted` and `is_active`. Uniqueness of names and codes is enforced only among non-deleted rows (`UNIQUE ... WHERE is_deleted = false`), so a deleted name can be reused.
- **Audit columns.** `created_by`, `updated_by`, `created_at` and `updated_at` appear on most tables. Project membership changes are written to `project_member_history`.
- **UUID primary keys** generated in Postgres (`uuid_generate_v4()`).
- **Enums as Postgres ENUM types** (`user_role`, `project_status`, `member_allocation_type`, ...).
- **Migrations run automatically on startup only when `ENVIRONMENT=PROD`.** In other environments you run them yourself.

---

## Authentication & authorization

### 1. User login (Microsoft SSO → app JWT)

```
Browser             Frontend                 Backend                     Microsoft
   │  click "Sign in"  │                          │                           │
   │──────────────────▶│ GET /auth/login?frontend_url=…                       │
   │                   │─────────────────────────▶│ build authorize URL       │
   │                   │◀──── { auth_url } ───────│ (state = frontend_url)    │
   │◀── redirect ──────│                          │                           │
   │───────────────────────── sign in ───────────────────────────────────────▶│
   │                                              │◀── GET /auth/callback?code│
   │                                              │ exchange code → MS token  │
   │                                              │ fetch /me profile (Graph) │
   │                                              │ find user by MS id, or by │
   │                                              │ email (pre-created), or   │
   │                                              │ create as EMPLOYEE        │
   │                                              │ create session + JWTs     │
   │◀── redirect {frontend}/auth/callback?access_token=…&refresh_token=… ─────│
```

- **Access token**: JWT (HS256), 15 minutes by default, with claims `sub`, `email`, `role`, `type=access`.
- **Refresh token**: JWT, 90 days by default. Only its **SHA-256 hash** is stored, in `user_sessions`. Each refresh **rotates** the token.
- Each session records device, browser, OS, IP and last activity, so users can view and revoke their sessions.
- Deleted or deactivated users are blocked at login and on every authenticated request.

### 2. System roles

`super_admin`, `admin`, `practice_head`, `technical_manager`, `technical_lead`, `employee`

Route guards in `core/dependencies.py`:

| Dependency | Used for |
|---|---|
| `get_current_user` | Any signed-in user |
| `require_super_admin` | Practices, clients (write), invitations, org sync, applications, role changes |
| `require_practice_head` | Super admin or practice head |
| inline role checks | e.g. project creation is open to super admin, admin and practice head, and project lists are scoped by role |

### 3. Central SSO hub for other internal apps

Other internal tools reuse the same login and user directory:

1. A super admin registers an **Application** and receives an API key once: `ppms_live_<random>`. Only the SHA-256 hash and a 12-character prefix are stored.
2. Creating an application also creates the **default role set** (Super Admin, Admin, Technical Manager, Technical Lead, Employee, with Employee as the default).
3. The external app sends `POST /api/v1/auth/verify` with `Authorization: Bearer <user access token>` and `X-API-Key: <app key>`.
4. The response holds the user, their **role in that application** (the default role is assigned automatically on first use), and the other applications they can access.
5. `seed/assign-roles` can bulk-assign app roles from Microsoft **job titles** (for example *Director* → `SUPER_ADMIN`, *Architect* → `TECHNICAL_MANAGER`). See `utils/role_setup.py`.

Some user endpoints accept **either** a JWT or an API key (`get_user_or_api_key`), so external apps can read the employee directory.

---

## Data model

```
                    ┌──────────────┐
                    │   practices  │◀──── practice_head_id ────┐
                    └──────┬───────┘                           │
                practice_id│                                   │
┌──────────────┐    ┌──────▼───────┐    ┌───────────────┐      │
│ user_sessions│───▶│    users     │◀───│  invitations  │      │
└──────────────┘    └──────┬───────┘    └───────────────┘      │
                           │ (managers, members, audit cols) ──┘
        ┌──────────────────┼─────────────────────────┐
        │                  │                         │
┌───────▼────────┐  ┌──────▼─────────┐     ┌─────────▼────────────┐
│ project_members│─▶│    projects    │◀─── │ project_practices    │──▶ practices
│ (allocation,   │  │ client_id ─────┼──▶ clients                 │
│  substitute)   │  │ delivery/pm/tm │     └──────────────────────┘
└───────┬────────┘  └──────┬─────────┘
        │                  │
        └──▶ project_member_history (joined/left/role_changed/allocation_changed)

applications ──▶ application_roles ──▶ user_application_roles ◀── users
oauth_states (PKCE/state store for OAuth)
```

| Table | Purpose |
|---|---|
| `users` | Employee profile (synced from Microsoft), `user_role`, practice, login stats |
| `user_sessions` | One row per login session (hashed refresh token, device, status) |
| `oauth_states` | OAuth state and PKCE verifier store |
| `practices` | Business units with code, colour and head |
| `invitations` | Email invitations with role, practice, token, status and expiry |
| `clients` | Customers |
| `projects` | Project master data (code, client, managers, status, priority, billing type, dates) |
| `project_practices` | Many-to-many link between projects and practices (`is_primary`) |
| `project_members` | Who is on a project, with role, allocation type and dates |
| `project_member_history` | Immutable audit trail of membership changes |
| `applications`, `application_roles`, `user_application_roles` | SSO hub: apps, their roles and user assignments |

**Project codes** are generated as `{PROJECT_CODE_PREFIX}-{PRACTICE_CODE}-{NNN}`, for example `NWT-ENG-001`.

---

## API overview

All routes are prefixed with `/api/v1`. Interactive docs are at `/docs` (Swagger) and `/redoc`. Health check: `GET /health`.

| Router | Main endpoints |
|---|---|
| `/auth` | `GET /login`, `GET /callback`, `POST /refresh`, `POST /logout`, `POST /logout-all`, `GET /me`, `GET /sessions`, `DELETE /sessions/{id}`, `POST /verify` |
| `/users` | list, paginated, `me`, `unassigned`, get, update, `PUT /{id}/role`, `PUT /{id}/status`, delete |
| `/organization` | `POST /sync` (import directory from Microsoft Graph), `GET /users` |
| `/practices` | CRUD, `PUT/DELETE /{id}/head` |
| `/invitations` | create, list, get, `resend`, `cancel`, `accept`, `verify/{token}` |
| `/clients` | CRUD, `paginated`, `dropdown` |
| `/projects` | CRUD, `dropdown` |
| `/projects/{id}/members` | add (bulk), list, `history`, get, update, remove |
| `/resource-tracking` | `GET` with filters for practice, allocation, project, status, search and pagination |
| `/applications` | CRUD, `dropdown`, `regenerate-key` |
| `/applications/{id}/roles` | CRUD (single or batch create), `dropdown` |
| `/applications/{id}/users` | assign, list, get, update, remove |
| `/seed` | `assign-roles`, `users-preview/{application_id}` |

---

## Configuration

Settings are read from environment variables or a `.env` file (`app/core/config.py`).

| Variable | Description |
|---|---|
| `ENVIRONMENT` | `PROD` enables auto-migrations on startup |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_SERVER`, `POSTGRES_DB`, `POSTGRES_PORT` | Database. `POSTGRES_SERVER` may be a Cloud SQL socket (`/cloudsql/...`) |
| `JWT_SECRET_KEY`, `JWT_ALGORITHM` | Token signing |
| `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS` | Token lifetimes (default 15 min / 90 days) |
| `MICROSOFT_TENANT_ID`, `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET`, `MICROSOFT_REDIRECT_URI` | Entra ID app registration |
| `SENDER_EMAIL` | Mailbox used to send notification emails through Graph |
| `FRONTEND_URL` | Used in email links |
| `CORS_ORIGINS` | JSON list or comma-separated origins |
| `COMPANY_NAME`, `APP_DISPLAY_NAME` | Branding used in emails |
| `PROJECT_CODE_PREFIX` | Prefix for generated project codes |
| `LOG_LEVEL`, `LOG_DIR`, `LOG_TO_FILE` | Logging |

The Entra ID app needs the delegated permissions `openid profile email User.Read`, and the application permissions `User.Read.All` (directory sync) and `Mail.Send` (notifications).

---

## Running locally

```bash
python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt

# create .env with the variables above, then:
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000/docs.

The initial migration enables the `uuid-ossp` extension, so the database user needs permission to create extensions.

### Migrations

```bash
alembic revision --autogenerate -m "describe change"
alembic upgrade head
```

### Docker / deployment

```bash
docker build -t project-management-api .
docker run -p 8000:8000 --env-file .env project-management-api
```

`.github/workflows/deploy.yml` builds the image on every push to `main`, pushes it to Google Container Registry and deploys it to **Cloud Run** (us-central1, 1–3 instances).
