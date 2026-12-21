"""Explicit two-host EFS sharing, native IAM denial and backup-restore qualification.

Prepare a synthetic canary, then take/restore a backup using the normal approved
recovery procedure. Verify against that completed restore job on a third host.
Only the uniquely named canary is read/written; no notebook content is collected.
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import time
import uuid
from pathlib import Path

# Sent through SSM to approved hosts. Never interpolate shell source from config.
AGENT = r"""
import hashlib,json,os,pathlib,subprocess,sys,tempfile
r=json.loads(sys.argv[1]); root=pathlib.Path('/mnt/jarvis-notebooks')
image=json.loads(pathlib.Path('/etc/jarvis/efs-image.json').read_text())
assert image['package_sha256']==r['package_sha256']
if r['operation']=='denied':
    with tempfile.TemporaryDirectory(prefix='jarvis-efs-denial-') as mount:
        command=['timeout','60','mount','-t','efs','-o',
                 'tls,iam,accesspoint='+r['access_point'],r['filesystem']+':/',mount]
        result=subprocess.run(command,capture_output=True,text=True)
        if result.returncode==0:
            subprocess.run(['umount',mount],check=True)
            raise RuntimeError('forbidden EFS mount succeeded')
        message=(result.stdout+result.stderr).lower().replace(' ','')
        assert any(word in message for word in ('accessdenied','permissiondenied','notauthorized'))
        print(json.dumps({'denied':True,'package_sha256':image['package_sha256']}))
else:
    result=json.loads(subprocess.check_output(['findmnt','--json','--target',str(root),
                                               '--output','SOURCE,FSTYPE,OPTIONS']))
    mounted=result['filesystems'][0]; assert mounted['fstype'] in ('nfs','nfs4')
    fstab=pathlib.Path('/etc/fstab').read_text()
    assert any(r['filesystem'] in line and ('accesspoint='+r['access_point']) in line
               and 'tls' in line and 'iam' in line for line in fstab.splitlines()
               if line.strip() and not line.lstrip().startswith('#'))
    destination=root/r.get('subdirectory','')/('.jarvis-research-probe-'+r['probe']+'.json')
    assert destination.resolve().is_relative_to(root.resolve())
    content=json.dumps({'probe':r['probe'],'schema_version':1},sort_keys=True).encode()
    if r['operation']=='write':
        with destination.open('xb') as handle:
            handle.write(content);handle.flush();os.fsync(handle.fileno())
    assert destination.read_bytes()==content
    print(json.dumps({'sha256':hashlib.sha256(content).hexdigest(),
                      'package_sha256':image['package_sha256'],'mounted':True}))
