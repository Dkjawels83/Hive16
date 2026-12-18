# API examples for the React client

Base URL in local development: `http://localhost:8000/api/v1`.
Use the interactive documentation at `http://localhost:8000/docs` for the
complete schemas. The following illustrates the main flow.

## Authentication

`POST /auth/register`:

```json
{"name":"Deepak","email":"deepak@example.com","password":"example-password"}
```

`POST /auth/login`:

```json
{"email":"deepak@example.com","password":"example-password"}
```

Send the returned `access_token` as `Authorization: Bearer <token>` on
protected requests. The login also sets an HttpOnly session cookie. Browser
clients must use `credentials: "include"` (or Axios `withCredentials: true`)
for login, refresh and logout. When the short-lived access token expires, call
`POST /auth/refresh` to get a new one; the fixed session does not extend past
its original 30-day expiry. Use `POST /auth/logout` to end it.

## Group and members

`POST /groups`:

```json
{"name":"Our Flat","description":"Household expenses"}
```

The creator is automatically an owner member. `GET /groups/{group_id}/members`
returns membership IDs; these are distinct from account user IDs. The owner can
correct an unused membership's dates with
`PUT /groups/{group_id}/members/{member_id}/dates`:

```json
{"joined_date":"2026-11-01","left_date":null}
```

`POST /groups/{group_id}/guests` adds someone without an account:

```json
{"name":"Rahul","joined_date":"2026-11-26","left_date":"2026-11-30"}
```

Dates must not be in the future. For an active guest omit `left_date` or send
`null`. Both start and end dates count in person-day calculations. To add a
registered user, use `POST /groups/{group_id}/members` with `email`, optional
`role`, and optional historical `joined_date`.

## Expense

Replace the UUID placeholders below with real membership IDs. Monetary and
quantity values should be sent as decimal strings.

`POST /groups/{group_id}/expenses`:

```json
{
  "title": "November rent",
  "expense_date": "2026-11-30",
  "paid_by_member_id": "OWNER_MEMBERSHIP_UUID",
  "items": [
    {
      "name": "Rent",
      "category": "rent",
      "quantity": "1",
      "unit_price": "6000.00",
      "split_method": "person_day",
      "period_start": "2026-11-01",
      "period_end": "2026-11-30",
      "member_ids": ["OWNER_MEMBERSHIP_UUID", "GUEST_MEMBERSHIP_UUID"]
    }
  ]
}
```

The owner must have a membership overlapping the chosen period. The payer
must have been a member on `expense_date`. Person-day `period_end` must not be
after `expense_date`. For equal splitting, use `"split_method":"equal"` and
omit period dates and allocations. For custom amount or percentage splitting,
use `"split_method":"custom"` or `"percentage"` and provide one allocation
per selected membership:

```json
"allocations": [
  {"member_id":"OWNER_MEMBERSHIP_UUID","value":"70.00"},
  {"member_id":"GUEST_MEMBERSHIP_UUID","value":"30.00"}
]
```

Custom values must add up to the item total; percentage values must add up to
100. To include a newly added guest in an already recorded **open** expense,
send the complete updated expense payload to
`PUT /groups/{group_id}/expenses/{expense_id}`. The server recalculates and
replaces that expense's item allocations atomically. Completed expenses reject
updates with HTTP 409.

## Hisaab

- `GET /groups/{group_id}/balances`: current cycle member balances.
- `GET /groups/{group_id}/settlement-preview`: suggested transfers, no change.
- `POST /groups/{group_id}/settlements/complete`: owner/admin manually finishes
  the entire current cycle. No request body is required. All balances reset to
  zero in the next cycle; this is not a payment confirmation.
- `GET /groups/{group_id}/settlements`: paginated lightweight history list.
- `GET /groups/{group_id}/settlements/{settlement_id}`: stored snapshot, including
  balances, proposed transfers, expenses and any confirmed payments.

All paths above use the `/api/v1` prefix. A missing or invalid access token
returns HTTP 401; a nonmember generally gets HTTP 404; an invalid or conflicting
operation can return HTTP 400, 409 or 422. Use exact response messages for
debugging, and never log access tokens, cookies or passwords.
