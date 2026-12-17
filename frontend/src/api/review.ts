// v2 extension API calls. Reuses the shared request helper so sign-in and CSRF work the same way.
import { productRequest } from "./client";
import type { FixHints, ReviewFlag, ReviewFlagList } from "../types/contract-extension";

const base = (documentId: string) => `/api/documents/${encodeURIComponent(documentId)}/review-flags`;

export function getReviewFlags(documentId: string): Promise<ReviewFlagList> {
  return productRequest(base(documentId));
}

export function setFlagReviewed(documentId: string, flagId: string, reviewed: boolean): Promise<ReviewFlag> {
  return productRequest(`${base(documentId)}/${encodeURIComponent(flagId)}/acknowledge`, reviewed ? "POST" : "DELETE");
}

export function getFixHints(documentId: string, findingId: string): Promise<FixHints> {
  return productRequest(`/api/documents/${encodeURIComponent(documentId)}/findings/${encodeURIComponent(findingId)}/hints`);
}
