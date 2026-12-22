# Reproduce the study

Use the judge-results branch. Run commands from the repository root. Python 3.12 is recommended. No credential, paid API call or original review workbook is required for the analysis.

## Offline path

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-analysis.txt
python -m unittest
python analysis.py
python repair.py
python blind.py
python sensitivity.py
python ledger.py
python followup.py
python mechanisms.py
python routing.py
python extension_figures.py
python evidence.py
python make_notebook.py
python tables.py
(cd paper && pdflatex -halt-on-error report.tex && pdflatex -halt-on-error report.tex)
python slides.py
```

The PDF step requires a TeX installation with Latin Modern, TikZ, booktabs, geometry, microtype and hyperref. For slideshow PDF export use LibreOffice or PowerPoint. Readers can also open the prebuilt files. The scripts update numerical tables and figures. Author interpretation in the LaTeX files and presentation.json must be revisited for different data.

* **Ground truth.** reviewed.csv is a de-identified, frozen view of the team workbook. The columns named `first` and `second` store independent votes. The split and A/B orientation come from the workbook. Rebuild inputs from selection_200_filled.xlsx and this map using batch.frozen. The `expected` field is used to restore the shuffled orientation of the original options. It is never included in a request. Tests comparing against the private workbook automatically skip without it.
* **Results.** Each model has dev and test subfolders. manifest.csv lists evaluated variants. predictions.csv contains each mapped decision (ab, ba), logical calls, average total tokens per starting order and request hashes. requests.csv lists deduplicated successful requests and returned model IDs. Provider and dollar fields can be empty. Test outputs.csv also retains the decision fields, input and output token counts per cache key. Test replays operate with a zero-request cap. Dev only retains final decisions and usage records.
* **Counting.** A/B always mean workbook positions. T is a tie. Multiplying agreement by twice the number of questions gives correct ordered judgments. A B1 flip includes A versus tie. The B2 result is the same in both orders. A B3 conflict needs one extra call per starting order. After a swap, consistently favoring the displayed first candidate yields A/B in the mapped ab/ba columns. The same question appearing in multiple variants remains a single cluster.
* **Scope.** Use the human/main rows of metrics.csv for the main endpoint. The constructed/all_pairs rows describe a different population of edited pairs. The human/all_pairs rows are still restricted to manually reviewed pairs. In length_changes.csv each transition pairs two conditions at fixed orientation. SS-SV has 60 test questions. Other contrasts have 38. The legacy contrasts.csv field called length is a difference in constructed correctness between VS and SV, not a change rate.
* **Provenance.** For core calls, the cache key hashes sorted JSON of [configuration, payload] before transport. The DeepSeek adapter adds a disabled thinking setting at transport. The saved request reference is a digest, not a raw HTTP trace. The transport wrapper is in batch.py. Diagnostics hash the actual request body. Never infer billing or unique upstream providers from these hashes. In run.json, new_attempts counts judge attempts in the final invocation, excluding earlier interrupted runs and transport-level retries. The number of saved successful responses is the reproducible count.
* **Controls.** probes.csv holds fresh B1 calls for unchanged inputs, two identical references and both orders without the reference. probe_pairs.csv and diagnostics.csv join them to the main judgments locally. rule_predictions.csv contains deterministic controls. Additional variants and identical copies have no new human votes. See PLAN.md for the frozen estimands.
* **Checks.** analysis.py verifies coverage, cached keys, returned fields, and test replay. It writes the numerical summaries. test_batch.py checks both private-source equivalence (if available) and the exact repeat prompt. test_experiment.py uses mock data for software validation only.

## Paid reproduction in a separate copy

Archive the included results directory outside a fresh checkout before a deliberate rerun. The driver skips existing completed model directories. Set a nonrenewing hard cap on a dedicated key in the provider console. Supply TEAMOROUTER_API_KEY through a secret manager only. An API key should never appear in the repository. Inspect the catalog and prices before budgeted calls. The workflow uses GitHub-hosted Ubuntu and only gives the key to the evaluation step.

1. Run `python teamo.py` to verify the published identifiers. Recheck model prices, hard cap and availability.
2. Run `python batch.py dev`. Inspect all 20 questions and usage before advancing. No prompt tuning on test data.
3. Run `python batch.py test`. Resume only failed work with the same command after diagnosing the failure. Do not change prompts between attempts. Verify remaining account credit before supplemental calls.
4. Run `python diagnostics.py`, then `python blind.py --live` if budget permits, and then the offline analysis commands.

The GitHub workflow runs on a change to stage.txt on judge-results. Its first line chooses dev, test, probes, blind or extension. The workflow commits results to the same branch. Avoid concurrent pushes and protect the branch from untrusted changes. Nominal key limits remain the spending control. Reruns may differ due to provider routing, model updates or generation variability even at temperature zero.

## Exploratory work after the primary test

* `python repair.py` replays an explicit rule check only on B0 ties. It was designed after inspecting test errors, so its apparent performance is exploratory. It has no paid calls.
* `python blind.py` evaluates B1, B2 and B3 from the archived reference-free judgments. For a fresh paid reproduction only, run `python blind.py --live` after diagnostics.py to collect an original-order repeat and checklist judgments only for conflicts, with no reference in the request. In Actions this additional stage is called blind. It is exploratory and uses no new human labels.

For the exploratory repeat control, the original order is requested once again without the reference. The 240 repeat rows in blind_checks.csv have probe blind_ab. The other 38 rows are the two checklist orientations for each of the 19 conflicting pairs. sensitivity.py compares the reversal and repetition indicators with two-sided exact McNemar tests, then uses two-sided exact sign tests for the direction of nonzero B3 changes. Holm adjustments are separate for the two four-model families. Ledger estimates exclude failed attempts. No validation of a third-party upstream deployment is implied.

## Frozen-data extension

The [follow-up plan](EXTENSION.md) and the new prompts were committed at 6340187 before the 1,680 new responses. This is a follow-up to observed results. The order replication, gate ceiling, archival timing check and [routing replay](ROUTING.md) are additional exploratory diagnostics outside the three-test family.

- Run followup.py offline. It checks the response grid, returned IDs, usage, decisions and every outgoing payload digest. It verifies equality with the original prompt in all 480 shared positions and rebuilds the B1/B2/B3 archive. All extension CSVs live in results/extension. Only responses.csv is an input in this directory.
- equal_calls.csv reports expected per-decision consumption including reused calls. Logical calls and costs do not sum across methods. combined_ledger.csv instead totals unique saved responses across collection stages. Over-limit completion counts are retained in usage.csv as over_192. Attempts do not include all transport retries.
- tests.csv and question_deltas.csv provide exact two-sided paired sign-flip tests and all contributing paired differences. Intervals are pointwise paired percentile intervals resampling questions. Direction, subgroup, route and leave-one-out summaries are descriptive. Do not infer population equivalence from a confidence interval containing zero.
- mechanisms.py records one row per template, all cross-round pairs and disagreements. order_replication.csv compares the opposite-order cross-round mismatch rate with the same-order cross-round rate, averaging the two comparisons in each case. A positive gap can occur when a reversal recurs in the same direction. round_control.csv is limited to AB because only AB has an extra repeat from the original checklist collection. decomposition.csv averages each expansion over both settings of the other candidate. The interaction is VV minus VS minus SV plus SS.
- routing.py computes all policy summaries and question-level route means. In routes.csv, B1 and Fresh identify rounds I and II. estimates in route_changes.csv are changes in instability relative to Direct. routes_factual.csv pools all four variants within question. A tie counts as a miss against a non-tie target.
- For a deliberate paid reproduction in an empty copy, the optional call to python extend.py follows the blind stage and precedes followup.py. It uses the same dedicated provider secret. Running analysis on the saved responses does not invoke it.
