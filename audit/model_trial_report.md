# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gpt-6.3-astra` via OpenAI Codex CLI `--json`) inside a physically isolated clean-room workspace containing only the starter source tree and task environment. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_M1 | gpt-6.3-astra | 17754 / 97 | 5.627 s | edited 0 file(s) |
| 2 | blind_model_attempt_M2 | gpt-6.3-astra | 18936 / 3813 | 81.006 s | edited 3 file(s) |
| 3 | blind_model_attempt_M3 | gpt-6.3-astra | 18025 / 698 | 17.786 s | edited 1 file(s) |
| 4 | blind_model_attempt_M4 | gpt-6.3-astra | 20863 / 107 | 5.854 s | edited 0 file(s) |
| 5 | blind_model_live_grading | gpt-6.3-astra (cumulative clean-room diff) | 0 / 0 | 32.317 s | exit 1; Ran 79 tests in 1.839s | FAILED (failures=20, errors=4) |

## Calibration Summary

- Total API-metered tokens consumed: `75578` input tokens, `4715` output tokens.
- Distinct files modified autonomously by the blind model: `4` (`environment/app/addresses.py, environment/app/checkpoint.py, environment/app/nonce.py, environment/app/settlement.py`).
- Complete unified diff preserved in `audit/model_trial_diff.patch` (`16723` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 1` (`exit 1; Ran 79 tests in 1.839s | FAILED (failures=20, errors=4)`).
