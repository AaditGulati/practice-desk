# M01 — Authentication and Multitenancy

## 1. What was built

Email/password accounts, cookie sessions, firms, client workspaces, firm and client memberships with roles, and one authorization helper used by every resource route.

## 2. Why it was required

The brief makes cross-firm isolation and client-level access a scored requirement: an accountant sees only assigned clients, a client user sees only their own workspace, and signing up must not grant access to anyone else's firm.

## 3. How it works (simple)

Signing up creates a user and nothing else. Creating a firm makes you its owner. Owners and admins see every client in the firm; accountants and client users see only the clients they are assigned to. Every request for a document, chat, citation or export re-checks this on the server, using the IDs in the URL or on the stored row, never IDs from the browser alone.

## 4. Technologies used

FastAPI dependencies, SQLAlchemy 2, bcrypt, `secrets` + SHA-256 for session tokens, PostgreSQL unique constraints.

## 5. Important terminology

- **Roles (firm):** `owner`, `admin`, `accountant`, `client_user`.
- **Roles (client):** `accountant`, `client_user`.
- **IDOR** — insecure direct object reference: guessing another tenant's document ID. Prevented by loading the row and checking its own `firm_id`/`client_workspace_id`.

## 6. Files and modules involved

`backend/app/auth/{service.py,deps.py}`, `backend/app/core/security.py`, `backend/app/services/authz.py`, `backend/app/api/{auth.py,firms.py,clients.py}`, `backend/app/models/{user.py,firm.py}`, `backend/app/schemas/{auth.py,firm.py}`, `scripts/seed_demo.py`.

## 7. Important functions and classes

- `authz.require_client_access(db, user, firm_id, client_workspace_id)` — the single gate for client-scoped data:

```python
# backend/app/services/authz.py
firm_membership = require_firm_member(db, user, firm_id)
workspace = db.scalar(select(ClientWorkspace).where(ClientWorkspace.id == client_workspace_id,
                                                    ClientWorkspace.firm_id == firm_id))
if firm_membership.role in FIRM_ADMIN_ROLES:
    return workspace
if not get_client_membership(db, user, client_workspace_id):
    raise HTTPException(403, "No access to this client workspace")
```

- `auth_service.create_session` / `get_user_by_session_token` — random 32-byte token in the cookie, only its SHA-256 stored; expiry and revocation checked on each request.
- `deps.CurrentUser` — FastAPI dependency returning the user or 401.

## 8. Execution flow

Login → `authenticate_user` (bcrypt) → `create_session` → `Set-Cookie: pd_session` (HttpOnly, SameSite=Lax, Secure outside development) → each request resolves the user from the token hash → route loads the resource → `require_client_access` with the resource's own firm and workspace.

## 9. Relevant algorithms

bcrypt with per-password salt; constant-time comparison inside `bcrypt.checkpw`; token hashing so a database leak does not reveal live sessions.

## 10. Database interactions

`users` (unique email), `sessions` (unique token_hash, expires_at, revoked_at), `firm_memberships` (unique firm+user), `client_workspaces` (unique firm+name), `client_memberships` (unique workspace+user).

## 11. API interactions

`POST /api/auth/register|login|logout`, `GET /api/auth/me`; `POST/GET /api/firms`, `GET/POST /api/firms/{id}/members`; `POST/GET /api/firms/{id}/clients`, `POST/GET /api/firms/{id}/clients/{cid}/members`.

## 12. Security considerations

- Registration never auto-joins a firm (smoke check "sign-up grants no firm access").
- Client users hold the `client_user` firm role, so they cannot list firm staff (`firms.list_members` returns 403) or delete documents.
- Passwords over 72 bytes are rejected because bcrypt would silently ignore the excess.
- Production refuses to start with the default or a short `SESSION_SECRET` (`Settings._require_real_secret_outside_development`).

## 13. Alternatives considered

JWT bearer tokens; an external identity provider; PostgreSQL row-level security.

## 14. Why the implemented approach was selected

Server-side sessions can be revoked immediately and keep tokens out of JavaScript. An explicit `require_client_access` call is easy to audit route by route. Row-level security would be a good second layer in production (see `HLD/03_production_scale.md`).

## 15. Tests executed and observed results

- `tests/test_authz.py`: `test_cross_firm_denied` and `test_accountant_only_assigned_clients` both pass.
- `scripts/smoke_test.py` runs 14 live tenancy checks against the seeded data. All pass with HTTP 403: cross-firm list, detail, download, extraction, export, preview, chat sessions, citation and chat; an unassigned accountant (both list and document by ID); a client user outside their workspace; a client user listing staff. A client user sees only their own client, and sign-up grants no access.

## 16. Bugs encountered and actual fixes

- Pydantic `EmailStr` rejected the seeded `.local` demo domains; replaced with a small normalising validator in `schemas/auth.py` and `schemas/firm.py`.
- Client users were originally given the firm role `accountant`, which let them list firm staff. `clients.assign_user` now gives them `client_user`, and `list_members` rejects that role.
- Passwords longer than 72 bytes were silently truncated by bcrypt; now rejected at registration.

## 17. Limitations

No invitation emails (members are added by existing account email); no MFA; no rate limiting on login.

## 18. Likely interview questions

**A user changes the firm ID in the URL to another firm's. What happens?**
`require_firm_member` finds no membership and returns 403 before any query touches that firm's data.

**A user guesses a document ID from another firm and calls `/api/documents/{id}`.**
The route loads the document, then calls `require_client_access` with the *document's* `firm_id` and `client_workspace_id`, so the URL cannot lie about ownership. The smoke test covers detail, download, extraction, export, preview and citation routes.

**Why store a hash of the session token?**
If the sessions table leaks, the hashes cannot be replayed as cookies.
