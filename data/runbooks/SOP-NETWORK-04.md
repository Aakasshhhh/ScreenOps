---
id: SOP-NETWORK-04
title: Corporate VPN Connected with Internal DNS Resolution Failures
access_level: employee
owner: network-operations
last_reviewed: 2026-11-08
severity_default: Medium
---

## Scope

Applies to remote Windows 11 endpoints where the corporate VPN tunnel reports Connected, public internet access may still work, but internal hosts, Git servers, or dashboards fail DNS resolution.

## Error Signatures

- `DNS_PROBE_FINISHED_NXDOMAIN`
- `Could not resolve host`
- `ERR_NAME_NOT_RESOLVED`
- `curl: (6) Could not resolve host`
- `Ping request could not find host`

## Probable Root Cause

Windows caches stale negative DNS responses from the local ISP resolver before the VPN tunnel establishes, or the VPN client assigns a lower interface metric to the virtual tunnel adapter than to Wi-Fi/Ethernet, causing internal domain queries to bypass corporate DNS servers. Switching between full-tunnel and split-tunnel profiles without flushing the resolver cache also triggers `DNS_PROBE_FINISHED_NXDOMAIN`.

## Resolution Steps

1. Flush the local Windows DNS resolver cache to clear stale negative (`NXDOMAIN`) entries.
2. Inspect active network adapter configuration with `ipconfig /all` and confirm the VPN virtual adapter displays corporate DNS server IP addresses and search suffixes.
3. Query the internal DNS server directly with `nslookup`, replacing `<HOST>` with the internal hostname (for example `gitlab.internal.corp`) and `<INTERNAL_DNS>` with the DNS IP shown under the VPN adapter in `ipconfig /all`.
4. Disconnect the VPN client completely, wait 10 seconds, select the `Corporate Split-Tunnel` profile, and reconnect.
5. Re-run `ipconfig /flushdns` after the tunnel reconnects and retry the browser or CLI request.

## CLI Fix

```bash
ipconfig /flushdns
ipconfig /all
nslookup <HOST> <INTERNAL_DNS>
```

## Verification

`nslookup <HOST> <INTERNAL_DNS>` returns a valid private RFC 1918 IP address (`10.x.x.x` or `172.16.x.x`), and opening `https://<HOST>` loads without `DNS_PROBE_FINISHED_NXDOMAIN` or `ERR_NAME_NOT_RESOLVED`.

## Escalation Criteria

Escalate to IT Support if `ipconfig /all` shows no DNS servers assigned to the VPN adapter after reconnecting, or if direct queries against `<INTERNAL_DNS>` time out across multiple internal hosts.
