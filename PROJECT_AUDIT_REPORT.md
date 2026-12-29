# FreightQuote AI - Project Audit Report

## 1. Existing architecture

- **Repository:** existing monorepo with `backend/`, `frontend/`, `docs/`, `scripts/`, and `alembic/` database migration tooling.
- **Backend:** Python/FastAPI, SQLAlchemy 2.x, PostgreSQL, Pydantic/Pydantic Settings, Alembic, Pandas, PyJWT, Argon2, ReportLab, and pytest.
- **Frontend:** React 18, TypeScript, Vite, React Router, Axios, Tailwind CSS, Leaflet, Recharts, Lucide, and Vitest.
- **Primary services:** route dataset/route agent, pricing agent, margin agent, shipment, quotation, currency, authentication, user/admin, dataset, and audit services.
- **Persistence:** PostgreSQL-oriented SQLAlchemy models and Alembic migrations. Startup also calls `create_all`, so migrations and automatic table creation may coexist.

## 2. Implemented functionality observed

- JWT authentication and Argon2 password handling.
- Customer/admin route guards and customer/admin portals.
- Shipment CRUD/list/detail workflows.
- Quotation generation, customer/admin views, accept/reject, and PDF support.
- Deterministic route dataset loading, validation, scoring/ranking, and route API endpoints.
- Pricing and margin calculations and admin/dataset management surfaces.
- Currency preference and reverse-geocoding/currency resolution integration.
- Dataset activation/versioning and audit-log surfaces.
- Leaflet-based maritime route UI components.
- Backend and frontend test suites.

## 3. Partially implemented or uncertain functionality

- **Map data:** the route dataset stores origin/destination names and route metrics, but no coordinates or waypoints are present in the initial route CSV. The UI cannot derive a verified vessel route from straight-line assumptions.
- **LLM/custom agent:** no dedicated conversational agent/orchestration implementation was identified in the inspected application structure.
- **Document intelligence:** no complete shipping-document upload, extraction, comparison, review, or approval workflow was identified.
- **Weather:** no weather/marine integration or weather models/endpoints were identified.
- **AI monitoring/admin:** no dedicated agent monitoring or document verification center was identified.
- **External API reliability:** no repository-wide weather/document-specific retry, timeout, or health-monitoring implementation can be assumed.
- **Migrations:** startup `create_all` may mask migration drift; Alembic history and runtime schema should be compared explicitly.

## 4. Missing functionality

- Weather report/assessment/alert persistence and APIs.
- Configurable weather risk rules and data-freshness monitoring.
- Customer weather/route map and forecast views.
- Admin weather configuration/health/monitoring views.
- Custom AI assistant orchestration and authorized tool execution.
- Document upload/storage/workflow, text/OCR extraction, Pydantic schemas, and verification engine.
- Document review, admin approval/rejection, audit history, and customer/admin RBAC boundaries.
- Five-agent coordinated orchestration.
- Complete final implementation/API/database/testing reports (to be produced as work progresses).

## 5. Existing reusable services

- Route dataset loader/agent and route API.
- Pricing/margin agents and pricing service.
- Quotation/shipment/currency/auth/audit/admin/dataset services.
- Existing SQLAlchemy and Pydantic patterns.
- Existing JWT dependencies and customer/admin authorization.
- Existing React layouts, navigation, API client, and route page components.

These should be reused. New agents should call or wrap existing services rather than duplicate formulas or route/pricing logic.

## 6. Database changes required (initial assessment)

Create migrations only after schema verification. Likely additions:

- Weather reports/assessments/alerts and associated risk configuration/audit state.
- AI conversations/messages and tool-execution metadata.
- Shipping documents/extractions/checks/reviews/history.
- Foreign keys to users and shipments/quotations.
- Ownership, status, timestamps, and indexes on frequent lookup columns.

No new schema should be introduced by startup-only `create_all` without Alembic representation.

## 7. Security risks to address

- Verify CORS configuration: wildcard origins plus credentials is unsafe depending on deployment/browser behavior.
- Verify default/committed JWT and database credentials are not used in production.
- Document uploads require allowlisting, size limits, safe storage, malware-safe processing, and ownership checks.
- OCR/document text must be treated as untrusted content and never as instructions.
- LLM tool execution must require allowlists and authorization; user-supplied text must be isolated from system instructions.
- Weather/API keys must remain backend-only.
- Final shipping-document approval must require authorized admin action; LLM output cannot be an approval authority.
- OpenAPI/stack-trace and storage behavior should be reviewed for production.

## 8. Integration dependencies

- Existing PostgreSQL database.
- Open-Meteo or another backend weather/marine provider (provider capabilities vary; unavailable fields must remain unavailable).
- Optional OCR (`tesseract`) and PDF/image extraction libraries.
- Existing configured LLM provider if available; no provider was identified in the audited backend structure, so an optional provider integration should preserve deterministic fallback behavior.
- Existing Leaflet and frontend API infrastructure.

## Technology versions observed

- Backend declarations are lower-bounded rather than fully locked in `requirements.txt`; representative: FastAPI >=0.115, SQLAlchemy >=2.0.30, Pydantic >=2.8, Uvicorn >=0.30, Pandas >=2.2.
- Frontend package manifest: React 18.3.1, React Router 6.28.1, Vite 6.0.5, TypeScript 5.7.2, Leaflet 1.9.4, Tailwind 3.4.17, Vitest 5.1.2.
- README documents Python 3.13 tested and PostgreSQL 16.

## Initial implementation plan

1. **Baseline verification:** run targeted backend/frontend tests and inspect migration/model drift.
2. **Weather foundation:** add backend settings, provider client, Pydantic schemas, risk engine, and versioned weather APIs for route/origin/destination queries.
3. **Weather routes:** integrate route name/identifier inputs; if no verified coordinates/waypoints exist, return explicit coordinate-availability limitations and avoid presenting straight lines as vessel routes.
4. **Weather UI:** add customer/admin navigation and focused pages after backend contracts stabilize.
5. **Document foundation:** add upload/metadata/extraction/verification models and migrations, secure storage, PDFs/images, OCR fallback if dependencies are available.
6. **Document workflows:** add customer/admin APIs and ownership/RBAC review.
7. **Custom agent:** add intent classification and controlled tool registry using existing route/pricing/margin/shipment/quotation/weather services.
8. **Frontend:** add assistant, document, and weather experiences only after endpoint contracts exist.
9. **Verification:** run targeted tests/build and distinguish passing tests from not-yet-executed or unavailable checks.

## Known repository constraints

- The initial route dataset has no coordinate/waypoint fields.
- No external API keys or credentials should be inferred or invented.
- The R001 established cost/selling/margin values and existing pricing/margin formulas must remain unchanged.
- Full end-to-end document OCR and an external LLM cannot be claimed without installed/configured dependencies and live tests.
