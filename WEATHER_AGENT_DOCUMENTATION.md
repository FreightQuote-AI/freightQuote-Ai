# Weather Agent Documentation

## Provider

The backend uses Open-Meteo forecast and marine endpoints. API secrets are not required for these public endpoints.

## Data handling

- Current Open-Meteo current fields are normalized where returned.
- Forecast/marine fields are reported according to provider payload availability.
- Missing fields remain unavailable; the implementation does not invent marine measurements.
- Route dataset/active route has no verified coordinate or waypoint fields, so endpoint weather is not represented as an actual vessel-route assessment.

## Risk

Configurable settings:

- moderate/high wind thresholds
- moderate/high wave thresholds
- forecast freshness minutes

Thresholds are demonstration/configuration values and are not universal maritime safety thresholds. Critical vessel operations require authoritative nautical services and route/vessel-specific analysis.

## Endpoint

`GET /api/v1/weather/route?origin=...&destination=...`
