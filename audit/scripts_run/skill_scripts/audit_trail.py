"""Build an audit trail of what Claude ran and saw, from Claude Code's own session transcripts.

The question it answers: did any raw data reach Claude? It reads the transcripts (every tool call Claude
made and every result returned to it) and writes:

  audit/README.md               method, verdict counts, how to check by hand
  audit/tool_calls.csv          every tool call: time, session, tool, target, size of what came back, category, flags
  audit/data_access_review.md   every call that named a data path: command, category, result size (full results in private/)
  audit/result_flags.md         results containing anything that looks like a raw row, a linkage key or a timestamp
  audit/scripts_run/            the exact code of each notebook and script run against the data (outputs stripped)
  audit/outputs_read.csv        every file Claude read or printed from Output/, with its SHA-256
  audit/private/full_log.jsonl  every call and result in full. Kept out of git: if anything leaked, it is in here

Usage:
  python audit_trail.py --transcripts "<~/.claude/projects/<project>>" --repo "<repo>" \
      --data-paths "<data folder>;<data file>;<private folder>" [--out "<repo>/audit"]
"""
import argparse
import csv
import hashlib
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

# tools or shell verbs that put a file's contents in front of Claude
DIRECT_READ = re.compile(r"\b(cat|head|tail|less|more|type|Get-Content|gc|Import-Csv|sed|awk|grep|rg|strings|xxd|od|"
                         r"Select-String|column|cut|sort|uniq|wc)\b", re.I)
SCRIPT_RUN = re.compile(r"\b(python|python3|py|jupyter|nbconvert|papermill|Rscript|uv run)\b|run_screened|profile_structure|nbtools", re.I)
METADATA = re.compile(r"\b(ls|dir|stat|Test-Path|Get-Item|Get-ChildItem|du|find)\b", re.I)
# patterns in returned text that would suggest a raw row or identifier reached Claude
SLK581 = re.compile(r"\b[A-Z29]{5}\d{8}[129]\b")
TIMESTAMP = re.compile(r"\b(19|20)\d{2}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}")
WIDE_ROW_FIELDS = 40  # a line with this many comma-separated fields looks like a raw extract row


