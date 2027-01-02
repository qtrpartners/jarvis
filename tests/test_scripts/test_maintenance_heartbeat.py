"""Heartbeat timing regressions from the real GCP slot-boundary failure."""

import copy

import pytest

from scripts.maintenance_supervisor import pulse
from tests.test_scripts.test_maintenance_cloud_adapter import bundle as bundle


def heartbeat(adapter, at, **changes):
    return {
        "scope_sha256": adapter.scope_sha,
        "supervisor_id": adapter.scope["supervisor_id"],
        "at": at,
        **changes,
    }


def test_lookup_refreshes_slot_after_recorded_rpc_crosses_boundary(bundle):
    adapter, _, _, clock, _ = bundle
    base = int(clock.time() // 5) * 5 + 20
    clock.value = base + 4.784737
    slot = int(base // 5)
    reads = []

    class State:
        def get(self, name):
            reads.append(name)
            if name == f"heartbeat-{slot}.json":
                clock.value = base + 5.224206
                return None
            clock.value = base + 5.671154
            if name == f"heartbeat-{slot + 1}.json":
                return heartbeat(adapter, base + 5)
            if name == f"heartbeat-{slot - 1}.json":
                return heartbeat(adapter, base - 5)
            return None

    adapter.state = State()
    adapter.require_live_supervisor()
    assert reads == [f"heartbeat-{slot}.json", f"heartbeat-{slot + 1}.json"]


def test_pulse_records_actual_time_and_is_idempotent_within_slot(bundle):
    adapter, _, _, clock, _ = bundle
    clock.value = int(clock.time() // 5) * 5 + 23.8
    name = f"heartbeat-{int(clock.time() // 5)}.json"
    pulse(adapter, adapter.scope["supervisor_id"], "heartbeat")
    first = copy.deepcopy(adapter.state.get(name))
    assert first["at"] == clock.time()
    clock.value += 0.1
    pulse(adapter, adapter.scope["supervisor_id"], "heartbeat")
    assert adapter.state.get(name) == first


@pytest.mark.parametrize("change", ["scope", "identity", "future", "slot", "extra", "boolean"])
def test_pulse_cannot_adopt_foreign_or_malformed_existing_record(bundle, change):
    adapter, _, _, clock, _ = bundle
    clock.value = int(clock.time() // 5) * 5 + 23.8
    name = f"heartbeat-{int(clock.time() // 5)}.json"
    record = heartbeat(adapter, clock.time())
    if change == "scope":
        record["scope_sha256"] = "foreign"
    elif change == "identity":
        record["supervisor_id"] = "foreign"
    elif change == "future":
        record["at"] += 0.1
    elif change == "slot":
        record["at"] -= 10
    elif change == "extra":
        record["unexpected"] = True
    else:
        record["at"] = True
    adapter.state.create(name, record)
    with pytest.raises(ValueError, match="another execution or time"):
        pulse(adapter, adapter.scope["supervisor_id"], "heartbeat")
    assert adapter.state.get(name) == record


def test_full_ten_second_age_is_searchable_across_two_slot_boundaries(bundle):
    adapter, _, _, clock, _ = bundle
    base = int(clock.time() // 5) * 5 + 20
    clock.value = base + 3.8
    pulse(adapter, adapter.scope["supervisor_id"], "heartbeat")
    clock.value = base + 13.7
    adapter.require_live_supervisor()
    clock.value = base + 13.9
    with pytest.raises(RuntimeError, match="heartbeat"):
        adapter.require_live_supervisor()


@pytest.mark.parametrize("change", ["scope", "identity", "future", "expired"])
def test_exact_scope_identity_and_ten_second_limit_stay_required(bundle, change):
    adapter, _, _, clock, _ = bundle
    record = heartbeat(adapter, clock.time())
    if change == "scope":
        record["scope_sha256"] = "foreign"
    elif change == "identity":
        record["supervisor_id"] = "foreign"
    elif change == "future":
        record["at"] += 0.1
    else:
        record["at"] -= 10.1

    class State:
        def get(self, name):
            return record

    adapter.state = State()
    with pytest.raises(RuntimeError, match="heartbeat"):
        adapter.require_live_supervisor()


def test_slow_lookup_cannot_extend_its_budget_even_with_fresh_reply(bundle):
    adapter, _, _, clock, _ = bundle

    class State:
        def get(self, name):
            clock.value += 6
            return heartbeat(adapter, clock.time() - 0.1)

    adapter.state = State()
    with pytest.raises(RuntimeError, match="heartbeat"):
        adapter.require_live_supervisor()


def test_read_latency_cannot_consume_the_mutation_request_reserve(bundle):
    adapter, _, _, clock, _ = bundle
    adapter.end = clock.time() + 30.1

    class State:
        def get(self, name):
            if name == "abort.json":
                clock.value += 0.2
                return None
            return heartbeat(adapter, clock.time())

    adapter.state = State()
    with pytest.raises(RuntimeError, match="full request reserve"):
        adapter.mutation_allowed()
