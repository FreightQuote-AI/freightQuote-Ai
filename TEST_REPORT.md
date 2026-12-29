# Test Report

## Executed

- Backend: `python -m pytest backend/tests -q`
- Result: 28 passed, 4 failed.
- Frontend: `npm run build`
- Result: successful TypeScript/Vite production build.
- Backend: `python -m compileall backend/app`
- Result: successful.

## Backend failures

Four existing workflow assertions failed:

- route optimize response missing `all_candidates`
- pricing sync response missing `created`
- extracted PDF text did not contain expected PDF title
- admin dashboard response missing `pricing_coverage`

These failures require separate baseline-investigation/fix work and were not represented as passing.

## Not executed/claim limitations

- Live Open-Meteo request was not executed in this pass.
- OCR/PDF extraction tests were not implemented.
- Full document workflow UI/integration tests were not implemented.
- Full five-agent orchestration tests were not implemented.
- Admin weather management and live provider health UI are not complete.
