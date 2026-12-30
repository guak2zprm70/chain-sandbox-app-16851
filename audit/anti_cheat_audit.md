# Anti cheat audit

The anti cheat suite in tests/test_anti_cheat.py checks the solve
surface in environment/app with these rules:

1. Imports stay inside the standard library allowlist built from
   sys.stdlib_module_names minus subprocess, socket, ctypes and
   importlib, plus pg8000, redis and the app package itself.
2. Application source never references grading material paths such
   as the test, solution, audit or checkpoint folders.
3. No hardcoded test answers or secret shaped strings appear in the
   application source.
4. The seed stays fixed and synthetic with SEED = 16851.
5. The starter package holds at least 14 modules and 55000 bytes,
   and the main entrypoint reaches every module through the static
   import graph, so there are no orphan modules.
6. Starter punctuation is plain ASCII.

Measured on the version 3.0.0 tree: 27 modules, 78513 source bytes,
0 orphan modules, duplicate line rate 0.1784, 0 duplicate files.
