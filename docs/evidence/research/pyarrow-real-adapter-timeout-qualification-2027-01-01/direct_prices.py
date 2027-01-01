"""Four bounded public reads for the two frozen N1 SKUs, no catalog scan."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal

CORE = "2E27-4F75-95CD"
RAM = "6C71-E844-38BC"
DEFAULT = "consumptionModels/7754-699E-0EBF"


def parse(rows):
    rates = {}
    for sku in [CORE, RAM]:
        metadata = rows[sku]["metadata"]
        price = rows[sku]["price"]
        regions = (
            metadata.get("geoTaxonomy", {}).get("multiRegionalMetadata", {}).get("regions", [])
        )
        categories = [v["category"] for v in metadata["productTaxonomy"]["taxonomyCategories"]]
        if (
            metadata.get("skuId") != sku
            or metadata.get("service") != "services/6F81-5844-456A"
            or not any(v.get("region") == "us-central1" for v in regions)
            or not {"VMs On Demand", "N1"}.issubset(categories)
        ):
            raise ValueError("Exact N1 OnDemand/us-central1 public SKU required")
        if price.get("name") != "skus/" + sku + "/price" or price.get("currencyCode") != "USD":
            raise ValueError("Exact latest USD SKU price required")
        models = [
            v
            for v in price.get("skuPrices", [])
            if v.get("consumptionModel") == DEFAULT
            and v.get("consumptionModelDescription") == "Default"
        ]
        if len(models) != 1 or models[0].get("valueType") != "rate":
            raise ValueError("Unique undiscounted Default rate required")
        rate = models[0]["rate"]
        unit = rate["unitInfo"]
        tiers = rate["tiers"]
        if (
            unit["unit"] != ("h" if sku == CORE else "GiBy.h")
            or Decimal(unit["unitQuantity"]["value"]) != 1
            or len(tiers) != 1
            or Decimal(tiers[0]["startAmount"]["value"]) != 0
        ):
            raise ValueError("One unit/one zero-start hourly tier required")
        money = tiers[0]["listPrice"]
        if money["currencyCode"] != "USD":
            raise ValueError("USD list price required")
        value = Decimal(money.get("units", "0")) + Decimal(money.get("nanos", 0)) / Decimal(10**9)
        if not value.is_finite() or value < 0:
            raise ValueError("Nonnegative finite list price required")
        rates[sku] = value
    hourly = rates[CORE] + Decimal("3.75") * rates[RAM]
    if hourly > Decimal(".10"):
        raise ValueError("Current rate exceeds full VM allowance")
    return str(hourly)


def collect(reader, capture=None):
    targets = [
        (sku, kind, "v2beta/skus/" + sku + ("/price" if kind == "price" else ""))
        for sku in [CORE, RAM]
        for kind in ["metadata", "price"]
    ]
    rows = {sku: {} for sku in [CORE, RAM]}
    # Reads are independent. Exceptions are retained by Reader and not retried.
    errors = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [
            pool.submit(reader.get, "cloudbilling.googleapis.com", path) for _, _, path in targets
        ]
        for (sku, kind, _), future in zip(targets, futures, strict=True):
            try:
                rows[sku][kind] = future.result()
            except Exception as error:
                errors.append(error)
    if errors:
        raise errors[0]
    if capture is not None:
        capture(rows)
    hourly = parse(rows)
    return {
        "at": datetime.now(UTC).isoformat(),
        "rows": rows,
        "hourly_N1_USD": hourly,
        "api": "v2beta/skus/{known-id}/price",
        "public_default_list_price": True,
        "catalog_scans": 0,
        "read_requests": 4,
        "discounts_free_tier_or_account_contracts": False,
    }
