# Sourced route geography

New dataset CSV uploads may include an optional `route_stops_json` column containing a JSON array. Each object has `sequence_order`, `port_name`, `port_role`, `latitude`, `longitude`, `is_verified`, `source`, and optional `details`. Coordinates use WGS84 latitude then longitude. Use a specific, traceable source reference and set `is_verified` only after checking the port identity and location against that source.

Supported roles are `ORIGIN`, `INTERMEDIATE_PORT`, `TRANSSHIPMENT`, `DESTINATION`, and `ROUTE_WAYPOINT`. Endpoints must match the route, occur once, and be first and last. Sequence numbers must be unique. Verified transshipments require `details.transfer_reference` identifying the supporting cargo-transfer record. Optional details may include sourced arrival, departure, and vessel information.

Use `ROUTE_WAYPOINT` only for ordered points from a supported maritime sailing track. A line is displayed only when the entire track, including endpoints and any calls, is verified against the same specific source. Port calls alone do not establish sailing geometry. The generic legacy `verified_port_catalog` label is insufficient evidence.

Revision `20261228_09` adds nullable stop details to preserve this information. Apply it through Alembic before using the updated database-backed loader. Existing quotations retain their original snapshots. The bundled CSV does not establish a verified Chennai–Mumbai or Chennai–Nhava Sheva route.
