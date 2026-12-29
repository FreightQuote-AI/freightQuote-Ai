import React, { useState } from 'react';
import { CheckCircle2, FileUp, Eye, LockKeyhole } from 'lucide-react';
import { documentStatusLabel, type CustomerDocument } from './documentUploadStatus';

type Props = {
  documentType: string;
  description: string;
  required: boolean;
  currentDocument?: CustomerDocument;
  draftDocument?: CustomerDocument;
  uploadProgress?: number;
  disabled?: boolean;
  onUpload: (file: File, documentType: string, replaceDocumentId?: string) => Promise<void>;
  onPreview?: (document: CustomerDocument) => void;
};

const accept = '.pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png';
const maxBytes = 10 * 1024 * 1024;

export const DocumentUploadCard: React.FC<Props> = ({ documentType, description, required, currentDocument, draftDocument, uploadProgress, disabled = false, onUpload, onPreview }) => {
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState('');
  const [uploading, setUploading] = useState(false);
  const approved = currentDocument?.review_status === 'APPROVED';

  const submit = async () => {
    if (!file || uploading || disabled) return;
    setError('');
    if (file.size > maxBytes) { setError('Choose a file smaller than 10 MB.'); return; }
    const validMime = ['application/pdf', 'image/jpeg', 'image/png'].includes(file.type);
    const validExtension = /\.(pdf|jpe?g|png)$/i.test(file.name);
    if (!validMime || !validExtension) { setError('Choose a PDF, JPG, JPEG or PNG file.'); return; }
    setUploading(true);
    try {
      await onUpload(file, documentType, currentDocument?.id);
      setFile(null);
    } catch (uploadError) {
      setError(uploadError instanceof Error ? uploadError.message : 'The document could not be uploaded. Try again.');
    } finally {
      setUploading(false);
    }
  };

  return <article className={`rounded-xl border bg-white p-4 ${required ? 'border-amber-300' : 'border-stonegrey-300'}`}>
    <div className="flex items-start justify-between gap-3"><div><h3 className="font-semibold text-harbor-900">{documentType}</h3><p className="mt-1 text-xs leading-5 text-harbor-600">{description}</p></div><span className={`shrink-0 rounded-full px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide ${required ? 'bg-amber-50 text-amber-900' : 'bg-paper-50 text-harbor-600'}`}>{required ? 'Required' : 'Optional'}</span></div>
    <div className="mt-3 rounded-lg bg-paper-50 px-3 py-2 text-xs">
      <div className="flex items-center justify-between gap-2"><span className="font-semibold text-harbor-800">{documentStatusLabel(currentDocument)}</span>{currentDocument && <span className="text-harbor-500">Version {currentDocument.version_number}</span>}</div>
      {currentDocument && <p className="mt-1 break-all text-harbor-600">{currentDocument.original_filename}</p>}
      {draftDocument && <p className="mt-2 border-t border-stonegrey-200 pt-2 text-harbor-800"><b>Replacement draft · Version {draftDocument.version_number}</b><span className="mt-0.5 block break-all">{draftDocument.original_filename}</span></p>}
      {currentDocument?.processing_status === 'UNAVAILABLE' && <p role="status" className="mt-2 rounded border border-amber-200 bg-amber-50 px-2 py-1.5 text-amber-900">Text extraction unavailable. This does not change the administrator review status.</p>}
    </div>
    {approved && <p className="mt-3 flex items-center gap-1.5 text-xs text-seagreen-700"><LockKeyhole className="h-3.5 w-3.5" />The approved version stays current until a replacement is submitted.</p>}
    <>
      <label className="mt-3 flex cursor-pointer items-center gap-2 rounded-lg border border-dashed border-harbor-400 px-3 py-2.5 text-xs font-medium text-harbor-700 hover:bg-paper-50"><FileUp className="h-4 w-4 shrink-0" /><span className="min-w-0 truncate">{file?.name || `Choose ${documentType} file`}</span><input type="file" accept={accept} className="sr-only" disabled={disabled || uploading} aria-label={`Choose ${documentType} file`} onChange={(event) => { setFile(event.target.files?.[0] || null); setError(''); }} /></label>
      {error && <p role="alert" className="mt-2 text-xs text-rose-700">{error}</p>}
      {uploading && typeof uploadProgress === 'number' && uploadProgress > 0 && <progress className="mt-2 w-full" max={100} value={uploadProgress} aria-label={`${documentType} upload progress`} />}
      <button type="button" onClick={() => void submit()} disabled={!file || disabled || uploading} className="mt-3 inline-flex w-full items-center justify-center gap-2 rounded-lg bg-harbor-900 px-3 py-2 text-xs font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50">{uploading ? 'Uploading…' : draftDocument ? 'Replace draft' : currentDocument ? 'Upload replacement' : 'Upload document'}</button>
    </>
    {currentDocument && onPreview && <button type="button" onClick={() => onPreview(currentDocument)} className="mt-2 inline-flex items-center gap-1.5 text-xs font-semibold text-harbor-700 underline-offset-2 hover:underline"><Eye className="h-3.5 w-3.5" />Preview current document</button>}
    {draftDocument && onPreview && <button type="button" onClick={() => onPreview(draftDocument)} className="ml-3 mt-2 inline-flex items-center gap-1.5 text-xs font-semibold text-harbor-700 underline-offset-2 hover:underline"><Eye className="h-3.5 w-3.5" />Preview replacement draft</button>}
    {currentDocument?.review_status === 'APPROVED' && <p className="mt-2 flex items-center gap-1 text-[11px] text-seagreen-700"><CheckCircle2 className="h-3.5 w-3.5" />Approval remains recorded in document history.</p>}
  </article>;
};
