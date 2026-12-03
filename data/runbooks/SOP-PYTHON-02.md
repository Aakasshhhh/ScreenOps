---
id: SOP-PYTHON-02
title: PyTorch CUDA Out of Memory Recovery on Local GPU Workstations
access_level: employee
owner: ml-infrastructure
last_reviewed: 2026-11-05
severity_default: Medium
---

## Scope

Applies to local Python and PyTorch training or inference workloads running on NVIDIA GPUs (including 4GB to 8GB laptop GPUs such as the RTX 2050) that terminate due to VRAM exhaustion or allocator fragmentation.

## Error Signatures

- `torch.cuda.OutOfMemoryError: CUDA out of memory`
- `CUDA_OUT_OF_MEMORY`
- `RuntimeError: CUDA out of memory. Tried to allocate`
- `Reserved memory is large but unallocated`
- `See documentation for Memory Management and PYTORCH_CUDA_ALLOC_CONF`

## Probable Root Cause

The active PyTorch process requested a tensor allocation that exceeds available GPU VRAM. On 4GB to 8GB workstations, this typically happens when batch size is too large, fp32 weights and optimizer states fill VRAM, stale Python or Jupyter kernels retain GPU memory from prior runs, or CUDA caching allocator fragmentation prevents contiguous allocation.

## Resolution Steps

1. Run `nvidia-smi` to inspect total VRAM usage and identify any orphaned Python or Jupyter processes holding GPU memory. Close unneeded notebooks or training runs before retrying.
2. Enable expandable CUDA memory segments by setting the environment variable `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` prior to launching Python.
3. Reduce the training or inference `batch_size` by half and compensate during training with gradient accumulation (`gradient_accumulation_steps`) so effective batch size stays constant.
4. Enable automatic mixed precision (`torch.amp.autocast("cuda", dtype=torch.float16)`) and gradient checkpointing on transformer or vision backbones.
5. Wrap evaluation loops in `with torch.no_grad():` and call `torch.cuda.empty_cache()` between distinct stages to release unused cached blocks back to the CUDA driver.

## CLI Fix

```bash
nvidia-smi
set PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
python -c "import torch; torch.cuda.empty_cache(); print(torch.cuda.mem_get_info())"
```

## Verification

Re-run the script with reduced batch size and `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`. Monitor `nvidia-smi` across at least 10 steps to confirm peak memory remains below 90 percent of total VRAM without allocator errors.

## Escalation Criteria

Escalate to IT Support if `nvidia-smi` fails to communicate with the NVIDIA driver, reports ECC hardware errors, or if the workload legitimately requires more VRAM than local hardware provides and needs cloud GPU quota provisioning.
