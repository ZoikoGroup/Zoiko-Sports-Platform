# D-052 — The sign-in tile must match; a wrong tile fails like a wrong password

| Field | Value |
|---|---|
| Status | ✅ Confirmed |
| Date | 2026-12-11 |
| Decided by | Project lead |
| Phase | P2 (sign-in) |
| Company reference | T02 |

## Context

Under D-030 a tile the account lacked still signed the person in: one workspace was entered
directly, several were offered on the choose page. The wrong tile was never reported on the login
page, and the landing page showed which other workspaces the account had.

## Decision

- With a tile, only workspaces of that type are candidates. If the account holds none, the sign-in
  is refused before a session is created, with `invalid_credentials` and the same message as a
  wrong password: "Incorrect email, password or account type." The login page shows it.
- Several workspaces of the chosen type: the choose page, the session and `GET /me/contexts/`
  offer only that type, and `PUT /me/context/` refuses another type (404), until one is entered.
- Once a workspace is entered, the switcher lists all of the account's workspaces as before.
- Without a tile (API clients) resolution is unchanged: one context entered, several offered,
  none gives no-access.
- The tile still never grants a workspace (D-030).

## Consequences

- Supersedes D-030's "preference" rule. `LoginView`, `accounts.selectors.offered_contexts`,
  `ContextView`; the `preference_matched` response field and the frontend's wrong-tile notices are
  removed.
- A failed attempt reveals neither which part was wrong nor which workspaces the account has.
- An account whose only workspace is a pending organization signs in with the Individual tile.
