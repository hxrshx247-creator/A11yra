// v2 extension types. Keep in sync by hand with backend/app/review_models.py.
export type FlagKind = "equation" | "floating_content" | "possible_scan" | "complex_table";
export type FlagStatus = "flagged" | "acknowledged";

export interface ReviewFlag {
  id: string;
  kind: FlagKind;
  location: string;
  locator: Record<string, number | string>;
  evidence: string;
  why_it_matters: string;
  what_to_check: string;
  confidence: "high" | "medium" | "low";
  status: FlagStatus;
}

export interface ReviewFlagList { flags: ReviewFlag[] }

export interface Suggestion { value: string; source: string; label?: string | null }
export interface Hint { kind: "context" | "checklist"; text: string }
export interface FixHints { finding_id: string; suggestions: Suggestion[]; hints: Hint[] }
