# Access Control

## Algorithm

```
authenticate(session_cookie) -> user | 401
resolve_resource(ids) -> {firm_id, client_id?, document?}
assert firm_membership(user, firm_id) else 403
if client-scoped:
  if firm role in {owner, admin}:
    allow (firm-wide client management & access for demo/ops)
  else:
    assert client_membership(user, client_id) else 403
if document-scoped:
  assert document.firm_id and document.client_workspace_id match path else 403
```

Never authorize solely from a client-supplied firm/client/document ID without joining through memberships.

## Permission matrix

| Action | Owner/Admin | Accountant (assigned) | Client user | Other firm |
|---|---|---|---|---|
| Manage firm members | Yes | No | No | No |
| Create clients | Yes | No | No | No |
| Assign accountants | Yes | No | No | No |
| Upload / list docs | Yes | Yes | Yes (own) | No |
| Download original | Yes | Yes | Yes (own) | No |
| Retry job | Yes | Yes | No | No |
| Chat / search Ready | Yes | Yes | Yes (own) | No |
| Open citation | Yes | Yes | Yes (own) | No |

## Isolation tests (required)

- Cross-firm document ID guess → 403  
- Same-firm unassigned client → 403 for accountant  
- Citation URL from Firm B opened as Firm A → 403  
- Cache key cannot return other client evidence  
