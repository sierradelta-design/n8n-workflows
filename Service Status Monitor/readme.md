<p align=center><img width="988" height="275" alt="Screenshot 2026-12-23 061832" src="https://github.com/user-attachments/assets/e5fb4b55-3cd1-4f94-a1fb-bcb30fa3b12f" /></p>
This workflow was originally created to monitor Principal during its recent outage from 03 Dec 2026 to services restored as of 16 Dec 2026 (https://www.newsweek.com/principal-401k-outage-11-days-retirement-savings-12820579) During this time, account management was inaccessible. Due to Principal lacking a status page, API endpoint, or RSS feed, I used a self-hosted AI stack to detect service restoration criteria through LLM interpretation of human-readable banners. This provides a reusable framework for monitoring website updates with configurable notification triggers.  

Update 22 Dec 2026 : Retooled to monitor Microsoft Xbox service outage. Numerous changes to workflow implemented to further simplify retooling, maintain continuity, minimize number of manual/deliberate changes necessary. 

<p align=center><table border="0"><tbody>
  <tr>
    <td><img width="806" height="160" alt="Screenshot_19-12-2026_83519_web archive org" src="https://github.com/user-attachments/assets/128f8604-15e6-4c2e-b2a9-5ad8d556a127" /></td>
    <td><img width="806" height="296" alt="Screenshot_19-12-2026_83533_www principal com" src="https://github.com/user-attachments/assets/8e7bdd9d-eecc-428d-a92f-41c52e23606a" /></td>
  </tr>
</tbody>
</table></p>

### Key design points
- **Schedule Trigger.** Runs every 3 hours to fetch the service update page.
- **HTTP Request.** Fetches the principal‑page HTML from a URL that must be supplied per environment.
- **Extract HTML Content.** Parses the raw HTML; downstream nodes depend on well‑formed output.
- **LLM Chain.** Analyzes page content to determine service status with strict enum outputs.
- **Structured Output Parser.** Enforces required fields: status, public_login, account_management, recovery_confirmed, changed, principal_page_updated, summary, evidence.
- **If Node.** Posts a formatted Discord message containing the status, timestamp, and summary.
- **Data Table Upsert.** Stores current status, login availability, and account management status in a table.
- **Discord Status Message.** Updates a persistent Discord message containing the status, timestamp, and summary.

<p align=center><table><tbody>
  <tr>
    <td><img width="896" height="150" alt="Screenshot_19-12-2026_132851_discord com" src="https://github.com/user-attachments/assets/94165a24-051e-45dd-9e32-36c544bfc841" /></td>
    <td><img width="957" height="160" alt="Screenshot_19-12-2026_132928_discord com" src="https://github.com/user-attachments/assets/407fd653-0363-440f-8665-0714aea8d1b3" /></td>
  </tr>
</tbody>
</table></p>

## Requirements
| Component | Requirement |
|---|---|
| n8n | Basic LLM Chain, HTTP Request, If, HTML nodes |
| Ollama | Running with chat model |
| Discord | Bot token with message sending permissions |
| HomeAssistant | Home‑Assistant instance reachable via API  |
| Network | Outbound HTTPS access to the principal‑page URL and external APIs |

## Setup

### 1. Data table
| **Name:** | principal_service_state | | | | | | |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Key** | monitor_id | status | public_login | account_management | summary | principal_page_updated | last_checked |
| **Value** | principal | null | null | null | null | null | null |

### 2. Credentials
| Credential | Used by |
|---|---|
| Ollama API Key | Ollama Chat Model node |
| Discord Bot Token | Discord Send A Message node |
| Home Assistant Account | Home Assistant Call A Service node |

### 3. External Targets
| Target | Command | Expected success signal |
|---|---|---|
| Discord API | SEND https://discord.com/api/v10/channels/CHANGE_ME/messages | 200 OK with message ID in response |
| Discord API | PATCH https://discord.com/api/v10/channels/CHANGE_ME/messages | 200 OK with message ID in response |

## Configuration Reference

| Setting | Current value | Notes |
|---|---|---|
| Cron expression | `0 0,3,6,9,12,15,18,21 * * *` | Schedule Trigger |
| Discord Channel ID | CHANGE_ME | Replace with actual channel ID |
| Ollama Model | null | Ensure model is available locally |
| Principal Page URL | https://www.principal.com/service-update | Verify URL accessibility |

## Failure handling
- **Successful run:** The `If` node compares the newly parsed `status` with the stored value; if unchanged, notifications are skipped. If changed, upsert rows and external calls execute.  
- **Partial failure:** If the LLM output is malformed (missing expected fields), the downstream nodes may error; the workflow does not currently have explicit error‑catch branches, so the run may stop and the n8n execution log will show the failure point.  
- **Data‑table upsert failure:** The `Upsert row(s)` node will surface an error if the data‑table ID is incorrect or the row lock is contested; no retry logic is built‑in.  
- **External service failures:** Home‑Assistant and Discord calls are fire‑and‑forget; failures are logged but do not halt the workflow.  

Add `Error` branches or `Retry` nodes if robust error recovery is required.

## Import & activation
1. Import `workflow.json` into n8n (workflow imports as inactive).
2. Replace the placeholder credential names (`CHANGE_ME`) with actual tokens for Home‑Assistant and Discord (see *Credentials* section).  
3. Set the principal‑page URL in the first `HTTP Request` node.  
4. Create an initial row in the `principal_service_state` data‑table (any values; the workflow will overwrite on first run).  
5. Configure the schedule trigger (RRULE or cron) to desired frequency.  
6. Test the workflow by running it manually; verify that the data‑table row updates and that Discord/Home‑Assistant notifications fire when the status changes.  
7. Monitor the n8n execution logs for any errors, especially around LLM output parsing and external‑service responses.  

