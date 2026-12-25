# Reviewed alternative providers

`providers.json` is empty on purpose. No provider data had a reviewed source when v1.2 was written.

Add an entry only after a person reviews the source. All five fields are mandatory:

| Field | Content |
|---|---|
| `name` | Official provider name |
| `contact` | Official contact |
| `source` | Where the reviewer confirmed the contact |
| `reviewed_on` | Review date, `YYYY-MM-DD` |
| `reviewed_by` | Reviewer role, not a personal name |

The renderer drops incomplete entries. It shows entries only when the Konfidas business line is eligible.
Entries appear in file order. The order is not a ranking. The skill does not look up providers.
