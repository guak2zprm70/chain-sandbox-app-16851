# M1 checkpoint

Canonical amount parsing, address normalization, and the LEG to SETL conversion at four fifths with dust tracked in fifths.

Replay with `sh checkpoints/m1/verify.sh` in a tree where the reference patch is applied, or replay all four with `python3 audit/replay_milestones.py`. The probe records and expected summary live in `checkpoint.json` beside this file.
