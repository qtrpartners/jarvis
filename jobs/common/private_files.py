"""Native private files: POSIX modes and current-user Windows discretionary ACLs."""

from __future__ import annotations

import base64
import os
import platform
import stat
import subprocess
from pathlib import Path

# Static program only. Paths travel in a process environment value, so Unicode,
# quotes and shell punctuation cannot become PowerShell code.
_WINDOWS_ACL = r"""
$ErrorActionPreference = 'Stop'
$p = [Environment]::GetEnvironmentVariable('JARVIS_PRIVATE_PATH')
$mode = [Environment]::GetEnvironmentVariable('JARVIS_PRIVATE_MODE')
$me = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
$item = Get-Item -LiteralPath $p -Force
if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw 'reparse' }
if ($mode -eq 'restrict') {
  if ($item.PSIsContainer) {
    $acl = New-Object System.Security.AccessControl.DirectorySecurity
    $rule = New-Object System.Security.AccessControl.FileSystemAccessRule(
      $me, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow')
  } else {
    $acl = New-Object System.Security.AccessControl.FileSecurity
    $rule = New-Object System.Security.AccessControl.FileSystemAccessRule(
      $me, 'FullControl', 'Allow')
  }
  $acl.SetOwner($me)
  $acl.SetAccessRuleProtection($true, $false)
  $acl.AddAccessRule($rule)
  Set-Acl -LiteralPath $p -AclObject $acl
}
$acl = Get-Acl -LiteralPath $p
$owner = $acl.GetOwner([System.Security.Principal.SecurityIdentifier]).Value
if ($owner -ne $me.Value) { throw 'owner' }
$rules = $acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier])
if ($rules.Count -eq 0) { throw 'empty' }
foreach ($rule in $rules) {
  if ($rule.IdentityReference.Value -ne $me.Value -or $rule.AccessControlType -ne 'Allow') {
    throw 'grant'
  }
}
"""


def _windows(path: Path, mode: str) -> None:
    encoded = base64.b64encode(_WINDOWS_ACL.encode("utf-16-le")).decode()
    process_env = {
        key: value for key, value in os.environ.items() if key.casefold() != "psmodulepath"
    }
    # A PowerShell 7 parent can export its incompatible module search path to
    # Windows PowerShell 5. Let the chosen native executable load its own modules.
    process_env.update(JARVIS_PRIVATE_PATH=str(path), JARVIS_PRIVATE_MODE=mode)
    try:
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            env=process_env,
            capture_output=True,
            check=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        raise ValueError("private Windows file ACL is unavailable or invalid") from None


def secure_file(path: Path) -> None:
    if platform.system() == "Windows":
        _windows(path, "restrict")
    else:
        path.chmod(0o700 if path.is_dir() else 0o600)


def assert_private(path: Path) -> None:
    if platform.system() == "Windows":
        _windows(path, "verify")
    elif stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise ValueError("private file permissions are required")
