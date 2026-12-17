
# Practice Desk - Automated Tests

## Running the tests

From the project root:

```bash
python -m pytest -v
```

## Current test coverage

| Test | Expected behaviour |
|---|---|
| User registration | New user can register |
| User login | Valid credentials return JWT |
| Invalid password | Login returns 401 |
| User identity | JWT identifies the correct user |
| Unauthenticated access | Protected endpoint rejects request |
| Assigned client access | Assigned accountant gets access |
| Unassigned client access | Access is denied |
| Cross-firm access | Access is denied |
| Owner cross-firm access | Access is denied |

## Test isolation

Tests use a temporary SQLite database.
They do not modify the application's development database.

## Future test coverage

- PDF and image uploads
- Duplicate document detection
- OCR and invoice extraction
- Background processing and retry
- Document citations
- Retrieval accuracy
- Cache isolation
