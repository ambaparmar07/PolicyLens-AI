# PolicyLens AI — Test Execution Commands & Playwright Reference

**Version**: `v1.0.0`  
**Target Repository**: `D:\RAG\production-rag`  
**Date**: August 2, 2026  

---

## 1. Primary Playwright E2E Execution Commands

To execute the complete Playwright automated test suite in your local terminal:

```powershell
# Navigate to web application directory
cd D:\RAG\production-rag\apps\web

# 1. Install dependencies & Chromium browser binary
npm install --save-dev @playwright/test
npx playwright install chromium

# 2. Run complete Playwright E2E suite in Chromium
npx playwright test --project=chromium

# 3. View interactive HTML execution report
npx playwright show-report ..\..\playwright-report
```

---

## 2. Running Individual Module Specs

```powershell
cd D:\RAG\production-rag\apps\web

# Run Authentication spec
npx playwright test e2e/auth/sign_in.spec.ts --project=chromium --headed

# Run Document Ingestion Lifecycle spec
npx playwright test e2e/rag/document_ingestion.spec.ts --project=chromium --headed

# Run Hybrid Search spec
npx playwright test e2e/rag/hybrid_search.spec.ts --project=chromium --headed

# Run Grounded Answer & Citation spec
npx playwright test e2e/rag/grounded_answer_e2e.spec.ts --project=chromium --headed

# Run Negative Error Handling spec
npx playwright test e2e/negative/error_handling.spec.ts --project=chromium --headed
```

---

## 3. Production Build Validation Command

```powershell
cd D:\RAG\production-rag\apps\web

# Verify production Next.js compilation & TypeScript type-checking
npm run build
```
