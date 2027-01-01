"""Contract tests for the observed public price schema, not a live quote."""

import copy

import pytest

# isort: split
import direct_prices as pricing


def fixture():
    rows = {}
    for sku, nanos in [(pricing.CORE, 31611000), (pricing.RAM, 4237000)]:
        rows[sku] = {
            "metadata": {
                "skuId": sku,
                "service": "services/6F81-5844-456A",
                "geoTaxonomy": {"multiRegionalMetadata": {"regions": [{"region": "us-central1"}]}},
                "productTaxonomy": {
                    "taxonomyCategories": [{"category": "VMs On Demand"}, {"category": "N1"}]
                },
            },
            "price": {
                "name": "skus/" + sku + "/price",
                "currencyCode": "USD",
                "skuPrices": [
                    {
                        "consumptionModel": pricing.DEFAULT,
                        "consumptionModelDescription": "Default",
                        "valueType": "rate",
                        "rate": {
                            "unitInfo": {
                                "unit": "h" if sku == pricing.CORE else "GiBy.h",
                                "unitQuantity": {"value": "1"},
                            },
                            "tiers": [
                                {
                                    "startAmount": {"value": "0"},
                                    "listPrice": {"currencyCode": "USD", "nanos": nanos},
                                }
                            ],
                        },
                    }
                ],
            },
        }
    return rows


def test_exact_hourly_rate():
    assert pricing.parse(fixture()) == "0.04749975"


@pytest.mark.parametrize("change", ["region", "currency", "discount", "tier", "unit"])
def test_unsafe_price_interpretation_rejected(change):
    rows = fixture()
    row = rows[pricing.CORE]
    if change == "region":
        row["metadata"]["geoTaxonomy"]["multiRegionalMetadata"]["regions"] = []
    elif change == "currency":
        row["price"]["currencyCode"] = "EUR"
    elif change == "discount":
        row["price"]["skuPrices"][0]["consumptionModelDescription"] = "CUD"
    elif change == "tier":
        row["price"]["skuPrices"][0]["rate"]["tiers"].append(
            copy.deepcopy(row["price"]["skuPrices"][0]["rate"]["tiers"][0])
        )
    else:
        row["price"]["skuPrices"][0]["rate"]["unitInfo"]["unitQuantity"]["value"] = "0"
    with pytest.raises(ValueError):
        pricing.parse(rows)
