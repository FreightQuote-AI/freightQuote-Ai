import { describe, expect, it } from 'vitest';
import { buildCustomsUpdatePayload } from '../src/pages/customer/customsPayload';

describe('canonical Customs shipment fields', () => {
  it('persists destination_country under the same field name used by verification', () => {
    const payload = buildCustomsUpdatePayload({
      destination_country: ' Netherlands ',
      country_of_origin: ' India ',
      cargo_description: 'Cotton fabric',
    });
    expect(payload.destination_country).toBe('Netherlands');
    expect(payload.country_of_origin).toBe('India');
    expect(payload).toHaveProperty('destination_country');
  });
});
