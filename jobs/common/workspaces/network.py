"""Per-user Docker bridge with host-enforced allowlisted egress and no DNS fallback."""

from __future__ import annotations

import hashlib
import ipaddress
import subprocess
from urllib.parse import urlparse

from jobs.common.workspaces.models import HubConfig, WorkspaceError, WorkspacePolicy, WorkspaceUser
from jobs.common.workspaces.storage import command


class Networks:
    def __init__(self, client, config: HubConfig):
        self.client, self.config = client, config

    def hub_address(self):
        # The internal API binds an actual private Docker host interface, never
        # all interfaces. The public HTTPS frontend reaches the loopback proxy.
        config = self.client.networks.get("bridge").attrs["IPAM"]["Config"]
        if len(config) != 1:
            raise WorkspaceError("private Hub interface is ambiguous")
        address = ipaddress.IPv4Address(config[0]["Gateway"])
        if not address.is_private or address.is_loopback or address.is_link_local:
            raise WorkspaceError("private Hub interface is unavailable")
        return str(address)

    def name(self, user: WorkspaceUser):
        return (
            "jarvis-ws-"
            + hashlib.sha256((user.hub + "/" + user.username).encode()).hexdigest()[:20]
        )

    def ensure(self, user: WorkspaceUser, policy: WorkspacePolicy):
        name = self.name(user)
        existing = self.client.networks.list(names=[name])
        labels = {"jarvis.workspace.hub": user.hub, "jarvis.workspace.user": user.username}
        if existing:
            network = existing[0]
            if network.name != name or network.attrs.get("Labels") != labels:
                raise WorkspaceError("workspace network ownership mismatch")
        else:
            network = self.client.networks.create(
                name, driver="bridge", internal=False, enable_ipv6=False, labels=labels
            )
        network.reload()
        config = network.attrs["IPAM"]["Config"]
        if len(config) != 1 or network.attrs.get("EnableIPv6"):
            raise WorkspaceError("unsupported workspace network")
        subnet = str(ipaddress.IPv4Network(config[0]["Subnet"]))
        gateway = self.hub_address()
        chain = "JWS_" + hashlib.sha256(name.encode()).hexdigest()[:18]
        # Reconcile only this controller-owned chain. No global flush or broad ACCEPT.
        import subprocess

        def exists(args):
            return subprocess.run(args, capture_output=True, timeout=10).returncode == 0

        if not exists(["iptables", "-w", "5", "-S", chain]):
            command(["iptables", "-w", "5", "-N", chain])
        command(["iptables", "-w", "5", "-F", chain])
        command(
            [
                "iptables",
                "-w",
                "5",
                "-A",
                chain,
                "-m",
                "conntrack",
                "--ctstate",
                "ESTABLISHED,RELATED",
                "-j",
                "ACCEPT",
            ]
        )
        # Only the scoped Hub API and explicit sources are reachable from this subnet.
        command(
            [
                "iptables",
                "-w",
                "5",
                "-A",
                chain,
                "-p",
                "tcp",
                "-d",
                gateway,
                "--dport",
                str(self.config.api_port),
                "-j",
                "ACCEPT",
            ]
        )
        for endpoint in policy.egress:
            command(
                [
                    "iptables",
                    "-w",
                    "5",
                    "-A",
                    chain,
                    "-p",
                    "tcp",
                    "-m",
                    "conntrack",
                    "--ctorigdst",
                    endpoint.address,
                    "--ctorigdstport",
                    str(endpoint.port),
                    "-j",
                    "ACCEPT",
                ]
            )
        command(["iptables", "-w", "5", "-A", chain, "-j", "DROP"])
        for parent in ("DOCKER-USER", "INPUT"):
            args = ["iptables", "-w", "5", "-C", parent, "-s", subnet, "-j", chain]
            if not exists(args):
                command(["iptables", "-w", "5", "-I", parent, "1", "-s", subnet, "-j", chain])
        hosts = {x.hostname: x.address for x in policy.egress}
        hostname = urlparse(self.config.public_url).hostname
        if hostname is None:
            raise WorkspaceError("missing Hub hostname")
        if hostname in hosts and hosts[hostname] != gateway:
            raise WorkspaceError("Hub/source hostname conflict")
        hosts[hostname] = gateway
        return network, hosts

    def remove(self, user: WorkspaceUser):
        from docker.errors import NotFound

        name = self.name(user)
        chain = "JWS_" + hashlib.sha256(name.encode()).hexdigest()[:18]

        def present(args):
            result = subprocess.run(args, capture_output=True, timeout=10)
            if result.returncode not in {0, 1}:
                raise WorkspaceError("workspace network cleanup is unresolved")
            return result.returncode == 0

        try:
            network = self.client.networks.get(name)
        except NotFound:
            if present(["iptables", "-w", "5", "-S", chain]):
                raise WorkspaceError("workspace firewall cleanup is unresolved") from None
            return
        network.reload()
        if network.attrs.get("Labels") != {
            "jarvis.workspace.hub": user.hub,
            "jarvis.workspace.user": user.username,
        }:
            raise WorkspaceError("workspace network ownership mismatch")
        if network.attrs.get("Containers"):
            raise WorkspaceError("workspace network is still in use")
        subnet = network.attrs["IPAM"]["Config"][0]["Subnet"]
        for parent in ("DOCKER-USER", "INPUT"):
            if present(["iptables", "-w", "5", "-C", parent, "-s", subnet, "-j", chain]):
                command(["iptables", "-w", "5", "-D", parent, "-s", subnet, "-j", chain])
        if present(["iptables", "-w", "5", "-S", chain]):
            command(["iptables", "-w", "5", "-F", chain])
            command(["iptables", "-w", "5", "-X", chain])
        network.remove()
