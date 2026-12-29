# Database Changes

## Added

Alembic migration `20261228_01_shipment_documents.py` adds `shipment_documents`.

Columns include:

- customer and optional shipment foreign keys
- document type and stored/original filenames
- content type and size
- processing and review status
- extracted fields and verification result JSON
- admin comments and timestamps

Indexes:

- customer
- shipment
- customer/review status

## Existing schema

Existing users, shipment requests, quotations, datasets, pricing, margin, and audit tables are reused. No existing pricing or margin formulas/schema were changed.

## Operational note

The application has startup `create_all` behavior in addition to Alembic migrations. Migration/runtime schema drift should be checked before production deployment.
