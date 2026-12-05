# Audit trail

Built 05 Dec 2026 14:40 from 3 Claude Code transcript file(s) (1e2277a5-74ec-4a26-a7af-a36264279ad6.jsonl, agent-afabc190d6d828c83.jsonl, cf5e2213-6216-431b-ac02-3e643d770f90.jsonl). It covers every tool call Claude made (179) and every result returned to it.

## Question

Did any raw data reach Claude? Raw data can reach Claude only as the result of a tool call, and every result is in the transcripts.

## Calls by category

| Category | Calls |
|---|---|
| DIRECT READ OF DATA (check) | 1 |
| code that names the data path (not a read) | 17 |
| file metadata only | 1 |
| other | 145 |
| question to the user (not a read) | 1 |
| script run against data | 14 |

**Direct reads of a data path: 1.** See `data_access_review.md`.

**Results with patterns worth checking: 5.** See `result_flags.md`.

## Files

- `tool_calls.csv`: every call, in time order
- `data_access_review.md`: calls naming the data (command, category, result size)
- `private/data_access_review_full.md`: the same calls with the full results. Kept out of git
- `result_flags.md`: results with wide rows, linkage-key or timestamp patterns
- `scripts_run/`: code run against the data
- `outputs_read.csv`: aggregate files read, with hashes, so a later change is visible
- `private/full_log.jsonl`: everything, in full. Kept out of git, because it holds whatever Claude saw

## How to check by hand

1. Locally, read `private/data_access_review_full.md`: each result should be a status line, counts or code, never rows.
2. Read `result_flags.md` and confirm each flag is a column-name list, code or an aggregate.
3. Search `private/full_log.jsonl` for a value you know is in the raw data (a site code, a patient ID). It should not appear.
