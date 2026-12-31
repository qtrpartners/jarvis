"""Read-only source/quota/catalog collection; no resource or key mutation."""

import json
import subprocess
from datetime import UTC, datetime
from decimal import Decimal

from runtime_reads import get, refresh, save


def now():
    return datetime.now(UTC)


def read(host, path, fields=None, *, extra=None):
    return get(path, fields, host=host, extra=extra)


def price():
    wanted = {"2E27-4F75-95CD", "6C71-E844-38BC"}
    rows = {}
    page = ""
    for _ in range(20):
        value = read(
            "cloudbilling.googleapis.com",
            "v1/services/6F81-5844-456A/skus",
            "skus(skuId,description,serviceRegions,category,pricingInfo),nextPageToken",
            extra={"currencyCode": "USD", "pageSize": 5000, "pageToken": page},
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
        raise ValueError("Both live N1 quote components required")
    values = {}
    for sku, row in rows.items():
        assert "us-central1" in row["serviceRegions"]
        assert row["category"]["usageType"] == "OnDemand"
        info = max(row["pricingInfo"], key=lambda x: x["effectiveTime"])
        assert (
            datetime.fromisoformat(info["effectiveTime"].replace("Z", "+00:00"))
            <= now()
        )
        tiers = info["pricingExpression"]["tieredRates"]
        assert len(tiers) == 1 and tiers[0]["startUsageAmount"] == 0
        unit = tiers[0]["unitPrice"]
        assert unit["currencyCode"] == "USD"
        values[sku] = Decimal(unit["units"]) + Decimal(unit["nanos"]) / Decimal(10**9)
    hourly = values["2E27-4F75-95CD"] + Decimal("3.75") * values["6C71-E844-38BC"]
    assert hourly <= Decimal(".10")
    save(
        "live-price-catalog-private.json",
        {
            "at": now().isoformat(),
            "rows": list(rows.values()),
            "effective_hourly_N1_USD": str(hourly),
        },
    )
    return str(hourly)


def collect():
    hourly = price()
    current = refresh()
    region = get("projects/qtr-jarvis-prod/regions/us-central1", "quotas")
    quotas = {v["metric"]: v for v in region["quotas"]}
    current["quota_headroom"] = {
        k: quotas[k]["limit"] - quotas[k].get("usage", 0)
        for k in ["CPUS", "DISKS_TOTAL_GB", "INSTANCES"]
    }
    current["hourly_N1_quote_USD"] = hourly
    source = json.loads(
        subprocess.check_output(
            [
                "gh",
                "pr",
                "view",
                "173",
                "--repo",
                "qtrpartners/jarvis",
                "--json",
                "headRefOid,statusCheckRollup",
            ],
            text=True,
            timeout=30,
        )
    )
    checks = source["statusCheckRollup"]
    current.update(
        source_head=source["headRefOid"],
        exact_head_checks_passing=sum(c.get("conclusion") == "SUCCESS" for c in checks),
        exact_head_checks_total=len(checks),
        exact_head_failures=sum(
            c.get("conclusion") not in {"SUCCESS", None} for c in checks
        ),
    )
    save("source-ci-preflight-private.json", source)
    save("admission-preflight-private.json", current)
    return current
