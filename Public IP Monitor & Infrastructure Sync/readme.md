<p align="center"><img width="1209" height="420" alt="Screenshot 2026-12-18 104933" src="https://github.com/user-attachments/assets/3fdb6829-dc83-4b2a-820b-d257e16f2ff8" /></p>
Workflow detects a change in this host's public IPv4 address and propagates the new value to every downstream IP allow-list (OCI security lists, Cloudflare WAF rules, external DDNS, and a self-hosted Homepage dashboard). State is persisted in an n8n data table and only committed once **all five** targets report success.

### Key design points

- **Dual IP source.** `RNGesus` picks an IP echo service at random each run
  (`ipinfo.io` or `api.ipify.org`) so a single provider outage can't stall detection.
- **State comparison.** The Code node emits `initialise` | `changed` | `unchanged`
  by comparing the fetched IP against the stored `last_successful_ip` row.
- **All-or-nothing commit.** `last_successful_ip` is *only* advanced when all five
  targets pass their success predicate. On failure the old value is retained, so the
  next scheduled run automatically retries.
- **Never hard-fails.** Every update node uses `onError: continueRegularOutput`, so one
  unreachable target can't take down the workflow — it's surfaced via the results check
  and a Home Assistant push notification instead.
- **IPv4 only.** Validation is IPv4-only throughout (`ipaddress.IPv4Address`, dotted-quad
  regex). IPv6 is out of scope by design.

## Requirements

| Component | Requirement |
|---|---|
| n8n | Data Tables, Schedule Trigger, Code, IF, Merge, SSH, HTTP Request nodes |
| Data table | `ip_monitor_state` — columns `key` (string), `value` (string) |
| Remote host(s) | SSH key auth, passwordless for the commands below |
| Notification | Home Assistant instance with a reachable `mobile_app_device` target |
| Cloudflare | API token with WAF / ruleset edit permission on the target zones |

## Setup

### 1. Data table

Create a data table named `ip_monitor_state` with two string columns, `key` and
`value`, and seed a single row:

| key | value |
|---|---|
| `last_successful_ip` | `0.0.0.0` |

### 2. Credentials

| Credential | Type | Used by |
|---|---|---|
| SSH private keys | `sshPrivateKey` | `Update Homepage IP`, `Update External DDNS`, `Update OCI Security Lists` |
| Cloudflare API | `cloudflareApi` | both `Update Cloudflare Whitelist` nodes |
| Home Assistant API | `homeAssistantApi` | both `Call a service` nodes |
| ipinfo.io token | Bearer header | `HTTP Request` |

### 3. External targets

| Target | Command | Expected success signal |
|---|---|---|
| Homepage dashboard | `python3 - <heredoc>` edits `~/docker/homepage/config/services.yaml` | exit 0, empty stderr, stdout begins `SUCCESS: Homepage IP updated to ` |
| No-IP DDNS | `~/bin/php -f noip.php` in `/home/USER/public_html/noip` | exit 0, empty stderr, stdout exactly `IP status and .htaccess updated.` |
| OCI security lists | `sudo -n /opt/USER/update-home-ip.py '<ip>'` | exit 0, empty stderr, plus `LIVE MODE…`, `All requested Security Lists processed successfully.`, and a verified/already-correct line for each list (`1234`, `5678`) |
| Cloudflare (domainone.tld) | `PATCH /zones/:zone/rules/:rule` | `success === true` and empty `errors[]` |
| Cloudflare (domaintwo.tld) | `PATCH /zones/:zone/rulesets/:rs/rules/:rule?dry_run=true` | `success === true` and empty `errors[]` |

## Configuration reference

Values to change per environment:

| Setting | Current value | Notes |
|---|---|---|
| Cron expression | `0,15,30,45 * * * *` | Schedule Trigger |
| Data table ID | `FQJGgC2wuXzHxwH4` | `ip_monitor_state` |
| State key | `last_successful_ip` | referenced in 4 nodes |
| Cloudflare zone/rule IDs | `HIDDEN` (redacted in export) | must be re-entered |
| OCI security lists | `1234`, `5467` | asserted in `Check All Update Results` |
| Homepage file path | `~/docker/homepage/config/services.yaml` | must contain exactly one `Saved IP Address:` line, quoted value* |
| HA notification target | `mobile_app_device` | change/update or replace/disable as desired |

## Failure handling

- **All targets OK** -> `Update row(s)` advances `last_successful_ip`, then a Home
  Assistant notification "Public IP Address Updated" is sent.
- **Any target fails** -> `Log Failed Updates` records `failedUpdates[]` /
  `successfulUpdates[]` and the stored IP is left untouched; a "Public IP Address
  Update Failed" notification is sent. The change is retried on the next run.
- **Missing results** -> the Code node guards against the Merge node returning fewer
  than 5 inputs (`Expected 5 results, received N`) and fails the run.

## Import & activation

1. n8n -> **Workflows -> Import from file** -> select this JSON.
2. Re-map all credentials (imports arrive unassigned / named `CHANGE_ME`).
3. Re-enter the redacted Cloudflare zone, ruleset and rule IDs.
4. Create the `ip_monitor_state` data table and seed row.
5. Script deployment: Place `update-home-ip.py` on the host where n8n runs and make it executable ( chmod +x /path/to/update-home-ip.py). If the script isn’t needed, disable or remove the SSH node from the workflow.
6. Run once manually and confirm the `initialise` branch fires and writes the row.
7. Toggle the workflow **Active**.
