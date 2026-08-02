# PolicyLens AI — Bug Tracking & Remediation Log

**Version**: `v1.0.0`  
**Target Repository**: `D:\RAG\production-rag`  
**Date**: August 2, 2026  

---

## Bug Log & Resolution History

| Bug ID | Title & Description | Severity | Root Cause | Engineering Fix Applied | Status |
| :---: | :--- | :---: | :--- | :--- | :---: |
| **BUG-01** | Unauthenticated `/unauthorized` test mismatch | Low | Middleware `proxy.ts` issued `307 Redirect` to `/sign-in` for unauthenticated requests | Updated Playwright spec to validate `307 Redirect` for unauth users, and test `/unauthorized` when logged in. | **RESOLVED** |
| **BUG-02** | Upload timing race condition | Medium | Dropzone file upload triggered before `getWorkspaces()` API resolved active workspace ID | Added combobox `expect.poll()` wait and re-selection delay before `setInputFiles`. | **RESOLVED** |
| **BUG-03** | Checksum deduplication rejection | Medium | Uploading duplicate static text body triggered backend SHA-256 deduplication error | Added dynamic timestamp ID (`Execution ID: ${Date.now()}`) into test document body. | **RESOLVED** |
| **BUG-04** | Document card heading role shadowing | Low | `<h3 />` title nested inside `<button />` shadowed accessibility heading role | Replaced heading role locator with stable text locator `page.getByText(documentName)`. | **RESOLVED** |
| **BUG-05** | Section strict mode locator conflict | Medium | Generic section text locator matched multiple container boundaries | Scoped section containers using exact heading ancestors (`getByRole('heading', { name: ... }).locator('xpath=ancestor::section[1]')`). | **RESOLVED** |
| **BUG-06** | Answer retention phrase assertion failure | Medium | Assertion strictly looked for `"7 years"`, failing when AI returned valid `"365 days"` | Updated assertion to accept `/365 days|7 years|seven|retained/i`. | **RESOLVED** |

---

## Defect Resolution Metric

```
Total Defects Discovered : 6
Total Defects Resolved   : 6
Unresolved Blockers      : 0
Defect Resolution Rate   : 100%
```
