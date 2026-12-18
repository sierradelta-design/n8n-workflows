#!/usr/bin/env python3

import ipaddress
import json
import os
import subprocess
import sys
import tempfile

# CONFIG
# Change USER to match OCI installation path
OCI = "/home/USER/bin/oci"
RUNUSER = "/usr/sbin/runuser"

# Add or edit security lists to suit your needs, reference https://docs.oracle.com/en-us/iaas/Content/Network/Concepts/getting_details-securitylist.htm for how to obtain security list IDs
SECURITY_LISTS = {
    "1234": "ocid1.securitylist.oc1.iad.HIDDEN",
    "5678": "ocid1.securitylist.oc1.iad.HIDDEN",
}

# Change USER to match OCI user on host
def run_oci(args):
    command = [
        RUNUSER, "-u", "USER", "--",
        "env", "HOME=/home/USER",
        OCI,
        *args
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True
    )

    if result.returncode != 0:
        raise RuntimeError(
            "OCI CLI command failed:\n" + result.stderr.strip()
        )

    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        raise RuntimeError("OCI CLI returned invalid JSON")


def to_camel_case(value):
    if isinstance(value, dict):
        converted = {}
        for key, item in value.items():
            parts = key.split("-")
            new_key = parts[0] + "".join(
                part.capitalize() for part in parts[1:]
            )
            converted[new_key] = to_camel_case(item)
        return converted

    if isinstance(value, list):
        return [to_camel_case(item) for item in value]

    return value


def get_security_list(security_list_id):
    return run_oci([
        "network", "security-list", "get",
        "--security-list-id", security_list_id
    ])


def update_security_list(label, security_list_id, new_cidr, dry_run):
    print(f"\nChecking Security List {label}...")

    response = get_security_list(security_list_id)

    etag = response.get("etag")
    data = response.get("data")

    if not etag or not isinstance(data, dict):
        raise RuntimeError(
            f"{label}: Missing ETag or Security List data"
        )

    rules = data.get("ingress-security-rules")

    if not isinstance(rules, list):
        raise RuntimeError(
            f"{label}: Ingress rules were not returned as a list"
        )

    matches = [
        rule for rule in rules
        if rule.get("description") == "home ip"
        and rule.get("source-type") == "CIDR_BLOCK"
    ]

    if len(matches) != 1:
        raise RuntimeError(
            f"{label}: Expected exactly one home IP rule; "
            f"found {len(matches)}"
        )

    old_source = matches[0].get("source")

    try:
        old_network = ipaddress.ip_network(old_source, strict=True)
    except ValueError:
        raise RuntimeError(
            f"{label}: Existing home IP source is not a valid CIDR"
        )

    if old_network.version != 4 or old_network.prefixlen != 32:
        raise RuntimeError(
            f"{label}: Existing home IP rule is not an IPv4 /32"
        )

    if matches[0].get("protocol") != "all":
        raise RuntimeError(
            f"{label}: Home IP rule protocol is not 'all'"
        )

    if old_source == new_cidr:
        print(f"{label}: Already contains {new_cidr}; no update needed.")
        return

    # Convert every rule, including nested fields, to OCI update format.
    updated_rules = to_camel_case(rules)

    updated_matches = [
        rule for rule in updated_rules
        if rule.get("description") == "home ip"
        and rule.get("sourceType") == "CIDR_BLOCK"
    ]

    if len(updated_matches) != 1:
        raise RuntimeError(
            f"{label}: Could not identify exactly one converted rule"
        )

    updated_matches[0]["source"] = new_cidr

    print(f"{label}: {old_source} -> {new_cidr}")
    print(f"{label}: Preserving all {len(rules)} ingress rules.")

    if dry_run:
        print(f"{label}: DRY RUN - no changes made.")
        return

    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".json",
            delete=False
        ) as temp_file:
            json.dump(updated_rules, temp_file)
            temp_path = temp_file.name

        os.chmod(temp_path, 0o644)

        run_oci([
            "network", "security-list", "update",
            "--security-list-id", security_list_id,
            "--ingress-security-rules", "file://" + temp_path,
            "--if-match", etag,
            "--force"
        ])

    finally:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)

    verification = get_security_list(security_list_id)
    verified_rules = verification["data"]["ingress-security-rules"]

    verified = [
        rule for rule in verified_rules
        if rule.get("description") == "home ip"
        and rule.get("source-type") == "CIDR_BLOCK"
    ]

    if len(verified) != 1 or verified[0].get("source") != new_cidr:
        raise RuntimeError(
            f"{label}: Post-update verification failed"
        )

    print(f"{label}: SUCCESS - verified {new_cidr}")


def main():
    args = sys.argv[1:]
    dry_run = False

    if args and args[0] == "--dry-run":
        dry_run = True
        args = args[1:]

    if len(args) != 1:
        raise SystemExit(
            "Usage: update-home-ip.py [--dry-run] IPv4_ADDRESS"
        )

    try:
        new_ip = str(ipaddress.IPv4Address(args[0]))
    except ipaddress.AddressValueError:
        raise SystemExit("ERROR: Invalid IPv4 address")

    new_cidr = new_ip + "/32"

    for label, security_list_id in SECURITY_LISTS.items():
        if not security_list_id.startswith("ocid1.securitylist."):
            raise SystemExit(
                f"ERROR: Replace the {label} Security List OCID "
                "in the script first."
            )

    if dry_run:
        print("DRY RUN: No OCI changes will be made.")
    else:
        print("LIVE MODE: OCI Security Lists will be updated.")

    for label, security_list_id in SECURITY_LISTS.items():
        update_security_list(
            label,
            security_list_id,
            new_cidr,
            dry_run
        )

    print("\nAll requested Security Lists processed successfully.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"\nERROR: {error}", file=sys.stderr)
        sys.exit(1)