"""


class Qualification:
    def __init__(self, config: dict, ssm, ec2, backup):
        self.config, self.ssm, self.ec2, self.backup = config, ssm, ec2, backup
        for field, pattern in (
            ("filesystem", r"fs-[0-9a-f]+"),
            ("access_point", r"fsap-[0-9a-f]+"),
            ("source_instance", r"i-[0-9a-f]+"),
            ("peer_instance", r"i-[0-9a-f]+"),
            ("denied_instance", r"i-[0-9a-f]+"),
            ("package_sha256", r"[0-9a-f]{64}"),
        ):
            if not re.fullmatch(pattern, config.get(field, "")):
                raise ValueError("qualification requires exact approved resource identifiers")
        if (
            len(
                {config[field] for field in ("source_instance", "peer_instance", "denied_instance")}
            )
            != 3
        ):
            raise ValueError("sharing and denied-access proof require distinct hosts")

    def execute(self, instance: str, request: dict) -> dict:
        command = "python3 -c " + shlex.quote(AGENT) + " " + shlex.quote(json.dumps(request))
        command_id = self.ssm.send_command(
            InstanceIds=[instance],
            DocumentName="AWS-RunShellScript",
            Parameters={"commands": [command], "executionTimeout": ["90"]},
            TimeoutSeconds=120,
        )["Command"]["CommandId"]
        deadline = time.monotonic() + 150
        while time.monotonic() < deadline:
            try:
                result = self.ssm.get_command_invocation(CommandId=command_id, InstanceId=instance)
            except self.ssm.exceptions.InvocationDoesNotExist:
                time.sleep(1)
                continue
            if result["Status"] == "Success":
                return json.loads(result["StandardOutputContent"])
            if result["Status"] in ("Failed", "Cancelled", "TimedOut", "Cancelling"):
                raise RuntimeError("storage host check failed; inspect its private SSM logs")
            time.sleep(1)
        raise RuntimeError("storage host check exceeded its deadline")

    def prepare(self) -> dict:
        c = self.config
        reservations = self.ec2.describe_instances(
            InstanceIds=[c["source_instance"], c["peer_instance"], c["denied_instance"]]
        )["Reservations"]
        tags = {
            instance["InstanceId"]: {tag["Key"]: tag["Value"] for tag in instance.get("Tags", [])}
            for reservation in reservations
            for instance in reservation["Instances"]
        }
        if any(
            tags[instance].get("Environment") not in {"dev", "stage", "prod"}
            for instance in (c["source_instance"], c["peer_instance"], c["denied_instance"])
        ):
            raise ValueError("host environment tags are required")
        if (
            tags[c["source_instance"]].get("Environment") != c["environment"]
            or tags[c["peer_instance"]].get("Environment") != c["environment"]
            or tags[c["denied_instance"]].get("Environment") == c["environment"]
        ):
            raise ValueError("host environment evidence is missing or not isolated")
        probe = uuid.uuid4().hex
        request = {
            "operation": "write",
            "filesystem": c["filesystem"],
            "access_point": c["access_point"],
            "package_sha256": c["package_sha256"],
            "probe": probe,
        }
        written = self.execute(c["source_instance"], request)
        shared = self.execute(c["peer_instance"], request | {"operation": "read"})
        if not written.get("mounted") or shared.get("sha256") != written.get("sha256"):
            raise RuntimeError("independent hosts did not observe identical canary bytes")
        denial = self.execute(c["denied_instance"], request | {"operation": "denied"})
        if denial.get("denied") is not True:
            raise RuntimeError("native EFS permission denial was not established")
        return {
            "schema_version": 1,
            "probe": probe,
            "phase": "prepared",
            "canary_sha256": written["sha256"],
            "configuration": c,
            "multi_host_shared": True,
            "cross_environment_denied": True,
        }

    def verify_restore(
        self,
        receipt: dict,
        restore_job: str,
        restored_instance: str,
        restored_filesystem: str,
        restored_access_point: str,
        subdirectory: str,
    ) -> dict:
        if not re.fullmatch(r"[A-Za-z0-9_.-]*", subdirectory) or subdirectory in (".", ".."):
            raise ValueError("restore subdirectory must be a single safe path component")
        if restored_instance in {self.config[key] for key in ("source_instance", "peer_instance")}:
            raise ValueError("restore must use an independent replacement host")
        for value, pattern in (
            (restored_instance, r"i-[0-9a-f]+"),
            (restored_filesystem, r"fs-[0-9a-f]+"),
            (restored_access_point, r"fsap-[0-9a-f]+"),
        ):
            if not re.fullmatch(pattern, value):
                raise ValueError("invalid restored resource identity")
        if restored_filesystem == self.config["filesystem"]:
            raise ValueError("restore must create an independent file system")
        job = self.backup.describe_restore_job(RestoreJobId=restore_job)
        if job["Status"] != "COMPLETED" or not job["CreatedResourceArn"].endswith(
            "/" + restored_filesystem
        ):
            raise RuntimeError("restore job did not create the declared file system")
        metadata = self.backup.get_recovery_point_restore_metadata(
            BackupVaultName=self.config["backup_vault"], RecoveryPointArn=job["RecoveryPointArn"]
        )["RestoreMetadata"]
        if metadata.get("file-system-id") != self.config["filesystem"]:
            raise RuntimeError("backup metadata does not identify the original file system")
        restored = self.execute(
            restored_instance,
            {
                "operation": "read",
                "filesystem": restored_filesystem,
                "access_point": restored_access_point,
                "probe": receipt["probe"],
                "subdirectory": subdirectory,
                "package_sha256": self.config["package_sha256"],
            },
        )
        if restored.get("sha256") != receipt["canary_sha256"] or not restored.get("mounted"):
            raise RuntimeError("replacement host did not recover the original canary")
        return receipt | {
            "phase": "verified",
            "restore_job": restore_job,
            "restored_filesystem": restored_filesystem,
            "replacement_host_verified": True,
        }


def main() -> None:
    import boto3

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["prepare", "verify"])
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--restore-job")
    parser.add_argument("--restored-instance")
    parser.add_argument("--restored-filesystem")
    parser.add_argument("--restored-access-point")
    parser.add_argument("--restore-subdirectory", default="")
    args = parser.parse_args()
    config = json.loads(args.configuration.read_text())
    qualification = Qualification(
        config,
        boto3.client("ssm", region_name=config["region"]),
        boto3.client("ec2", region_name=config["region"]),
        boto3.client("backup", region_name=config["region"]),
    )
    if args.phase == "prepare":
        if args.receipt.exists():
            parser.error("prepare receipt already exists")
        report = qualification.prepare()
    else:
        receipt = json.loads(args.receipt.read_text())
        if receipt["configuration"] != config:
            parser.error("qualification configuration changed")
        report = qualification.verify_restore(
            receipt,
            args.restore_job,
            args.restored_instance,
            args.restored_filesystem,
            args.restored_access_point,
            args.restore_subdirectory,
        )
    args.receipt.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    args.receipt.touch(mode=0o600, exist_ok=True)
    args.receipt.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
