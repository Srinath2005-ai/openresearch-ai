# Tests

Use:
- `unit/` for isolated functions and schemas;
- `integration/` for subsystem boundaries;
- `workflow/` for multi-step execution and recovery;
- `security/` for permission, sandbox, and abuse-resistance tests;
- `benchmark/` for reproducible benchmark evaluation.

Tests must not silently download large datasets or invoke paid/cloud compute.
