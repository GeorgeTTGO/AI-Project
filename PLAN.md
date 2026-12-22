# Frozen test plan

Written after development and before any test calls. The project definition is in Project_Task.txt. Earlier OpenRouter settings and the simulated notebook are historical only. The approved budget is $5 on the dedicated TeamoRouter key, with no renewal. Use the four catalog IDs in batch.py, including Claude in place of unavailable Llama. The endpoint is an intermediary. Returned IDs cannot certify the upstream deployment.

## Confirmatory analysis

Use all 60 held-out questions in reviewed.csv exactly once as statistical units. For GPT 6.2 Sol the primary contrast is B3 minus B1 human agreement. Average over the two mapped orders within a question, counting a tie as correct only if the human target is T. Report paired percentile bootstrap intervals (5,000 resamples, seed 2026). Other models and outcomes are descriptive replications. A degenerate interval does not prove equivalence. For zero observed events also give the one-sided 95% binomial upper bound for questions with any such event, conditional on independent sampling.

B0 uses independent 0–4 scores and ties equal scores. B1 compares directly. B2 reconciles two orders and ties on conflict. B3 replaces the conflict tie with one checklist call in the initial orientation. Evaluate both possible starting orientations, sharing identical calls. B0 and B2 are invariant by construction. Record directional confusion matrices, flips including ties, tie frequency, calls and tokens per decision. Cache valid responses only. No tuning or dropping failed questions. Recover incomplete calls using the same prompts. Temperature 0, max_tokens 192, DeepSeek thinking disabled as in completed dev. Never send votes or condition labels.

## Secondary analyses motivated by the development ceiling

* Compare SS to SV for all 60 and separately for 38 factual/keyword questions and 22 format/word-limit questions. On the 38 also compare SS to VS, SV to VV, VS to VV. Letters refer to intended winner then distractor, not screen position. Average fixed-order changes within each question. These are constructed perturbations, not additional human votes. Audit whether additions affect compliance. Treat wording and length as bundled.
* Compare to exact matching and simple length rules. Count disagreement triggers, rescue and harm with matched questions. Do not claim mitigation solely from built-in symmetry.
* If budget allows, run separate B1 diagnostics on all 60 for each model. Repeat original order without local cache to estimate variability, compare identical copies of the reference as a synthetic tie, and remove the reference in both orders to test dependence on the reference. Report separately. Avoid treating these as new human labels or tuning the main protocol.
* All prompts and labels are frozen before test. Report missing price fields and retries. Dollar estimates use displayed prices, never presented as invoices.
