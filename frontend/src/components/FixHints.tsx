import { useEffect, useState } from "react";
import { getFixHints } from "../api/review";
import type { Finding } from "../types/contract";
import type { FixHints as Hints, Suggestion } from "../types/contract-extension";
import { Button } from "./Button";
import "../styles/review.css";

// Fields rendered by FixForm. Suggestions are copied in only when the teacher asks.
const FIELD_IDS = ["repair-input", "repair-alt", "heading-level"];

function copyIntoForm(value: string): string | undefined {
  const informative = document.querySelector<HTMLInputElement>('input[name="picture-purpose"]');
  const alt = document.getElementById("repair-alt") as HTMLTextAreaElement | null;
  if (alt?.disabled && informative) informative.click();
  for (const id of FIELD_IDS) {
    const field = document.getElementById(id) as HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement | null;
    if (!field) continue;
    const prototype = Object.getPrototypeOf(field) as object;
    Object.getOwnPropertyDescriptor(prototype, "value")?.set?.call(field, value);
    field.dispatchEvent(new Event("input", { bubbles: true }));
    field.dispatchEvent(new Event("change", { bubbles: true }));
    field.focus();
    return document.querySelector(`label[for="${id}"]`)?.textContent?.replace(" (required)", "") ?? "the form";
  }
  return undefined;
}

// "Suggested fix": deterministic suggestions and nearby context. The teacher can use one or write their own.
export function FixHints({ documentId, finding }: { documentId: string; finding: Finding }) {
  const [hints, setHints] = useState<Hints>();
  const [failed, setFailed] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    let current = true;
    getFixHints(documentId, finding.id).then((result) => { if (current) setHints(result); })
      .catch(() => { if (current) setFailed(true); });
    return () => { current = false; };
  }, [documentId, finding.id]);

  if (failed) return null;

  function use(suggestion: Suggestion) {
    const field = copyIntoForm(suggestion.value);
    setMessage(field ? `Copied into ${field}. Edit it if needed, then choose Apply fix.` : "The form could not be found.");
  }

  const context = hints?.hints.filter((hint) => hint.kind === "context") ?? [];
  const checklist = hints?.hints.filter((hint) => hint.kind === "checklist") ?? [];

  return (
    <section className="fix-hints" aria-labelledby="fix-hints-heading">
      <h2 id="fix-hints-heading">Suggested fix</h2>
      <p className="fix-hints-intro">
        Use a suggestion as a starting point, or write your own in the form. Nothing changes until you choose Apply fix.
      </p>
      {!hints && <p role="status">Loading suggestions…</p>}
      {hints && (hints.suggestions.length ? (
        <ul className="fix-suggestions" role="list">
          {hints.suggestions.map((suggestion, index) => (
            <li key={suggestion.value}>
              <p className="fix-suggestion-value">{suggestion.label ?? `“${suggestion.value}”`}</p>
              <p className="fix-suggestion-source">{index === 0 ? "Best match. " : ""}From {suggestion.source}.</p>
              <Button variant="secondary" onClick={() => use(suggestion)}>
                Use this suggestion<span className="visually-hidden">: {suggestion.label ?? suggestion.value}</span>
              </Button>
            </li>
          ))}
        </ul>
      ) : <p>There is nothing to type for this fix. Check the details below, then confirm in the form.</p>)}
      {(context.length > 0 || checklist.length > 0) && <details className="fix-hints-more">
        <summary>Nearby text and writing tips</summary>
        {context.length > 0 && <>
          <h3>What A11yra found nearby</h3>
          <ul className="fix-hints-list">{context.map((hint) => <li key={hint.text}>{hint.text}</li>)}</ul>
        </>}
        {checklist.length > 0 && <>
          <h3>Tips</h3>
          <ul className="fix-hints-list">{checklist.map((hint) => <li key={hint.text}>{hint.text}</li>)}</ul>
        </>}
      </details>}
      <p className={message ? "fix-hints-message" : "visually-hidden"} role="status">{message}</p>
    </section>
  );
}
