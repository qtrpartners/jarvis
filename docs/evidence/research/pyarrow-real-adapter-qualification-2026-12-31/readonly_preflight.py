"""GET-only current admission evidence. Does not grant or consume a cloud start."""

from __future__ import annotations

import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

import lease_policy as policy
from original_guard import validate_sources

ROOT = Path(__file__).resolve().parent
GCLOUD = "/Users/josh/.local/share/jarvis-bootstrap/tools/google-cloud-sdk/bin/gcloud"
ALLOWED = {
    "compute.googleapis.com",
    "run.googleapis.com",
    "iam.googleapis.com",
    "storage.googleapis.com",
    "cloudbilling.googleapis.com",
    "artifactregistry.googleapis.com",
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("No authenticated redirects")


def save(name, value):
    p = ROOT / name
    p.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")
    p.chmod(0o600)


class Reader:
    def __init__(self):
        self.token = subprocess.check_output(
            [GCLOUD, "auth", "print-access-token"], text=True, timeout=30
        ).strip()

    def get(self, host, path, fields=None, *, optional=False, query=None):
        if host not in ALLOWED or "?" in path or "#" in path or path.startswith("/"):
            raise ValueError("Fixed read endpoint required")
        params = {**({"fields": fields} if fields else {}), **(query or {})}
        request = Request(
            "https://" + host + "/" + path + ("?" + urlencode(params) if params else ""),
            headers={"Authorization": "Bearer " + self.token},
            method="GET",
        )
        try:
            with build_opener(NoRedirect).open(request, timeout=45) as response:
                raw = response.read(16 * 1024**2 + 1)
                if len(raw) > 16 * 1024**2:
                    raise ValueError("Read bound exhausted")
                return json.loads(raw)
        except HTTPError as error:
            if optional and error.code == 404:
                return None
            save(
                "readonly-failure-" + datetime.now(UTC).strftime("%H%M%S%f") + "-private.json",
                {
                    "host": host,
                    "path": path,
                    "status": error.code,
                    "body": error.read(65536).decode(errors="replace"),
                    "mutation": False,
                },
            )
            raise

    def original_state(self):
        base = json.loads((ROOT / "baseline-plan-private.json").read_text())
        compute = "compute/v1/projects/qtr-jarvis-prod/zones/us-central1-a/"
        with ThreadPoolExecutor(max_workers=4) as pool:
            vm_fields = (
                "name,id,status,deletionProtection,machineType,disks,networkInterfaces,tags,"
                "metadata/fingerprint,metadata/items/key,scheduling,serviceAccounts,labels"
            )
            vms = dict(
                zip(
                    policy.ROLES,
                    pool.map(
                        lambda r: self.get(
                            "compute.googleapis.com",
                            compute + "instances/research-prod-" + r,
                            vm_fields,
                        ),
                        policy.ROLES,
                    ),
                    strict=True,
                )
            )
            disks = dict(
                zip(
                    policy.ROLES,
                    pool.map(
                        lambda r: self.get(
                            "compute.googleapis.com",
                            compute + "disks/" + base["source_boot_disks"][r]["name"],
                            "name,id,status,sizeGb,type,users,diskEncryptionKey",
                        ),
                        policy.ROLES,
                    ),
                    strict=True,
                )
            )
        project = self.get(
            "compute.googleapis.com",
            "compute/v1/projects/qtr-jarvis-prod",
            "commonInstanceMetadata/items/key",
        )
        keys = [v["key"] for v in project.get("commonInstanceMetadata", {}).get("items", [])]
        job = "v2/projects/qtr-jarvis-prod/locations/us-central1/jobs/research-job"
        image = self.get(
            "compute.googleapis.com",
            "compute/v1/projects/debian-cloud/global/images/" + base["helper_image"]["name"],
            "name,id,selfLink,status,architecture,deprecated",
        )
        value = {
            "observed_at": datetime.now(UTC).isoformat(),
            "production_vms": vms,
            "boot_disks": disks,
            "project_boot_script_keys": [
                k
                for k in keys
                if any(
                    s in k.lower()
                    for s in (
                        "startup",
                        "shutdown",
                        "user-data",
                        "container-declaration",
                    )
                )
            ],
            "proposed_clean_helper_image": image,
            "batch_job": self.get(
                "run.googleapis.com", job, "uid,template/template/containers/image"
            ),
            "batch_executions": self.get(
                "run.googleapis.com",
                job + "/executions",
                "executions/completionTime,executions/runningCount,nextPageToken",
            ),
        }
        validate_sources(base, value)
        value["observed_at"] = datetime.now(UTC).isoformat()
        save("readonly-originals-private.json", value)
        return value

    def absence(self, p):
        ids = policy.identities(p)
        compute = "compute/v1/projects/qtr-jarvis-prod/zones/us-central1-a/"
        targets = []
        for name in ids["vms"].values():
            targets += [
                ("compute.googleapis.com", compute + k + "/" + name, "name,id")
                for k in ["instances", "disks"]
            ]
        targets += [
            (
                "iam.googleapis.com",
                "v1/projects/qtr-jarvis-prod/serviceAccounts/" + email,
                "name,uniqueId,email",
            )
            for email in ids["sas"].values()
        ]
        targets += [
            ("iam.googleapis.com", "v1/" + name, "name,deleted") for name in ids["roles"].values()
        ]
        targets += [
            ("storage.googleapis.com", "storage/v1/b/" + ids["bucket"], "name,id"),
            ("run.googleapis.com", "v2/" + ids["job"], "name,uid"),
        ]
        with ThreadPoolExecutor(max_workers=4) as pool:
            values = list(pool.map(lambda v: self.get(*v, optional=True), targets))
        save(
            "readonly-name-absence-private.json",
            {
                "at": datetime.now(UTC).isoformat(),
                "all_absent": all(v is None for v in values),
                "objects": len(values),
                "targets": targets,
                "values": values,
            },
        )
        if any(v is not None for v in values):
            raise ValueError("Task namespace already exists; never overwrite")
        return True

    def price(self):
        wanted = {"2E27-4F75-95CD", "6C71-E844-38BC"}
        rows = {}
        page = ""
        for _ in range(20):
            value = self.get(
                "cloudbilling.googleapis.com",
                "v1/services/6F81-5844-456A/skus",
                "skus(skuId,description,serviceRegions,category,pricingInfo),nextPageToken",
                query={"currencyCode": "USD", "pageSize": 5000, "pageToken": page},
            )
            for row in value.get("skus", []):
                if row["skuId"] in wanted:
                    rows[row["skuId"]] = row
            if set(rows) == wanted:
                break
            page = value.get("nextPageToken")
            if not page:
                break
        if set(rows) != wanted:
            raise ValueError("Both exact N1 price components required")
        rates = {}
        for sku, row in rows.items():
            if (
                "us-central1" not in row["serviceRegions"]
                or row["category"]["usageType"] != "OnDemand"
            ):
                raise ValueError("Wrong price region/type")
            price = max(row["pricingInfo"], key=lambda v: v["effectiveTime"])
            if datetime.fromisoformat(price["effectiveTime"].replace("Z", "+00:00")) > datetime.now(
                UTC
            ):
                raise ValueError("Future quote")
            tiers = price["pricingExpression"]["tieredRates"]
            if len(tiers) != 1 or tiers[0]["startUsageAmount"] != 0:
                raise ValueError("Unexpected tiers")
            unit = tiers[0]["unitPrice"]
            if unit["currencyCode"] != "USD":
                raise ValueError("Wrong currency")
            rates[sku] = Decimal(unit["units"]) + Decimal(unit["nanos"]) / Decimal(10**9)
        hourly = rates["2E27-4F75-95CD"] + Decimal("3.75") * rates["6C71-E844-38BC"]
        save(
            "readonly-price-private.json",
            {
                "at": datetime.now(UTC).isoformat(),
                "rows": rows,
                "hourly_N1_USD": str(hourly),
            },
        )
        if hourly > Decimal(".10"):
            raise ValueError("Quote exceeds reserved amount")
        return str(hourly)


def collect(*, catalog=True):
    os.umask(0o077)
    p = json.loads((ROOT / "plan-private.json").read_text())
    policy.validate_plan(p)
    reader = Reader()
    hourly = (
        reader.price()
        if catalog
        else json.loads((ROOT / "readonly-price-private.json").read_text())["hourly_N1_USD"]
    )
    original = reader.original_state()
    absent = reader.absence(p)
    region = reader.get(
        "compute.googleapis.com",
        "compute/v1/projects/qtr-jarvis-prod/regions/us-central1",
        "quotas",
    )
    quotas = {v["metric"]: v for v in region["quotas"]}
    headroom = {
        k: quotas[k]["limit"] - quotas[k].get("usage", 0)
        for k in ["CPUS", "DISKS_TOTAL_GB", "INSTANCES"]
    }
    ci = json.loads(
        subprocess.check_output(
            [
                "gh",
                "pr",
                "view",
                "174",
                "--repo",
                "qtrpartners/jarvis",
                "--json",
                "headRefOid,statusCheckRollup",
            ],
            text=True,
            timeout=30,
        )
    )
    save("source-ci-private.json", ci)
    profile = json.loads(
        subprocess.check_output(
            [
                GCLOUD,
                "compute",
                "os-login",
                "describe-profile",
                "--project=qtr-jarvis-prod",
                "--format=json",
            ],
            text=True,
            timeout=30,
        )
    )
    pair = p["public_key"].split()[:2]
    if any(v.get("key", "").split()[:2] == pair for v in profile.get("sshPublicKeys", {}).values()):
        raise ValueError("Prepared key unexpectedly registered")
    if not any(
        v.get("primary")
        and v.get("username") == p["username"]
        and str(v["uid"]) == str(p["operator_auth"]["uid"])
        for v in profile.get("posixAccounts", [])
    ):
        raise ValueError("Primary identity changed")
    save(
        "readonly-key-state-private.json",
        {
            "at": datetime.now(UTC).isoformat(),
            "task_key_unregistered": True,
            "primary_identity_matches": True,
        },
    )
    current = {
        "observed_at": datetime.now(UTC).isoformat(),
        "original_observed_at": original["observed_at"],
        "all_names_absent": absent,
        "originals_unchanged_stopped": True,
        "batch_idle": True,
        "headroom": headroom,
        "hourly_quote_USD": hourly,
        "source_head": ci["headRefOid"],
        "checks_passing": sum(c.get("conclusion") == "SUCCESS" for c in ci["statusCheckRollup"]),
        "checks_total": len(ci["statusCheckRollup"]),
        "GCP_mutations": 0,
    }
    save("admission-preflight-private.json", current)
    print(json.dumps(current))
    return current


if __name__ == "__main__":
    collect()
