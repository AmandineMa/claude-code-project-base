# Work

One folder per task, `work/<task>/`. A private folder, when the project sets one, holds this folder (`tools/project_paths.py`): `work/` below then means its place in that folder.

| Path | What |
|---|---|
| `work/<task>/JOB_<task>.md` | The job record |
| `work/<task>/briefs/BRIEF_<name>.md` | Briefs sent to agents |
| `work/<task>/reports/<TYPE>_<name>.md` | What agents returned (`VERIFY_`, `REVIEW_`, `BUILD_` …) |
| `work/<task>/scripts/` | The job's scripts: edit scripts that assert their counts, and its checks |
| `work/<task>/cards/CARD_<name>.json` | Saved cards, when the project uses them |
| `work/<task>/PLAN_<task>.json` | The job's saved plan, when the project keeps saved work orders |

The folders `briefs/` and `reports/` are the history of the work: what each agent was asked, and what it returned. The current documents are the results of the work. `tools/doc_index.py` lists them in the table below, between its two marker lines; do not edit the table by hand. The script's docstring says how it fills the table.

<!-- doc-index:start -->
| Document | Version | What it is | Last check |
|---|---|---|---|
<!-- doc-index:end -->

The rules: `records/RULES.md`, section 8. How a job is planned and briefed: the skill `coordinator`.
