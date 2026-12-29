# M4 checkpoint

Chunked migration with hash chained checkpoints, export and resume across the chunk boundary, merkle root, and balance reconciliation.

Replay with `python3 eval_logs/replay_milestones.py` in a tree where the reference patch is applied. The probe records and expected summary live in `checkpoint.json` beside this file.
