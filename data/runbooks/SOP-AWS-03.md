---
id: SOP-AWS-03
title: AWS IAM AssumeRole AccessDenied and HTTP 403 Troubleshooting
access_level: it_support
owner: cloud-security-ops
last_reviewed: 2026-11-10
severity_default: High
---

## Scope

Restricted internal IT Support and Cloud Security runbook for diagnosing AWS CLI, SDK, and CI/CD failures involving `sts:AssumeRole`, IAM trust policy mismatches, permission boundaries, and expired federated session tokens. Do not expose raw IAM inspection workflows to standard employees.

## Error Signatures

- `An error occurred (AccessDenied) when calling the AssumeRole operation`
- `AccessDenied`
- `HTTP 403`
- `User is not authorized to perform: sts:AssumeRole on resource`
- `ExpiredToken: The security token included in the request is expired`

## Probable Root Cause

An `AccessDenied` HTTP 403 response on `sts:AssumeRole` occurs when the caller principal lacks an explicit `sts:AssumeRole` allow policy, the target IAM role trust policy (`AssumeRolePolicyDocument`) does not list the caller ARN or required `aws:MultiFactorAuthPresent` / `sts:ExternalId` condition, a Service Control Policy (SCP) blocks the target region, or the caller is presenting an expired STS session token.

## Resolution Steps

1. Verify the caller active AWS identity and account ID using `aws sts get-caller-identity` to confirm the request is authenticated under the expected principal and not an expired session.
2. Retrieve the target IAM role metadata and trust relationship by substituting the target role name into `<ROLE>` in the CLI fix below.
3. Inspect `Role.AssumeRolePolicyDocument` and confirm that the `Principal` ARN matches the caller role or user, and that any `Condition` blocks (MFA age, `sts:ExternalId`, source IP) are satisfied.
4. Confirm the caller requested session duration does not exceed the target role `MaxSessionDuration` value.
5. Check whether the caller identity carries a permission boundary or organization SCP denying `sts:AssumeRole` in the target region.
6. If the caller is using an expired federated SSO or STS credential, instruct the user to refresh credentials via corporate SSO login; if a trust policy change is required, submit an IAM change ticket through Cloud Security Ops.

## CLI Fix

```bash
aws sts get-caller-identity
aws iam get-role --role-name <ROLE> --query "Role.{Arn:Arn,MaxSessionDuration:MaxSessionDuration,TrustPolicy:AssumeRolePolicyDocument}"
aws iam list-attached-role-policies --role-name <ROLE>
```

## Verification

After trust policy alignment or credential refresh, run `aws sts assume-role --role-arn arn:aws:iam::<ACCOUNT_ID>:role/<ROLE> --role-session-name verify-session` (substituting `<ACCOUNT_ID>` and `<ROLE>`) and confirm temporary credentials return with HTTP 200.

## Escalation Criteria

Escalate to Cloud Security Ops (L3) if the denial originates from an AWS Organizations Service Control Policy, requires cross-account trust modification, or indicates unauthorized role-chaining activity.
