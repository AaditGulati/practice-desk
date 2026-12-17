# M05 — Frontend and User Workflows

## 1. What was built

A React single-page app covering:

- sign-up and sign-in, plus firm onboarding;
- a firm and client switcher that is always visible;
- client management;
- documents with multi-file upload, live status, retry and dedup or rejection notices;
- a document inspector (page preview, fields with sources, parsed line items and tables, per-page transcription, warnings, reconciliation checks, JSON and original download);
- per-client chat with a scope selector, cache badge and citation viewer.

## 2. Why it was required

Reviewers use the brief's scenarios through the UI. The active firm and client must always be clear, and chat must never carry over between clients.

## 3. How it works (simple)

The header shows the active firm and client. Switching client resets chat and reloads documents. Uploads return immediately; the list polls while anything is Queued or Processing. Opening a document shows the page image beside what was extracted from it.

## 4. Technologies used

React 18, TypeScript, Vite (dev proxy for `/api`), Tailwind CSS, React Router. The visual direction follows the `.agents` skills (`minimalist-ui`, `emil-design-eng`, `web-design-guidelines`): warm monochrome palette, editorial type, no heavy shadows.

## 5. Important terminology

- **Chat epoch:** a counter bumped when the firm or client changes; chat state keyed on it is discarded.
- **Scope:** "All Ready documents" or a single Ready document.

## 6. Files and modules involved

`frontend/src/`:

- Entry and routing: `App.tsx`.
- Context: `context/{AuthContext,WorkspaceContext}.tsx`.
- Library: `lib/{api.ts,types.ts,storage.ts}`.
- Pages: `pages/{Login,Register,OnboardingFirm,Clients,Documents,DocumentDetail,Chat}Page.tsx`.
- Components: `components/documents/{UploadDropzone,DocumentTable,StatusBadge}.tsx`, `components/chat/{ChatMessages,CitationViewer,CacheBadge}.tsx`, `components/layout/{AppShell,FirmSwitcher,ClientSwitcher}.tsx`.
- Hooks: `hooks/useDocumentPolling.ts`.

## 7. Important functions and classes

- `WorkspaceProvider` loads firms, then clients, and restores the last selection from localStorage. It exposes `loading` until the firms for the current user have been fetched (`loadedForUser`).
- `useDocumentPolling` / `useDocumentDetailPolling` poll while a document is not in a terminal state.
- `DocumentDetailPage` holds the inspector tabs. It syncs the header to the document's own firm and client when opened from a deep link.
- `UploadDropzone` sends all files in one request, accepts PDF/PNG/JPEG, and shows per-file queued, deduplicated or rejected notices.

## 8. Execution flow

1. Register, then onboarding: create a firm.
2. Create a client.
3. On the Documents page, drop files; the API returns `{documents, errors}` and the list polls to Ready.
4. Open the inspector.
5. In Chat, ask a question, then open a citation (page image and passage).

## 9. Relevant algorithms

Polling with stop conditions. Normalised (0–1) citation boxes are drawn over the page image regardless of its rendered size.

## 10. Database interactions

None directly; everything goes through the API.

## 11. API interactions

`lib/api.ts` maps to the routes in `LLD/02_api_contracts.md` (including `/export`, `/download`, `/pages/{n}/preview`, `/retry`, `/citations/{id}`). All requests send credentials, so the HttpOnly cookie is used.

## 12. Security considerations

- No tokens in JavaScript.
- The server enforces every rule (a forbidden action returns 403 and the UI shows the error); the UI is never trusted for authorization.
- Chat state is reset on client switch, so evidence from one client is never shown under another.

## 13. Alternatives considered

Next.js with server rendering; a component kit such as shadcn/ui.

## 14. Why the implemented approach was selected

A static SPA served by the API image keeps deployment to one container plus a worker. A small set of local UI primitives (`components/ui/`) is enough for the screens involved.

## 15. Tests executed and observed results

- `npm run build` (which runs a TypeScript check) passes.
- Browser pass on 2026-12-17, against the local stack:
  - **Documents list and inspector:** these render for the seeded firm; the timber scan's reconciliation tab shows MISMATCH with the 75.00 subtotal + tax vs total check.
  - **Deep link:** loading `/app/documents/{id}` directly, while a different client was active, opened the document and switched the header to its client.
  - **New user:** registering a new account landed on firm onboarding with no access to existing firms. Creating a firm and a client, then dropping a PDF and a `.txt` file, showed "1 file queued for processing" and "notes.txt: Unsupported file type: .txt". The PDF reached Ready in about 3 seconds, and the inspector showed vendor, invoice number, date, currency, GSTIN, subtotal, tax, total and their sources.
- Screenshots are saved in `evaluation/evidence/ui_*.png`. They are gitignored because they show fixture content.
- Sending a chat question from the browser was not automated, because the tool environment blocks typing into the chat box. Chat is verified through the API in `scripts/smoke_test.py`.

## 16. Bugs encountered and actual fixes

- API URL mismatches (`/export`, `/download`, `/pages/{n}/preview`) were aligned with the backend.
- Upload sent only the first file. It now sends all files and shows per-file results.
- Deep links were bounced to onboarding on a full page load, because "firms not loaded yet" looked like "no firms". Fixed with `loadedForUser`.
- The reconciliation badge showed OK when no total was found. It now shows `partial` (yellow).

## 17. Limitations

No automated browser test suite; layout tested at about 940 px wide, not on phones; the citation viewer shows the passage and box, not a text-layer highlight.

## 18. Likely interview questions

**How do you guarantee chat doesn't leak across clients?**
Chat sessions are created per firm and client on the server, and the session list is filtered by both plus the user. On the client, switching client bumps `chatEpoch`, which resets the chat page state.

**What does the user see when a file fails?**
A Failed badge, the failure stage (extraction or indexing), a path-free error message and a Retry button. Retry returns 409 if the document is already queued.
