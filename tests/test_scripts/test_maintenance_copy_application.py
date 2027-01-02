"""Production configuration never crosses into the disposable application model."""

import copy
import json

import pytest

from scripts import maintenance_copy_application as app

PREFIX = "jarvis-forward-1234abcd"
PASSWORD = "a" * 64


def compiled(role="control"):
    retained = {
        "services": {
            k: {"image": "old", "command": v, "environment": {"PROD_SECRET": "DO-NOT-EXPORT"}}
            for k, v in app.COMMANDS[role].items()
        }
    }
    return app.compile_application(
        role,
        retained,
        PREFIX,
        PASSWORD,
        "/mnt/jarvis-notebooks/." + PREFIX if role == "notebook" else None,
    )


@pytest.mark.parametrize("role", app.COMMANDS)
def test_actual_role_entrypoints_use_only_task_fixtures(role):
    value = compiled(role)
    proof = app.validate_application(role, value, PREFIX, PASSWORD)
    assert proof["fixture_environment_only"] and proof["network_internal"]
    assert not proof["original_configuration_used"] and not proof["original_database_migration"]
    assert "DO-NOT-EXPORT" not in json.dumps(value)
    for name, command in app.COMMANDS[role].items():
        assert value["services"][name]["command"] == command
        assert value["services"][name]["image"] == app.APP_IMAGE
    assert PASSWORD not in json.dumps(proof)


@pytest.mark.parametrize(
    "drift",
    [
        "image",
        "command",
        "environment",
        "secret",
        "mount",
        "extra_mount",
        "port",
        "missing_port",
        "network",
        "network_mode",
        "restart",
        "pull",
        "capability",
        "security",
        "privileged",
        "device",
        "socket",
        "env_file",
        "build",
        "extra_service",
        "missing_service",
        "missing_network",
        "name",
        "database_image",
        "database_mount",
        "database_password",
        "external_dns",
        "missing_init",
        "unbounded_logs",
    ],
)
def test_drift_cannot_become_an_activation_plan(drift):
    value = compiled()
    service = value["services"]["api-server"]
    if drift == "image":
        service["image"] = "old-vulnerable-image"
    elif drift == "command":
        service["command"] = ["sh", "-c", "unsafe"]
    elif drift == "environment":
        service["environment"]["RP_ENV"] = "prod"
    elif drift == "secret":
        service["environment"]["AIRFLOW__DATABASE__SQL_ALCHEMY_CONN_SECRET"] = "production"
    elif drift == "mount":
        service["volumes"] = [{"type": "bind", "source": "/opt/research/control", "target": "/app"}]
    elif drift == "extra_mount":
        service["volumes"] = []
    elif drift == "port":
        service["ports"] = ["0.0.0.0:8080:8080"]
    elif drift == "missing_port":
        service["ports"] = []
    elif drift == "network":
        value["networks"]["default"]["internal"] = False
    elif drift == "network_mode":
        service["network_mode"] = "host"
    elif drift == "restart":
        service["restart"] = "always"
    elif drift == "pull":
        service["pull_policy"] = "always"
    elif drift == "capability":
        service["cap_add"] = ["SYS_ADMIN"]
    elif drift == "security":
        service["security_opt"] = []
    elif drift == "privileged":
        service["privileged"] = True
    elif drift == "device":
        service["devices"] = ["/dev/sda:/dev/sda"]
    elif drift == "socket":
        service["volumes"] = [{"source": "/var/run/docker.sock", "target": "/var/run/docker.sock"}]
    elif drift == "env_file":
        service["env_file"] = ["runtime.env"]
    elif drift == "build":
        service["build"] = "."
    elif drift == "extra_service":
        value["services"]["extra"] = copy.deepcopy(service)
    elif drift == "missing_service":
        value["services"].pop("scheduler")
    elif drift == "missing_network":
        value["networks"] = {}
    elif drift == "name":
        value["name"] = "production"
    elif drift == "database_image":
        value["services"]["copy-db"]["image"] = "postgres:16"
    elif drift == "database_mount":
        value["services"]["copy-db"]["volumes"] = ["old:/var/lib/postgresql/data"]
    elif drift == "database_password":
        value["services"]["copy-db"]["environment"]["POSTGRES_PASSWORD"] = "old"
    elif drift == "external_dns":
        service["dns"] = ["8.8.8.8"]
    elif drift == "missing_init":
        service.pop("init")
    elif drift == "unbounded_logs":
        service["logging"] = {"driver": "json-file"}
    with pytest.raises(ValueError):
        app.validate_application("control", value, PREFIX, PASSWORD)


@pytest.mark.parametrize(
    "path",
    [
        None,
        "/mnt/jarvis-notebooks",
        "/original-data",
        "/var/lib/docker",
        "/mnt/jarvis-notebooks/../original",
    ],
)
def test_notebook_requires_a_new_directory_on_the_measured_data_copy(path):
    retained = {"services": {"jupyter": {"command": ["jupyter"]}}}
    with pytest.raises(ValueError):
        app.compile_application("notebook", retained, PREFIX, PASSWORD, path)


def test_unexpected_retained_entrypoint_blocks_compilation():
    retained = {"services": {"feed": {"command": ["python", "unknown.py"]}}}
    with pytest.raises(ValueError):
        app.compile_application("feed", retained, PREFIX, PASSWORD)
