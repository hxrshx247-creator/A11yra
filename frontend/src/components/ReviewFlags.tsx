import { useEffect, useState } from "react";
import { getReviewFlags, setFlagReviewed } from "../api/review";
import type { ReviewFlag } from "../types/contract-extension";
import { useListFocus } from "../hooks/useListFocus";
import { Button } from "./Button";
import { Icon } from "./Icon";
import { StatusBadge } from "./StatusBadge";
import "../styles/review.css";

// Equation, floating item and table locations already name the kind.
function title(flag: ReviewFlag) {
  return flag.kind === "possible_scan" ? `Possible scanned pages: ${flag.location}` : flag.location;
}

function countText(flags: ReviewFlag[]) {
  const reviewed = flags.filter((flag) => flag.status === "acknowledged").length;
  const total = `${flags.length} ${flags.length === 1 ? "item needs" : "items need"} your judgement`;
  return reviewed ? `${total}. ${reviewed} reviewed by you.` : `${total}.`;
}

// "Needs your judgement": content A11yra cannot safely fix. Separate from the six checks and audit progress.
export function ReviewFlags({ documentId, canEdit }: { documentId: string; canEdit: boolean }) {
  const [flags, setFlags] = useState<ReviewFlag[]>();
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState<string>();
  const { itemProps } = useListFocus(flags?.length ?? 0);

  useEffect(() => {
    let current = true;
    getReviewFlags(documentId).then((result) => { if (current) setFlags(result.flags); })
      .catch((reason) => { if (current) setError(reason instanceof Error ? reason.message : "Review flags could not be loaded."); });
    return () => { current = false; };
  }, [documentId]);

  async function toggle(flag: ReviewFlag) {
    const reviewed = flag.status !== "acknowledged";
    setBusy(flag.id);
    setMessage("");
    try {
      const updated = await setFlagReviewed(documentId, flag.id, reviewed);
      setFlags((items) => items?.map((item) => item.id === updated.id ? updated : item));
      setMessage(reviewed ? `${flag.location} marked as reviewed by you.` : `${flag.location} needs your judgement again.`);
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : "Your review could not be saved. Try again.");
    } finally {
      setBusy(undefined);
    }
  }

  return (
    <section className="review-flags" aria-labelledby="review-flags-heading">
      <h2 id="review-flags-heading">Needs your judgement</h2>
      <p className="review-flags-intro">
        A11yra can't safely fix these items, so it points them out for you to check. They don't change audit progress.
      </p>
      {error && <p className="form-error" role="alert"><Icon name="error" /> {error}</p>}
      {!flags && !error && <p role="status">Loading items that need your judgement…</p>}
      {flags && flags.length === 0 && <div className="empty-findings">
        <p>No risky content detected. A11yra only looks for four kinds; it can't see everything.</p>
      </div>}
      {flags && flags.length > 0 && <>
        <p className="review-flags-count">{countText(flags)}</p>
        <p className="review-flags-hint">Use the up and down arrow keys to move between items.</p>
        <ul className="findings-list" role="list" aria-labelledby="review-flags-heading">
          {flags.map((flag, index) => {
            const reviewed = flag.status === "acknowledged";
            return (
              <li key={flag.id}>
                <article className="finding-card review-flag" aria-labelledby={`flag-${flag.id}`} {...itemProps(index)}>
                  <h3 id={`flag-${flag.id}`}>{title(flag)}</h3>
                  <div className="finding-badges">
                    {reviewed
                      ? <span className="badge"><Icon name="info" /><span>Reviewed by you</span></span>
                      : <StatusBadge status="needs_review" />}
                    <span className="confidence">{flag.confidence[0].toUpperCase()}{flag.confidence.slice(1)} confidence</span>
                  </div>
                  <dl>
                    <dt>What we found</dt>
                    <dd>{flag.evidence}</dd>
                    <dt>Why it matters</dt>
                    <dd>{flag.why_it_matters}</dd>
                    <dt>What to check</dt>
                    <dd>{flag.what_to_check}</dd>
                  </dl>
                  {canEdit && <Button className="finding-action" variant="secondary" disabled={busy === flag.id}
                    onClick={() => toggle(flag)}>
                    {reviewed ? "Undo review" : "I've reviewed this"}
                    <span className="visually-hidden"> for {flag.location}</span>
                  </Button>}
                </article>
              </li>
            );
          })}
        </ul>
      </>}
      <p className={message ? "review-flags-message" : "visually-hidden"} role="status">{message}</p>
    </section>
  );
}
