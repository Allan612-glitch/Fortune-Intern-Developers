export const MAX_DOCUMENT_BYTES = 4 * 1024 * 1024;

export function documentSizeError(file: { size: number }, label = "Documents") {
  return file.size > MAX_DOCUMENT_BYTES ? `${label} must be 4 MB or smaller.` : "";
}
