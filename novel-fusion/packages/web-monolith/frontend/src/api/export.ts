import { api } from "./client";

// Task 2.1 — chapter export API.
//
// ``POST /projects/{projectId}/export`` returns a binary file body
// (application/epub+zip, text/plain or text/markdown).  Axios defaults
// ``responseType`` to JSON, so callers MUST accept the Blob here — we
// use ``Blob`` rather than ``ArrayBuffer`` so the consumer can pipe it
// straight to ``URL.createObjectURL`` for a browser download.

export type ExportFormat = "epub" | "txt" | "md";

export interface ExportInput {
  format: ExportFormat;
  /** Chapter IDs to include (in book order). Empty = all chapters. */
  chapters: string[];
  /** Book title; defaults to project name on the server. */
  title: string;
  /** Author name; required for EPUB metadata. */
  author: string;
}

export async function exportProject(
  projectId: string,
  input: ExportInput,
): Promise<Blob> {
  // Build URL by hand so axios doesn't JSON-encode the path segment.
  const url = `/projects/${encodeURIComponent(projectId)}/export`;
  const response = await api.post(url, input, { responseType: "blob" });
  return response.data as Blob;
}

/**
 * Trigger a browser download for the given blob.  Uses a temporary
 * anchor element + ``URL.createObjectURL`` and revokes the object URL
 * after the click so the browser doesn't leak memory.
 */
export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  // Some browsers require the anchor to be in the DOM before .click()
  // fires a real download event.
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

/**
 * Derive a download filename from the server's ``Content-Disposition``
 * header.  Falls back to ``"export.{ext}"`` when the header is absent
 * or malformed (e.g. CORS-stripped preflight).
 */
export function filenameFromResponse(
  response: { headers: Record<string, string> | { [k: string]: string } },
  fallbackBase: string,
  format: ExportFormat,
): string {
  const headerVal =
    (response.headers as Record<string, string>)["content-disposition"] ||
    (response.headers as Record<string, string>)["Content-Disposition"] ||
    "";
  const match = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(headerVal);
  if (match && match[1]) {
    return decodeURIComponent(match[1]);
  }
  const ext = format === "epub" ? "epub" : format === "txt" ? "txt" : "md";
  return `${fallbackBase || "export"}.${ext}`;
}