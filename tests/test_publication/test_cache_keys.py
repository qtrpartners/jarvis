"""Every material computation input participates in deterministic cache identity."""

import copy

import pytest

from jobs.common.research.result_cache import identity, lookup
from tests.test_publication.test_renderer import draft as draft


def test_run_uuid_and_bypass_do_not_change_result_identity(draft):
    request = draft.manifest.request
    key, _ = identity(request, "a" * 64)
    second = request.model_copy(
        update={"run_id": "b" * 32, "cache_mode": "refresh", "expected_runtime_hash": "c" * 64}
    )
    assert identity(second, "a" * 64)[0] == key


@pytest.mark.parametrize(
    "field,value",
    [
        ("code_commit", "b" * 40),
        ("code_tree_hash", "b" * 64),
        ("dependency_lock_hash", "b" * 64),
        ("image_digest", "sha256:" + "b" * 64),
        ("parameters", {"scale": 2.0}),
        ("seed", 19),
        ("environment", "stage"),
        ("project", "other_project"),
        ("actor", "bob"),
        ("resource_class", "small"),
    ],
)
def test_material_request_changes_cannot_reuse_the_key(draft, field, value):
    request = draft.manifest.request
    assert (
        identity(request.model_copy(update={field: value}), "a" * 64)[0]
        != identity(request, "a" * 64)[0]
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("snapshot_id", "correction_v2"),
        ("source_revision", "correction_v2"),
        ("checksum", "b" * 64),
        ("mapping_hash", "b" * 64),
        ("contract_hash", "b" * 64),
    ],
)
def test_corrected_snapshot_contract_or_mapping_invalidates_result_reuse(draft, field, value):
    request = draft.manifest.request
    pins = (request.inputs[0].model_copy(update={field: value}), *request.inputs[1:])
    assert (
        identity(request.model_copy(update={"inputs": pins}), "a" * 64)[0]
        != identity(request, "a" * 64)[0]
    )


def test_runtime_change_and_forged_cache_content_are_rejected(draft):
    from jobs.common.analysis import AnalysisPolicy

    request = draft.manifest.request
    key, selected = identity(request, "a" * 64)
    assert identity(request, "b" * 64)[0] != key
    assert (
        identity(request, "a" * 64, {"market": "a" * 64})[0]
        != identity(request, "a" * 64, {"market": "b" * 64})[0]
    )

    class Store:
        policy = AnalysisPolicy.from_env()

        def cache(self, _key):
            return {
                "value": {
                    "key": key,
                    "identity": copy.deepcopy(selected),
                    "identity_canonical": "{}",
                    "metrics": {"value": 1.0},
                }
            }

    with pytest.raises(ValueError, match="identity or content-address"):
        lookup(Store(), request, "a" * 64)


def test_legacy_wire_omits_new_defaults_and_new_modes_require_receipts(draft):
    from pydantic import ValidationError

    from jobs.common.research.models import ResearchRequest, RunManifest

    legacy = draft.manifest.model_dump(mode="json")
    assert "result_cache" not in legacy and "cache_mode" not in legacy["request"]
    assert RunManifest.model_validate(legacy) == draft.manifest
    modern = copy.deepcopy(legacy)
    modern["request"]["cache_mode"] = "use"
    with pytest.raises(ValidationError, match="cache execution evidence"):
        RunManifest.model_validate(modern)
    assert ResearchRequest.model_validate(modern["request"]).model_dump()["cache_mode"] == "use"
