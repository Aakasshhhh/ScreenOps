# SOP-K8S-06: Kubernetes Pod ImagePullBackOff and CrashLoopBackOff Remediation

- **Runbook ID:** `SOP-K8S-06`
- **Access Level:** `employee`
- **Applies To:** `kubectl`, `Kubernetes Pod`, `ImagePullBackOff`, `ErrImagePull`, `CrashLoopBackOff`, `OOMKilled`

## Overview

This Standard Operating Procedure covers standard self-service triage for Kubernetes pods stuck in `ImagePullBackOff`, `ErrImagePull`, or `CrashLoopBackOff` in development and staging namespaces.

## Symptoms & Error Signatures

- Pod status shows `ImagePullBackOff` or `ErrImagePull` during container image pull.
- Pod status shows `CrashLoopBackOff` or `Back-off restarting failed container` shortly after startup.
- `kubectl describe pod` reports `Failed to pull image`, `rpc error: code = Unknown desc = Error response from daemon`, or `OOMKilled` / exit code `1` or `137`.

## Diagnostic & Remediation Steps

1. Inspect pod status, recent events, and container restart counts in the target namespace (`kubectl get pods -n <namespace>`).
2. Review the `Events` section and `Last State` termination reason for the failing container (`kubectl describe pod <pod-name> -n <namespace>`).
3. For `ImagePullBackOff` or `ErrImagePull`: verify the image name, tag, and registry pull secret (`imagePullSecrets`), confirm registry reachability, and ensure the image tag exists in the registry.
4. For `CrashLoopBackOff`: inspect application logs from the previous terminated container (`kubectl logs <pod-name> -n <namespace> --previous`) to identify missing environment variables, invalid configuration, startup exceptions, or memory limits (`OOMKilled`).
5. Apply the corrected manifest or deployment update and confirm the pod reaches `Running` and `Ready` (`1/1` or `2/2`) with zero new restarts.

## Safe Diagnostic Commands

```bash
kubectl get pods -n <namespace>
kubectl describe pod <pod-name> -n <namespace>
kubectl logs <pod-name> -n <namespace> --previous
```

## Escalation Criteria

Escalate to `it_support` if the issue involves cluster control-plane or `kube-system` components, node disk/kubelet corruption, private registry IAM/OIDC trust changes, or persistent `OOMKilled` failures requiring cluster quota increases.