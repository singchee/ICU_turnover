# Audit findings (5 Dec 2026)

The audit was built from Claude Code's own session transcripts (`audit_trail.py`), which record every command Claude ran and every result returned to it. It covers both sessions in this project folder and the research subagent.

## Verdict

**One exposure of raw data, in the earlier session (11:47, transcript `1e2277a5`), before the aggregate-only rules existed.**

- **What ran:** `head -c 3000 2416_APD.csv | head -n 4 | cut -c1-1500`, call 49 in `tool_calls.csv`.
- **What it showed:** the header row and the start of the first rows of the raw extract (at most 3,000 bytes in all, each line cut at 1,500 characters).
- **Where it is:** the result is stored only in `audit/private/` (git-ignored). Claude did not re-open it while building this audit. A check without printing confirmed that none of its lines appear in any committed file.

**This session (`cf5e2213`) and the research subagent: no direct read of the data.** Each of the 32 calls that named the data folder was one of these:

- **Script runs:** notebooks 1–4 and the profiler, through the screened runner. These return status lines only.
- **File metadata:** a folder listing.
- **Code that names the path:** settings, builder scripts and docs.
- **A question to the user.**

Every analysis result Claude read came from `Output/` after the output guard passed. Those files are aggregates: counts under 5 suppressed, percentiles not minimum and maximum, and no per-site rows.

## What Claude did see

- **Column names, types and missingness:** `Output/File_Structure/`, `Output/Structure_ICU_Public/`.
- **Aggregate tables:** `Output/Executive_Summary/`, `Output/Efficiency_Cohort/`, `Output/Efficiency_Model/`, `Output/_diagnostics/`.
- **One screened error message:** a `MemoryError` with no message text. A later `LinAlgError` message was withheld by the runner.
- **The public ANZICS data dictionary and reports:** fetched by the research subagent.

## Flags checked

`result_flags.md` lists 5 results with patterns worth a look. Checked by command and size, not by re-opening:

- **Two:** test runs on made-up data in the earlier session.
- **One:** a long joined line of aggregate output from `Output/Executive_Summary/`.
- **One:** the public ANZICS submission-format spreadsheet.
- **One:** call 49 above.

## How to check this yourself

1. Open `audit/private/data_access_review_full.md` locally and read call 49 and the script-run results.
2. Search `audit/private/full_log.jsonl` for a value you know is in the extract, such as a patient ID or a site code. Apart from call 49, it should not appear.
3. The code that ran against the data is in `scripts_run/`.
