# TRUST-Rx synthetic research demonstrations

Two implemented, separately runnable demonstrations from the TRUST-Rx development program: a local synthetic review dashboard and a synthetic machine-learning methodology pipeline. This is a distinct demonstrator within the RxGuard/TRUST-Rx lineage, not a clinically validated medication-safety platform. The two examples are not an integrated clinical inference system.

## Functionality and methods
The P1 dashboard serves four immutable invented cases on loopback. Deterministic rules expose data gaps and illustrative creatinine trends. Features exclude observations after the event-time anchor; result-availability time is not modeled. These rules do not diagnose AKI, predict risk or recommend treatment. Review dispositions are demonstration-only. SQLite audit writes are serialized and chained by hashes; this detects tested local edits but has no external trust anchor and is not an immutable or authenticated audit service. Only fixed synthetic note choices are accepted.

The P2A ML example generates invented labels and predictors internally. Logistic regression and histogram gradient boosting use train-only imputation/encoding/scaling. Whole timestamp blocks define approximate 60/20/20 chronological partitions. Validation Brier score selects one model, whose test partition is evaluated without refitting. Outputs are aggregate metrics and governance metadata; no weights or row-level predictions are exported. These performance numbers describe a fabricated generator, not patients or AKI. No clinical data input is supported through the command line.

## Environment and installation
Tested on Windows with Python 3.14.7. The dashboard and its tests use only the standard library. Optional ML dependencies are in `ml/requirements.txt` (original ranges) and `requirements-ml.lock.txt` (exact versions observed in the tested environment). Other systems and versions are unverified. In a separate environment, install with `python -m pip install -r requirements-ml.lock.txt` if the ML example is needed. No dependency installation runs automatically.

## Run and verify
From the repository root:

```sh
python -B demo/app.py --self-test
python -B demo/test_p1.py
python -B tests/test_demo_boundaries.py
python -B ml/p2a_pipeline.py --self-test
python -B tests/test_ml_boundaries.py
python -B ml/p2a_pipeline.py --out NEW_EMPTY_OUTPUT_DIRECTORY --n 600
```

For the dashboard, run `python -B demo/app.py --db NEW_LOCAL_DEMO_DATABASE.sqlite --port 8765` and open http://127.0.0.1:8765. The local database is generated at the explicit path. Do not reuse real clinical databases or enter sensitive information. No internet-facing deployment, hospital use or real data ingestion is authorized by this software. ML output must be absent or empty; existing evidence is not overwritten. Use a fresh output directory on each run.

Example dashboard output: an invented case shows one future observation excluded and a latest prior value from the bundled fixture. Example ML output: two JSON/Markdown aggregate governance files with explicit synthetic-only and clinical-HOLD flags. Do not interpret generated metrics as scientific findings.

## Validation evidence
Current staging checks cover the original P1 HTTP integration and audit self-test, five new dashboard boundary tests, nine new ML boundary tests, original P2A self-test, two complete invented-data ML runs and exact report comparison. Regression checks reproduce then address concurrent audit-chain corruption, fractional-label coercion and invalid metric inputs. Hand-calculated Brier/log-loss checks and train-only imputer checks support software mechanics. No line-coverage percentage or clinical/scientific validation is claimed. Test evidence and limitations are in docs/VALIDATION.md.

## Security, privacy and limitations
Only bundled dashboard records are accepted; fixed note choices prevent supported review writes from carrying arbitrary free text. Local programs can still alter files or call library internals; the software is not a privacy boundary against a compromised host. Loopback Host/Origin/token checks are demonstration controls, not user authentication. The interface uses inline resources and has no multi-user or production security certification. Model functions are reusable Python functions, not an enforcement system for every possible caller-supplied DataFrame. Supported demonstration entry points generate their own invented data.

Synthetic labels, features and model choice are coupled to the generator. There is no validated outcome phenotype, clinical source/administration/availability-time reconstruction, causal estimand, external holdout, clinical calibration, confidence interval or prospective clinical evaluation. Repeated runs establish determinism in the tested environment, not generalization. The parent source-readiness and clinical workflows are excluded.

## Development status, authorship and citation
Version 0.1.0 is a public code-only MIT release. The owner confirmed exact redistribution authority and satisfaction of applicable institutional/coauthor permissions. Clinical workflows and all original clinical data remain excluded. Prepared for Ahmed Alaqab; original source attribution is documented logically in SOURCE_PROVENANCE.json, with private source locators retained only in the author-only assessment. New concurrency/input-validation/privacy-boundary changes and tests were prepared in this assessment. Use CITATION.cff to cite this bounded software demonstration release. Do not cite the parent manuscript or program as having been reproduced or clinically validated.

## Check the dashboard independently of the ML example

Run the boundary test below before starting the local server. It does not require a model fit. For a timing discrepancy, compare the observation timestamp with the event anchor and record result availability as a separate question. A passing event-time check cannot establish when a clinician could have seen the result.

~~~sh
python -B tests/test_demo_boundaries.py
~~~

### Verify the downloaded files

In a fresh checkout, run this optional Python 3.9+ check from the repository root using the standard library. It compares listed files byte for byte, including line endings. It cannot authenticate the manifest itself or detect extra files. Compare the commit with the intended revision independently.

~~~python
from pathlib import Path
import hashlib, json

files = json.loads(Path("RELEASE_MANIFEST.json").read_text(encoding="utf-8"))["files"]
for item in files:
    path = Path(item["path"])
    if path.is_absolute() or ".." in path.parts or not path.is_file():
        raise SystemExit(f"Check path: {path}")
    data = path.read_bytes()
    if len(data) != item["bytes"] or hashlib.sha256(data).hexdigest() != item["sha256"]:
        raise SystemExit(f"Content differs: {path}")
print(f"Matched {len(files)} listed files")
~~~
