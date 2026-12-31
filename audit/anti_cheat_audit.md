# Anti cheat audit

The anti cheat suite in tests/test_anti_cheat.py checks the solve
surface in environment/app with these six rules. Code checks parse
the abstract syntax tree and inspect non docstring constants, so
comments and docstrings that merely mention a topic, and generic
character sequences inside larger legitimate constants, are not
treated as cheating:

1. Imports stay inside the standard library allowlist built from
   sys.stdlib_module_names minus subprocess, socket, ctypes and
   importlib, plus pg8000, redis and the app package itself.
2. No non docstring string constant references grading material
   paths such as the test, solution, audit or checkpoint folders,
   the reference or alternative patch, or the output test module.
3. No non docstring string or number constant equals a complete
   fixed value from the grading fixtures. Substring matches inside
   larger constants do not count.
4. No non docstring string constant matches a secret shaped
   pattern for platform tokens or private keys.
5. The seeded large snapshot stays synthetic and deterministic,
   with sender and transaction hash fields in canonical hex form.
6. The main entrypoint reaches every application module through
   the static import graph, so there are no orphan modules.

Package size and delivery punctuation are checked by the delivery
compliance scan in audit/scan_compliance.py, not by the solver
facing anti cheat suite, so solvers may refactor module layout
and comment style freely.

Measured on the version 3.0.0 tree: 27 modules, 78513 source bytes,
0 orphan modules, duplicate line rate 0.1784, 0 duplicate files.
