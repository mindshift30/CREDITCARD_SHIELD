# API reference

All HTTP paths below use /api/v1. Visit http://127.0.0.1:8000/api/v1/docs for interactive schemas and /api/v1/openapi.json for the runtime contract. Use fictional data only.

Login through POST /auth/login. Send Authorization with a Bearer access token and X-Organisation-ID from GET /organisations. Refresh uses the HttpOnly cookie. Tenant data requires current membership. A customer receives only owned records. A platform account uses the platform routes without a tenant header.

## Example event

Call POST /transactions/setup as an administrator. Substitute the returned fictional IDs and a current UTC timestamp below. Send the JSON to POST /transactions/ingest with X-API-Key only. Use a private REST client. Never save the one-time key in a collection or screenshot.

```json
{"event_key":"sim-demo-01","event_time":"2026-01-01T12:00:00Z","card_id":"<card UUID>","merchant_id":"<merchant UUID>","device_id":"<device UUID>","amount":"100.00","currency":"INR","channel":"pos","location":"fictional-local"}
```

An exact retry returns duplicate=true. Changing the amount under the same key returns 409. Invalid fields return 422. An exhausted plan returns 429. Access errors can return 401, 403 or 404. A stored unavailable score requires review.

For live events, POST /live/authorize. Connect to ws://127.0.0.1:8000/api/v1/ws/transactions with an allowed frontend origin. Send the ticket and optional decimal string after in the first JSON message. Resume from the returned cursor with a fresh ticket. The UI also uses the /live/ws alias.

## HTTP catalogue

