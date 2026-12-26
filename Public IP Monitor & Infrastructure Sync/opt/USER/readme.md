This script updates OCI (Oracle Cloud Infrastructure) Security List ingress rules to reflect the host’s current public IPv4 address. It is intended for home‑or office‑network environments where a static security‑list rule must always point to the host’s IP. It is called by the `Update OCI Security Lists` node in the n8n workflow.

### Function

- **Locates** the ingress rule labeled `home ip` (CIDR_BLOCK type) within each configured security list.
- **Validates** that the existing rule is an IPv4 `/32` with protocol `all`.
- **Replaces** the source CIDR with the supplied address (e.g., `203.0.113.1/32`).
- **Dry‑run mode** (`--dry-run`) prints the intended change without modifying any OCI resources.
- **Verifies** the update post‑execution by re‑fetching the security list and confirming the new CIDR.

### Installation & Activation

1. **OCI CLI setup**
   - Install the Oracle Cloud Infrastructure CLI: `pip install oci` or follow https://docs.oracle.com/en-us/iaas/Content/API/SDK/Concepts/cliinstall.htm
   - Configure credentials: `oci setup config` and ensure the profile/profiles you intend to use have `security-list` `UPDATE` permission.

2. **Script paths & user context**
   - Edit the `CONFIG` section of `update-home-ip.py`:
     - Set `OCI = "/home/USER/bin/oci"` to point to the OCI binary on the host.
     - Set `RUNUSER = "/usr/sbin/runuser"` (or your preferred user‑switch command).
     - Replace the placeholder OCIDs in `SECURITY_LISTS`:
       ```python
       SECURITY_LISTS = {
           "1234": "ocid1.securitylist.oc1.iad.EXAMPLE_ID_1",
           "5678": "ocid1.securitylist.oc1.iad.EXAMPLE_ID_2",
       }
       ```
   - Ensure the target user has read/execute permission on the OCI binary and the required OCI config files.

3. **Permissions**
   - Make the script executable:
     ```bash
     chmod +x update-home-ip.py
     ```
   - If the script runs under `sudo` or a cron job, verify the user executing it can invoke `runuser` (or equivalent) without a password prompt.

4. **Basic usage**
   ```bash
   # Dry‑run – see what would change
   ./update-home-ip.py --dry-run 203.0.113.1

   # Live – apply the change
   ./update-home-ip.py 203.0.113.1
