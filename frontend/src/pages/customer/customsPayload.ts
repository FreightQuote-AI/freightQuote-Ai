const customsFields = ['cargo_description', 'country_of_origin', 'origin_country', 'destination_country', 'declared_hs_code'] as const;

export const buildCustomsUpdatePayload = (formValues: Record<string, FormDataEntryValue>): Record<string, string> => {
  return Object.fromEntries(customsFields.map((field) => [field, String(formValues[field] ?? '').trim()]));
};