| Method | Route | Action |
|---|---|---|
| POST | /ai/chat | Chat |
| GET | /ai/jobs | History |
| GET | /ai/jobs/{key} | Detail |
| POST | /ai/jobs/{key}/review | Review |
| POST | /ai/reports | Report |
| GET | /alerts | Alerts |
| PATCH | /alerts/{alert_id} | Acknowledge |
| PATCH | /alerts/{alert_id}/acknowledge | Acknowledge |
| GET | /api-keys | Keys |
| POST | /api-keys | Issue |
| DELETE | /api-keys/{key_id} | Revoke |
| GET | /audit-logs | Audit Logs |
| POST | /auth/login | Login |
| POST | /auth/logout | Logout |
| GET | /auth/me | Profile |
| PATCH | /auth/me | Edit Profile |
| POST | /auth/password/change | Change Password |
| POST | /auth/password/forgot | Forgot |
| POST | /auth/password/reset | Reset |
| POST | /auth/refresh | Refresh |
| POST | /auth/register | Register |
| GET | /auth/sessions | Sessions |
| DELETE | /auth/sessions/{sid} | Revoke Session |
| GET | /autoencoder | Model |
| PUT | /autoencoder | Approve |
| GET | /cases | Cases |
| POST | /cases | Open Case |
| GET | /cases/reviewers | Reviewers |
| GET | /cases/{case_id} | Detail |
| PATCH | /cases/{case_id} | Status Change |
| PATCH | /cases/{case_id}/assign | Assign |
| POST | /cases/{case_id}/notes | Note |
| PATCH | /cases/{case_id}/status | Status Change |
| POST | /cases/{case_id}/summary | Summary |
| POST | /customer/cards | Issue |
| PATCH | /customer/cards/{card_id} | Freeze |
| POST | /customer/disputes | Dispute |
| GET | /customer/disputes | Disputes |
| GET | /customer/home | Home |
| GET | /customers | Search |
| GET | /customers/{key}/behaviour | Behaviour |
| GET | /customers/{person_id} | Records |
| GET | /dashboard | Dashboard |
| GET | /entity-insights | Entity Insights |
| GET | /fraud-detection | Fraud Detection |
| GET | /health | Health |
| GET | /intelligence | Intelligence |
| GET | /invitations | Invitations |
| POST | /invitations | Invite |
| POST | /invitations/accept | Accept |
| DELETE | /invitations/{invite_id} | Revoke Invite |
| GET | /knowledge/documents | Documents |
| POST | /knowledge/documents | Upload |
| GET | /knowledge/documents/{key} | Preview |
| PUT | /knowledge/documents/{key} | Replace |
| DELETE | /knowledge/documents/{key} | Remove |
| POST | /knowledge/documents/{key}/approve | Approve |
| POST | /live/authorize | Authorize |
| POST | /me/disputes | Dispute |
| GET | /me/transactions | List Transactions |
| GET | /members | Members |
| PATCH | /members/{member_id} | Patch Member |
| GET | /models | Models |
| GET | /models/activations | Activation History |
| POST | /models/rollback | Rollback |
| POST | /models/sync | Sync |
| POST | /models/{model_id}/activate | Activate |
| POST | /models/{model_id}/approve | Approve |
| GET | /organisations | Organisations |
| POST | /organisations | New Workspace |
| PATCH | /organisations/{org_id} | Patch Workspace |
| GET | /plans | Plans |
| GET | /platform/health | Health |
| GET | /platform/organisations | Platform Orgs |
| PATCH | /platform/organisations/{org_id} | Platform Update |
| PATCH | /platform/organisations/{org_id}/limits | Custom |
| GET | /predictions/{key}/explanation | Explanation |
| POST | /reports | Generate |
| GET | /reports | Recent |
| GET | /reports/{key} | Download |
| GET | /risk-intelligence | Risk Intelligence |
| GET | /role/analyst | Analyst Home |
| GET | /role/customer | Customer Home |
| GET | /rules | List Rules |
| POST | /rules | Create |
| POST | /rules/preview | Preview |
| PATCH | /rules/{rule_id} | Revise |
| GET | /rules/{rule_id}/versions | Versions |
| GET | /settings | Settings |
| PUT | /settings | Save |
| PATCH | /subscription | Change |
| POST | /training-runs | Train |
| GET | /transactions | List Transactions |
| GET | /transactions/export | Export Transactions |
| POST | /transactions/import | Import Csv |
| POST | /transactions/import/preview | Preview |
| POST | /transactions/ingest | Ingest |
| GET | /transactions/options | Options |
| POST | /transactions/setup | Setup |
| POST | /transactions/simulate | Simulate |
| GET | /transactions/{transaction_id} | Details |
| GET | /usage | Usage |
| GET | /webhooks | List Hooks |
| POST | /webhooks | Configure |
| POST | /webhooks/process | Dispatch |
| DELETE | /webhooks/{key} | Disable |
| GET | /workspace | Workspace |

## Private PowerShell rehearsal

In a disposable fictional workspace, prepare the simulator inputs, activate a model and download the fictional CSV template from CSV import. Create one ingest key in Developer portal. Keep its value private. This example reads the first generated row and reuses it exactly. It writes one fictional transaction to that workspace. Use a new template if the row has already been imported. Close the PowerShell window when finished.

```powershell
$csv = Read-Host 'Path to the fictional template CSV'
$row = Import-Csv -LiteralPath $csv | Select-Object -First 1
if ($row.event_key -notmatch '^sim-[0-9]+$') { throw 'Use the unedited generated template.' }
$uri = 'http://127.0.0.1:8000/api/v1/transactions/ingest'
$key = Read-Host 'One-time ingest key' -AsSecureString
try {
    $headers = @{ 'X-API-Key' = [System.Net.NetworkCredential]::new('', $key).Password }
    $payload = $row | ConvertTo-Json -Compress
    foreach ($attempt in 1,2) {
        Invoke-RestMethod -Method Post -Uri $uri -Headers $headers -ContentType 'application/json' -Body $payload |
            Select-Object id,duplicate,scoring_status
    }
} finally {
    Remove-Variable headers,key -ErrorAction SilentlyContinue
}
```

For the limit demonstration use a fresh template after setting the Enterprise Demo event allowance to the current positive monthly count. Expect HTTP 429. Revoke the key in Developer portal and repeat against the same workspace to see denial. Restore the previous simulated limit. Never include keys in URLs, command history, screenshots or shared reports.
