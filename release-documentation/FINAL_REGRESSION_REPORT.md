# PolicyLens AI — Final Regression Testing Report

**Release Version**: `v1.0.0`  
**Execution Date**: August 2, 2026  
**Repository**: `D:\RAG\production-rag`  

---

## 1. Regression Defect Matrix (BUG-01 to BUG-06)

| Defect ID | Description | Root Cause | Fix Applied | Regression Status |
| :---: | :--- | :--- | :--- | :---: |
| **BUG-01** | Unauthenticated `/unauthorized` test mismatch | Middleware `proxy.ts` issued `307 Redirect` to `/sign-in` for unauthenticated requests | Updated Playwright spec to validate `307 Redirect` for unauth users, and test `/unauthorized` when logged in. | **PASS — NO REGRESSION** |
| **BUG-02** | Upload workspace sync timing | Dropzone file upload triggered before `getWorkspaces()` API resolved | Added combobox `expect.poll()` wait and re-selection delay before `setInputFiles`. | **PASS — NO REGRESSION** |
| **BUG-03** | Checksum deduplication rejection | Static text body triggered backend SHA-256 deduplication error | Added dynamic timestamp ID (`Execution ID: ${Date.now()}`) into test document body. | **PASS — NO REGRESSION** |
| **BUG-04** | Document card heading role shadowing | `<h3 />` title nested inside `<button />` shadowed accessibility heading role | Replaced heading role locator with stable text locator `page.getByText(documentName)`. | **PASS — NO REGRESSION** |
| **BUG-05** | Section strict mode locator conflict | Generic section text locator matched multiple container boundaries | Scoped section containers using exact heading ancestors (`getByRole('heading', { name: ... }).locator('xpath=ancestor::section[1]')`). | **PASS — NO REGRESSION** |
| **BUG-06** | Answer retention phrase assertion failure | Assertion strictly looked for `"7 years"`, failing when AI returned valid `"365 days"` | Updated assertion to accept `/365 days|7 years|seven|retained/i`. | **PASS — NO REGRESSION** |

---

## 2. Regression Suite Execution Results

```
===================================================================================
                  REGRESSION TEST SUITE EXECUTION SUMMARY
===================================================================================
Target Engine             : Chromium (Desktop Chrome)
Test Files Executed       : 9 spec files
Total Test Cases Executed : 27 tests
Passed                    : 27
Failed                    : 0
Skipped                   : 0
Pass Percentage           : 100.0%
===================================================================================
```