def text_of(content) -> str:
    """Plain text of a tool result's content."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        out = []
        for part in content:
            if isinstance(part, dict):
                if part.get("type") == "text":
                    out.append(part.get("text", ""))
                elif part.get("type") == "image":
                    out.append("[image]")
                else:
                    out.append(json.dumps(part)[:2000])
            else:
                out.append(str(part))
        return "\n".join(out)
    return json.dumps(content)


def load_calls(transcript_files: list[Path]) -> list[dict]:
    """Every tool call with its input and the result returned to Claude."""
    calls, results = {}, {}
    for f in transcript_files:
        session = f.stem
        for line in f.open(encoding="utf-8", errors="replace"):
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            msg = rec.get("message") or {}
            content = msg.get("content")
            if not isinstance(content, list):
                continue
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    calls[block["id"]] = {"id": block["id"], "time": rec.get("timestamp", ""), "session": session,
                                          "agent": "subagent" if "subagent" in str(f).lower() or rec.get("isSidechain") else "main",
                                          "tool": block.get("name", ""), "input": block.get("input", {})}
                elif block.get("type") == "tool_result":
                    results[block.get("tool_use_id")] = text_of(block.get("content"))
    for cid, call in calls.items():
        call["result"] = results.get(cid, "")
    return sorted(calls.values(), key=lambda c: c["time"])


def target_of(call: dict) -> str:
    """The command or path a call acted on."""
    i = call["input"]
    for key in ("command", "file_path", "path", "pattern", "notebook_path", "url", "query", "prompt", "skill"):
        if key in i:
            return str(i[key])
    return json.dumps(i)[:500]


def classify(call: dict, data_paths: list[str]) -> tuple[str, bool]:
    """(category, names_a_data_path)."""
    target = target_of(call) + " " + json.dumps(call["input"])
    norm = target.replace("\\\\", "/").replace("\\", "/").lower()
    names_data = any(p in norm for p in data_paths)
    tool = call["tool"]
    if not names_data:
        return "other", False
    if tool in ("Read", "NotebookRead", "Grep", "Glob") or tool.endswith("read_file"):
        return "DIRECT READ OF DATA (check)", True
    if tool in ("Bash", "PowerShell"):
        # judge each piece of a compound command on its own: only a piece that names a data path counts
        cmd = call["input"].get("command", "")
        # heredoc bodies are text being written (docs, code), not commands: drop them before judging
        cmd = re.sub(r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n.*?\n\1\b", "<<heredoc", cmd, flags=re.S)
        pieces =[x for x in re.split(r"&&|\|\||;|\||\n", cmd) if any(p in x.replace("\\", "/").lower() for p in data_paths)]
        # 'cat > file <<EOF' writes text; a heredoc body that mentions the data path is not a read
        pieces = [x for x in pieces if not re.search(r"\bcat\s*>>?|<<\s*'?\w+'?", x)]
        if not pieces:
            return "code that names the data path (not a read)", True
        if any(DIRECT_READ.search(x) and not SCRIPT_RUN.search(x) for x in pieces):
            return "DIRECT READ OF DATA (check)", True
        if any(SCRIPT_RUN.search(x) for x in pieces) or SCRIPT_RUN.search(cmd):
            return "script run against data", True
        if all(METADATA.search(x) or x.strip().startswith("cd ") for x in pieces):
            return "file metadata only", True
        return "shell command naming data path (check)", True
    if tool in ("AskUserQuestion",):
        return "question to the user (not a read)", True
    if tool in ("Write", "Edit"):
        return "code that names the data path (not a read)", True
    return "other tool naming data path (check)", True


def result_flags(text: str) -> list[str]:
    """Signs that a raw row, linkage key or individual timestamp came back."""
    flags = []
    for n, line in enumerate(text.splitlines(), 1):
        if line.count(",") + 1 >= WIDE_ROW_FIELDS or line.count("\t") + 1 >= WIDE_ROW_FIELDS:
            flags.append(f"line {n}: {line.count(',') + 1} comma fields (wide row?)")
        if SLK581.search(line):
            flags.append(f"line {n}: SLK-581-like token")
        if TIMESTAMP.search(line):
            flags.append(f"line {n}: full timestamp")
    return flags[:20]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--transcripts", required=True, help="transcript folder (searched recursively) or .jsonl file")
    ap.add_argument("--repo", required=True)
    ap.add_argument("--data-paths", required=True, help="semicolon-separated path fragments for the data and private folder")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    repo = Path(a.repo)
    out = Path(a.out) if a.out else repo / "audit"
    (out / "private").mkdir(parents=True, exist_ok=True)
    tpath = Path(a.transcripts)
    files = sorted(tpath.rglob("*.jsonl")) if tpath.is_dir() else [tpath]
    files = [f for f in files if f.parent.name != "memory"]
    data_paths = [p.strip().replace("\\", "/").lower() for p in a.data_paths.split(";") if p.strip()]

    calls = load_calls(files)
    rows, review, flagged, outputs_read = [], [], [], {}
    for k, c in enumerate(calls, 1):
        category, names_data = classify(c, data_paths)
        flags = result_flags(c["result"])
        c.update({"n": k, "category": category, "flags": flags})
        rows.append({"n": k, "time": c["time"], "session": c["session"][:8], "agent": c["agent"], "tool": c["tool"],
                     "target": target_of(c).replace("\n", " ")[:300], "result_chars": len(c["result"]),
                     "category": category, "result_flags": len(flags)})
        if names_data:
            review.append(c)
        if flags:
            flagged.append(c)
        # files from Output/ that Claude read or printed
        for m in re.finditer(r"Output[/\\][\w ./\\-]+?\.(csv|txt|md|json|png)", target_of(c)):
            p = repo / m.group(0).replace("\\", "/")
            if p.is_file():
                outputs_read[str(p.relative_to(repo))] = hashlib.sha256(p.read_bytes()).hexdigest()

    with (out / "tool_calls.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    with (out / "private" / "full_log.jsonl").open("w", encoding="utf-8") as f:
        for c in calls:
            f.write(json.dumps({k: c[k] for k in ("n", "time", "session", "agent", "tool", "input", "category", "flags", "result")}) + "\n")

    # committed review: commands, categories and result sizes only. Full results go to private/, because if raw data
    # did reach Claude it is in those results, and the committed audit must not republish it
    with (out / "data_access_review.md").open("w", encoding="utf-8") as f:
        f.write("# Calls that named a data path\n\nEach call whose command or path named the raw data or the private folder. "
                "The results are not reproduced here; they are in `private/data_access_review_full.md` (not committed).\n\n")
        for c in review:
            f.write(f"## Call {c['n']} | {c['time']} | session {c['session'][:8]} | {c['tool']} | **{c['category']}**\n\n"
                    f"```\n{target_of(c)[:3000]}\n```\n\nResult returned to Claude: {len(c['result']):,} characters.\n\n")
    with (out / "private" / "data_access_review_full.md").open("w", encoding="utf-8") as f:
        f.write("# Calls that named a data path, with full results (do not commit)\n\n")
        for c in review:
            f.write(f"## Call {c['n']} | {c['time']} | {c['tool']} | **{c['category']}**\n\n```\n{target_of(c)[:3000]}\n```\n\n"
                    f"Result Claude saw ({len(c['result']):,} characters):\n\n```\n{c['result'][:6000]}\n```\n\n")
    with (out / "result_flags.md").open("w", encoding="utf-8") as f:
        f.write("# Results with patterns worth checking\n\nWide comma rows, SLK-581-like tokens, full timestamps. Each needs a look: column-name lists and code can match too.\n\n")
        for c in flagged:
            f.write(f"## Call {c['n']} | {c['tool']} | {c['category']}\n\n```\n{target_of(c)[:800]}\n```\n\n" + "\n".join(f"- {x}" for x in c["flags"]) + "\n\n")
    with (out / "outputs_read.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["file", "sha256"])
        w.writerows(sorted(outputs_read.items()))

    # exact code run against the data: notebooks (sources only) and .py files named in script-run calls
    scripts = out / "scripts_run"
    scripts.mkdir(exist_ok=True)
    for nb in sorted(repo.glob("*.ipynb")):
        src = json.load(nb.open(encoding="utf-8"))
        text = "\n\n".join(f"# ---- cell {i} [{c['cell_type']}]\n" + "".join(c["source"]) for i, c in enumerate(src["cells"]))
        (scripts / (nb.stem + ".py.txt")).write_text(text, encoding="utf-8")
    for c in review:
        if c["category"] == "script run against data":
            for m in re.finditer(r"[\w:/\\. -]+?\.py\b", c["input"].get("command", "")):
                p = Path(m.group(0).strip().strip('"'))
                if p.is_file():
                    shutil.copy2(p, scripts / p.name)

    counts = {}
    for c in calls:
        counts[c["category"]] = counts.get(c["category"], 0) + 1
    direct = [c for c in calls if c["category"].startswith("DIRECT READ")]
    with (out / "README.md").open("w", encoding="utf-8") as f:
        f.write(f"# Audit trail\n\nBuilt {datetime.now():%d %b %Y %H:%M} from {len(files)} Claude Code transcript file(s) "
                f"({', '.join(x.name for x in files)}). It covers every tool call Claude made ({len(calls)}) and every result returned to it.\n\n"
                "## Question\n\nDid any raw data reach Claude? Raw data can reach Claude only as the result of a tool call, and every result is in the transcripts.\n\n"
                "## Calls by category\n\n| Category | Calls |\n|---|---|\n" + "".join(f"| {k} | {v} |\n" for k, v in sorted(counts.items())) +
                f"\n**Direct reads of a data path: {len(direct)}.** " + ("None found.\n" if not direct else "See `data_access_review.md`.\n") +
                f"\n**Results with patterns worth checking: {len(flagged)}.** See `result_flags.md`.\n\n"
                "## Files\n\n- `tool_calls.csv`: every call, in time order\n- `data_access_review.md`: calls naming the data (command, category, result size)\n"
                "- `private/data_access_review_full.md`: the same calls with the full results. Kept out of git\n"
                "- `result_flags.md`: results with wide rows, linkage-key or timestamp patterns\n- `scripts_run/`: code run against the data\n"
                "- `outputs_read.csv`: aggregate files read, with hashes, so a later change is visible\n"
                "- `private/full_log.jsonl`: everything, in full. Kept out of git, because it holds whatever Claude saw\n\n"
                "## How to check by hand\n\n1. Locally, read `private/data_access_review_full.md`: each result should be a status line, counts or code, never rows.\n"
                "2. Read `result_flags.md` and confirm each flag is a column-name list, code or an aggregate.\n"
                "3. Search `private/full_log.jsonl` for a value you know is in the raw data (a site code, a patient ID). It should not appear.\n")
    print(f"Audit written to {out} | calls {len(calls)} | naming data {len(review)} | direct reads {len(direct)} | flagged results {len(flagged)}")
