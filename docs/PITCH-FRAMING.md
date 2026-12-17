# A11yra: scope and pitch framing

**Fix at the source, verify before sharing, with a human in the loop.**

A11yra helps teachers find and repair accessibility barriers in Word documents before those documents reach learners. This page explains what A11yra does today, how that maps to the hackathon brief, what it does not do yet, and what comes next.

## The problem

Teaching material is often shared in formats that screen reader users cannot read. A 2021 study by the Vidhi Centre for Legal Policy sampled e-textbook chapters on the DIKSHA platform. It found that **90.5% of the 21 Tamil Nadu SCERT chapters sampled were totally inaccessible** to screen reader users ([Vidhi Centre for Legal Policy, March 2021](https://vidhilegalpolicy.in/research/how-accessible-is-education-for-students-with-visual-disabilities/)).

> Check this figure against the full report before publishing it on slides or a submission form. The number above was taken from the report's summary page.

Most PDFs and e-textbooks are exported from a source file such as a Word document. Fixing the source is the cheapest place to fix accessibility: every format exported from it afterwards inherits the repair. That is why A11yra starts with `.docx`. PDF and scan intake are on the roadmap.

## A three-stage pipeline

A11yra is one deterministic pipeline with three stages. It does not use AI, and it makes no network calls beyond the app talking to its own server.

| Stage | What A11yra does today |
| --- | --- |
| **Analyse** | Runs six checks: title, language, headings, image descriptions, table headers and link text. Shows a Word layout preview and an approximate screen reader preview. |
| **Remediate** | Applies repairs only after the teacher approves them: document title, default language, image description or decorative marking, link text, table header row and heading level. |
| **Verify** | A re-audit checks every repair against the saved document. Only a re-audit can mark a finding "Verified fixed". Unverified repairs are never reported as fixed, and downloads wait until repairs are verified. |

The bundled Stacks and Queues lecture goes from **2 of 6 checks passed** to **6 of 6** after four verified repairs ([recorded results](evidence/live-results.json)).

## How this maps to the brief

The brief describes three "agents". A11yra covers all three jobs as stages of one pipeline rather than as separate AI agents, so every result can be traced and repeated.

| Brief | A11yra |
| --- | --- |
| Analysis agent | Six-check audit, layout preview, screen reader preview, and review flags for content A11yra cannot safely fix (in development, see roadmap) |
| Remediation agent | Teacher-approved repairs, plus context hints that help teachers write image descriptions and link text (in development) |
| Quality assurance agent | Re-audit with "Verified fixed", "Still open", "New" and "Needs review" lists, with progress shown before and after |

The teacher stays in charge at every stage. A11yra suggests and checks. It does not decide what an image means.

## Learner output

Verified documents can be shared as a repaired Word file, a single offline HTML file, an offline HTML ZIP, or a published learner link that can expire or be revoked. The learner reader has a table of contents, adjustable text size (100% to 200%), line spacing, themes, presets, a reading ruler, and read-along using a local voice. It works with the network off.

## What A11yra does not do yet

These limits are stated plainly in the app and the README.

- **Scanned pages and images of text.** A11yra cannot read text inside a picture.
- **PDF input or PDF tagging.** Only `.docx` files are accepted.
- **Equation repair.** Word equations are not converted or checked.
- **Reading order repair.** Floating text boxes and images may be read out of order, and A11yra does not reorder them.
- **Meaning.** A11yra can tell that a description is missing. It cannot tell whether a description is correct.
- **LMS integration.** There is no direct connection to Moodle, Google Classroom or DIKSHA.
- **Certification.** A11yra reports audit progress on six checks. It does not certify WCAG conformance.

## Roadmap

**Now (in development)**

1. **Review flags: "Needs your judgement".** Detect four kinds of risky content A11yra cannot safely fix: equations, floating text boxes and images, pages that look scanned, and tables with merged or nested cells. Tell the teacher what to check and let them mark each one "Reviewed by you". Flags never change the six check results or audit progress.
2. **Context hints.** When writing an image description or link text, show the nearby caption or sentence, where the link goes, and a short checklist. The teacher copies what helps. Nothing is filled in automatically, and no AI is used.

**Next**

3. **Batch summary.** Upload several documents and see one table of results across them, sorted by lowest audit progress, with the most common barriers listed. Read-only, for departments and institutions.
4. **Optional AI-drafted descriptions.** Off by default. When an institution turns it on, the teacher must agree each session before one image and a little nearby text are sent to an AI provider. Drafts are labelled, never applied automatically, and still go through re-audit.

**Later**

5. **Equations in the learner reader.** Convert Word equations to MathML so screen readers that support it can read them aloud.
6. **PDF and scan intake.** Local OCR (no network) turns a PDF or scanned page into a draft Word document marked "Draft from scan", which then goes through the normal pipeline. The teacher marks the headings.

## Why this approach

- **Honest.** A11yra says what it checked, what it fixed, what it verified, and what still needs a person.
- **Private by design.** No AI and no third-party calls. Working files expire after 24 hours by default.
- **Cheap to adopt.** Teachers keep writing in Word. Learners get a reader that works offline on any browser.
