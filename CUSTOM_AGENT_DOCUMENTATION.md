# Custom Agent Documentation

## Scope

The staged custom agent is a controlled, deterministic assistant. It classifies shipment, quotation, weather, and general intents and uses only authorized backend reads for shipment and quotation requests.

## Safety

- Customer authorization is enforced by existing JWT dependencies.
- Shipment and quotation reads are filtered by customer ownership.
- Uploaded or chat text is not treated as instructions for tool execution.
- The agent does not recalculate or override pricing/margin outputs.
- The weather assistant requires explicit route ports and should not invent route or weather data.

## Limitations

No existing configured LLM provider/tool registry was identified, so no external LLM dependency or paid provider was introduced. Full route/pricing/margin orchestration, natural-language LLM synthesis, and document-aware conversation remain planned.
