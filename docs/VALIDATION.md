# Validation boundaries

See README for commands. P1 original self-test and HTTP test passed. Five added dashboard tests and nine added ML tests passed. Two complete bounded synthetic ML runs produced identical governance report objects. No clinical source was read.

The original concurrent-writer probe produced an invalid chain despite successful writes. BEGIN IMMEDIATE now serializes writers; the 16-writer regression passes. Outcome labels formerly cast fractional values to integers; they now fail explicit binary validation. Exact dependencies were observed from the environment, not downloaded. No bytecode or files were written into original project folders. An initial new test harness leaked its own SQLite connection during cleanup; the harness now explicitly closes and commits, and the corrected suite passed. This was not a retained application defect.

The unrelated P0 self-test Windows failure, G2DA4 missing-fixture skip, and study-specific P2B remediation remain documented in the local assessment, not falsely counted as coverage of this package. No coverage percentage or scientific validity follows from these checks.
