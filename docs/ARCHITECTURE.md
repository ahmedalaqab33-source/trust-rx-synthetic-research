# Architecture

`demo/app.py` -> loopback HTTP -> bundled cases and p1_engine event-time rules -> explicit local SQLite audit DB. Dashboard output is illustrative and is not a trained-model prediction.

`ml/p2a_pipeline.py` -> seeded internal generator -> chronological blocks -> train-only preprocessing -> two candidate estimators -> validation selection -> locked test summary -> aggregate JSON/Markdown. It is independently runnable and is not connected to the dashboard as a clinical model.

No clinical input parser, real eMAR/renal cohort or institutional data is part of this release candidate.
