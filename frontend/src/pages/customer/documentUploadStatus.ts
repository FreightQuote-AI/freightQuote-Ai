export type CustomerDocument = {
  id: string;
  document_type: string;
  original_filename: string;
  version_number: number;
  is_latest: boolean;
  is_submitted: boolean;
  processing_status: string;
  review_status: string;
};

export const documentStatusLabel = (document?: CustomerDocument): string => {
  if (!document) return 'Not uploaded';
  if (!document.is_submitted) return 'Draft uploaded';
  if (document.review_status === 'APPROVED') return 'Approved';
  if (document.review_status === 'NEEDS_CORRECTION') return 'Correction required';
  if (document.review_status === 'REJECTED') return 'Review failed';
  return 'Under admin review';
};
