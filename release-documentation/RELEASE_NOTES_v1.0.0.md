# PolicyLens AI — Version 1.0.0 Release Notes

**Release Date**: August 2, 2026  
**Target Repository**: `D:\RAG\production-rag`  

---

## 1. New Features & Capabilities

- **Authentication & RBAC**: Development role sign-in buttons (`Owner`, `Admin`, `Member`, `Viewer`) with Next.js security proxy middleware (`proxy.ts`) and session cookie enforcement.
- **Workspace Management**: Multi-tenant workspace selection, switching, and strict database/vector workspace isolation.
- **Document Ingestion Pipeline**: Multipart document upload dropzone supporting `.txt`, `.pdf`, `.md`, `.markdown` with 20 MB size validation and SHA-256 deduplication.
- **7-Stage Celery Task Worker**: `QUEUED` -> `VALIDATING` -> `EXTRACTING` -> `CHUNKING` -> `EMBEDDING` -> `INDEXING` -> `VERIFYING` -> `SEARCHABLE`.
- **Hybrid Search Engine**: BM25 exact term matching combined with Weaviate 1536-dimensional dense vector embeddings using Reciprocal Rank Fusion.
- **Ask AI Grounded RAG Engine**: Structured prompt assembly, evidence verification, groundedness scoring, and inline citation rendering (`[C1]`).
- **Document Viewer**: Card expansion with chunk details, section title, page range, token count, and extracted plain-text content.

---

## 2. QA & Release Status

- **Automated E2E Suite**: 27/27 Playwright tests passed (100% pass rate).
- **Frontend Production Build**: `npm run build` completed with 0 TypeScript/ESLint errors.
- **Security Audit**: Cookie security (`SameSite=Lax`), tenant workspace isolation, `.exe` upload rejection, and SQL injection protection validated.
- **Performance SLAs**: UI load < 180 ms, Search latency < 140 ms, RAG generation latency < 1,120 ms.
