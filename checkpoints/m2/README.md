# M2 checkpoint

Finality depth gate, orphaned fork exclusion, and exact duplicate counting without consuming a second nonce.

Replay with `sh checkpoints/m2/verify.sh` in a tree where the reference patch is applied, or replay all four with `python3 audit/replay_milestones.py`. The probe records and expected summary live in `checkpoint.json` beside this file.
