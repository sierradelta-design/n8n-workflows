<p align="center"><img width="576" height="131" alt="Screenshot 2026-12-18 151705" src="https://github.com/user-attachments/assets/0f74e095-4175-424e-a17e-3d74d1187bfe" /></p>
n8n workflow that deletes OpenWebUI chats older than 90 days, but only for chats with no folder assigned. It runs on a monthly schedule, fetches all chats from the OpenWebUI admin API, filters candidates in a Code node, and deletes each surviving chat via its own `DELETE` request. A hardcoded `DRY_RUN` constant gates the actual deletions.

## Key design points

- **Dry run is a source-level constant, not a toggle.** `const DRY_RUN = true` lives inside the `Find Old Unfiled Chats` Code node. It is not an environment variable, expression, or workflow setting — enabling deletion requires deliberately editing the node source and saving a new workflow version. There is no path by which a runtime value flips it.
- **Unfiled means unfiled.** The filter in `Find Old Unfiled Chats` treats a chat as a deletion candidate only when `folder_id` is present as a property AND is `null` or `''`. Chats missing the `folder_id` key entirely are kept — missing folder information is treated as "do not delete", not "delete".
- **Age is measured by `updated_at`, in seconds.** The cutoff is `Math.floor(Date.now() / 1000) - RETENTION_DAYS * 86400`. Entries whose `updated_at` is not a finite number `> 0` are preserved.
- **Deletion is one request per chat, and failures do not halt the run.** `Delete Old Chat` sets `onError: continueRegularOutput`, so a failed `DELETE` is passed through to the output rather than aborting the remaining items. No retry is configured.
- **The dry-run gate is the same flag the `Delete Old Chat` branch depends on.** The `Deletion Enabled?` IF node tests `$json.delete === true` (strict boolean), which the Code node sets as `!DRY_RUN`. With `DRY_RUN = true` every item takes the false branch and nothing is deleted.

## Requirements

| Component | Requirement |
|---|---|
| n8n | HTTP Request, IF, Code, Schedule Trigger nodes |
| OpenWebUI | API v1 with admin endpoint `GET /api/v1/chats/all/db` and per-chat `DELETE /api/v1/chats/{id}` |
| API auth | OpenWebUI admin API key, supplied via an `httpHeaderAuth` generic credential |
| Network | n8n must reach the OpenWebUI base URL (default `http://localhost:3000`) |

## Setup

### 1. Create the OpenWebUI API credential

| Credential | Type | Used by |
|---|---|---|
| `CHANGE_ME` (placeholder name in export) | `httpHeaderAuth` | `Get All User Chats`, `Delete Old Chat` |

Create this credential in n8n and attach it to both HTTP Request nodes. The exported name is a placeholder; do not import the credential reference as-is.

### 2. Point the HTTP nodes at your OpenWebUI instance

| Setting | Current value | Where |
|---|---|---|
| List endpoint | `http://localhost:3000/api/v1/chats/all/db` | `Get All User Chats` `url` |
| Delete endpoint | `http://localhost:3000/api/v1/chats/{{ $json.id }}` | `Delete Old Chat` `url` |

`localhost:3000` only works if OpenWebUI runs on the same host as n8n (or inside the same network namespace). If it does not, use the real host, e.g. `http://openwebui:8080`. Both nodes must be updated; they hold independent URL literals.

### 3. External targets

| Target | Command | Expected success signal |
|---|---|---|
| OpenWebUI list API | `GET /api/v1/chats/all/db` (HTTP Request node) | HTTP 200 with a JSON array (the Code node tolerates arrays nested under `body` or `data`, or a single object) |
| OpenWebUI delete API | `DELETE /api/v1/chats/{id}` (HTTP Request node) | The artifact asserts no success predicate. |

### 4. Verify dry run, then decide to go live

1. Leave `const DRY_RUN = true` in `Find Old Unfiled Chats`.
2. Execute the workflow manually once; the `Deletion Enabled?` node will route all items to its false branch. Inspect the false-branch items (they carry `id`, `title`, `user_id`, `updated_date`) to confirm the candidate list.
3. To enable deletion: edit `Find Old Unfiled Chats`, set `const DRY_RUN = false`, save a new workflow version. This is a deliberate source edit; it cannot be triggered from the canvas at runtime.
4. Retune `RETENTION_DAYS` (currently `90`) in the same edit if needed.

## Configuration reference

| Setting | Current value | Notes |
|---|---|---|
| Schedule | `interval: months` (`Monthly Schedule` trigger) | export configured to one month; confirm cadence matches intent. |
| `RETENTION_DAYS` | `90` | Code node constant. Age cutoff = now − 90 days, evaluated against `updated_at`. |
| `DRY_RUN` | `true` | Code node constant. `true` = report only; `false` = delete. Manual source edit only, by design. |
| OpenWebUI base URL | `http://localhost:3000` | Appears in both HTTP nodes; must change in both. |
| Header auth credential | name `CHANGE_ME` | Placeholder in export; replace per instance. |
| `settings.executionOrder` | `v1` | Standard. |
| Workflow `active` | `false` | Ships inactive; activate deliberately. |

## Failure handling

- **Success path:** each candidate chat produces one `DELETE` request; `Delete Old Chat` emits its responses downstream, where nothing is connected.
- **Partial failure:** a failed `DELETE` triggers `onError: continueRegularOutput` on `Delete Old Chat`; the error item continues down the (empty) output and the workflow proceeds with remaining items. There is no retry, no rollback, and no notification. <!-- ASSUMPTION: no alerting configured outside the workflow -->
- **Malformed input:** the Code node defensively flattens arrays at the top level, under `body`, or under `data`. Non-finite or `<= 0` `updated_at` values preserve the chat. A chat missing `folder_id` entirely is preserved. Unparseable data therefore biases toward deletion being skipped.
- **No retry or rollback semantics exist anywhere in the artifact.** Deletion is irreversible at the API level.

## Import & activation

1. Import `workflow.json` into n8n (workflow imports as inactive).
2. Create the `httpHeaderAuth` credential for OpenWebUI and attach it to `Get All User Chats` and `Delete Old Chat`.
3. Update the base URL in both HTTP nodes if OpenWebUI is not at `http://localhost:3000` from n8n's network position.
4. Execute the workflow manually once with `DRY_RUN = true`; review the candidate items on the IF node's false branch.
5. When satisfied, edit `Find Old Unfiled Chats` to set `const DRY_RUN = false` (and tune `RETENTION_DAYS` if desired), then save a new version.
6. Activate the workflow.
7. After the first live monthly run, verify deletions in the OpenWebUI admin UI and re-check execution logs for swallowed `Delete Old Chat` errors.
