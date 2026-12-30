# M4 checkpoint

Chunked migration with hash chained checkpoints, export and resume across the chunk boundary, merkle root, and balance reconciliation.

Replay with `sh checkpoints/m4/verify.sh` in a tree where the reference patch is applied, or replay all four with `python3 audit/replay_milestones.py`. The probe records and expected summary live in `checkpoint.json` beside this file.
