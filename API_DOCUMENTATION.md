# API Documentation (Staged Additions)

Base prefix: `/api/v1`

## Weather

### `GET /weather/route`

Authenticated route endpoint/weather report.

Query parameters:

- `origin` (string)
- `destination` (string)

Returns endpoint weather, unavailable fields, risk assessment, and route/coordinate limitations.

Provider failures return HTTP 502. This endpoint does not claim verified vessel-route segment coverage.

## Documents

### `POST /documents/upload`

Authenticated customer multipart upload.

Fields:

- `file`
- `document_type`
- optional `shipment_id`

Allowlisted MIME types: PDF, PNG, JPEG, plain text. PDF/image OCR is not yet implemented. Maximum size is configurable.

### `GET /documents/mine`

Authenticated customer document history; records are filtered to the authenticated customer's ownership.

### `GET /documents/admin`

Admin-only document list.

### `POST /documents/{document_id}/review`

Admin-only review. Query parameters:

- `review_status`: `APPROVED`, `REJECTED`, or `NEEDS_CORRECTION`
- optional `comments`

LLM output is not an approval authority.

## Custom AI

### `POST /ai/chat`

Authenticated controlled assistant. It performs deterministic intent classification and authorized reads for shipment and quotation requests. It does not fabricate records or independently recalculate trusted pricing/margin outputs.
