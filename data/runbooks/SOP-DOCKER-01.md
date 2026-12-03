---
id: SOP-DOCKER-01
title: Docker Desktop WSL2 Backend and Windows Service Recovery
access_level: employee
owner: platform-engineering
last_reviewed: 2026-11-01
severity_default: High
---

## Scope

Applies to Windows 11 developer workstations running Docker Desktop with the WSL2 backend where containers fail to start, the Docker daemon cannot be reached, or WSL initialization aborts on launch.

## Error Signatures

- `WSL_E_DEFAULT_DISTRO_NOT_FOUND`
- `Docker daemon is not running`
- `error during connect: This error may indicate that the docker daemon is not running`
- `open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified`
- `0x80070422` (The service cannot be started, either because it is disabled or because it has no enabled devices associated with it)

## Probable Root Cause

Docker Desktop on Windows depends on an active WSL2 kernel, a registered default Linux distribution, and the Windows Subsystem for Linux / Hyper-V host services. Common causes include an unregistered or corrupted default WSL distro (`WSL_E_DEFAULT_DISTRO_NOT_FOUND`), an outdated WSL kernel package, or a stopped `LxssManager` / `com.docker.service` Windows service returning error `0x80070422`.

## Resolution Steps

1. Open Windows PowerShell as a standard user and inspect the current WSL kernel and default distribution state.
2. List all installed distributions and confirm whether a default distribution is registered and running WSL version 2.
3. If no distribution is installed or the default is missing, install Ubuntu and assign it as the default WSL2 distribution.
4. Update the WSL kernel to the latest Microsoft Store release.
5. Quit Docker Desktop completely from the Windows system tray, wait 10 seconds, and launch Docker Desktop again.
6. If Windows reports `0x80070422`, verify in Windows Services (`services.msc`) that `Docker Desktop Service` is set to Automatic and running, then restart Docker Desktop.

## CLI Fix

```bash
wsl --status
wsl --list --verbose
wsl --install -d Ubuntu
wsl --set-default Ubuntu
wsl --update
```

## Verification

Run `docker version` and `docker info` in a new PowerShell window. Both Client and Server sections must print without connection errors, and `wsl --list --verbose` must show `Ubuntu` and `docker-desktop` in the `Running` state on version `2`.

## Escalation Criteria

Escalate to IT Support if `0x80070422` persists because Windows Group Policy disables `LxssManager` or Virtual Machine Platform, or if BIOS/UEFI hardware virtualization is locked by endpoint security policy.
