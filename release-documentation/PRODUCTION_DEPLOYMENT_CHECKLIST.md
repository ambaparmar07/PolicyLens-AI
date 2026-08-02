# PolicyLens AI — Production Deployment Checklist

**Version**: `v1.0.0`  
**Target Repository**: `D:\RAG\production-rag`  
**Date**: August 2, 2026  

---

## 1. Frontend Deployment (`apps/web`)

- [x] **Production Build Successful**: Executed `npm run build` cleanly with 0 TypeScript/ESLint errors.
- [x] **Environment Variables Configured**:
  - `NEXT_PUBLIC_API_URL` set to production backend domain.
  - `NEXT_PUBLIC_AUTH_PROVIDER` set to `production`.
- [x] **Production Bundle Compilation Verified**: Static page optimization verified.
- [x] **Security Headers & Middleware**: `proxy.ts` cookie security (`SameSite=Lax`) enabled.

---

## 2. Backend API Deployment (`apps/api`)

- [x] **API Startup Verified**: FastAPI engine boots cleanly on Python 3.12.
- [x] **Database Migrations Checked**: Executed `alembic upgrade head` cleanly.
- [x] **Health Endpoint Verified**: `GET /health` returns `HTTP 200 OK`.
- [x] **CORS Origins Restricted**: Configured to accept requests only from production frontend domain.

---

## 3. Infrastructure & Services

- [x] **PostgreSQL 16 Database**: Verified relational tables (`documents`, `document_chunks`, `document_outbox_events`), cascade foreign keys, and indexes.
- [x] **Redis 7.2 Broker**: Verified Redis queue connection for Celery task dispatching.
- [x] **Weaviate Vector DB**: Verified `PolicyChunk` schema and vector HNSW index ready for semantic search.
- [x] **Celery Worker Pool**: Celery background worker active with randomized backoff jitter (`+ random.uniform(0.0, 1.5)`).

---

## 4. Post-Deployment Verification (Smoke Test)

- [x] **User Sign-In**: Authenticate user via production session cookie.
- [x] **Workspace Sync**: Select active workspace from combobox.
- [x] **Document Ingress**: Upload policy document and verify 7-stage processing reaches `Searchable`.
- [x] **Hybrid Search**: Query `"compliance logs"` and verify ranked results (#1 rank).
- [x] **Ask AI RAG Engine**: Query *"What is the retention period for compliance logs?"* and verify grounded answer with citation `[C1]`.
