# M3 checkpoint

Per sender nonce sequence with replay and gap rejection, frozen counterparty rejection, and the retired denomination gate.

Replay with `sh checkpoints/m3/verify.sh` in a tree where the reference patch is applied, or replay all four with `python3 audit/replay_milestones.py`. The probe records and expected summary live in `checkpoint.json` beside this file.
