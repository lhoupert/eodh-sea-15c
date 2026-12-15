"""Check 1 of 4: the notebook follows the competition template.

- the template's headings appear in the notebook in the same order (extra headings, such as working sections, are allowed);
- section 3 holds a table with the template's columns;
- exactly one code cell is tagged "parameters";
- 900-1,800 words of prose (cap raised from 1,500 by Loïc on 7 Dec 2026), not counting the licence block and the footer;
- the DRAFT banner is the first cell;
- the licence block and the footer are the template's, word for word (only the copyright placeholder is filled).

--submit (added 11 Dec 2026 with Loïc's OK; the default mode is unchanged) checks the notebook as it must be sent:
- no DRAFT banner anywhere, and no "TODO" in any cell, markdown or code;
- the copyright line names someone (not the template's "[Add Author name(s)]", not a TODO);
- the third-party copyright notices are filled in (the template's placeholder replaced by text);
- the rest of the licence block and the footer word for word, and every other rule above except the banner.

Usage: python checks/check_structure.py [--submit] [NOTEBOOK]   (exit 1 and one line per failure if anything is wrong)
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "checks" / "template.ipynb"   # copy of the competition template (EODH_Community_Notebook_Competition_2026_Template.ipynb)
SUBMIT = "--submit" in sys.argv
ARGS = [a for a in sys.argv[1:] if a != "--submit"]
NOTEBOOK = pathlib.Path(ARGS[0]) if ARGS else ROOT / "When_does_my_sea_pass_15C.ipynb"
BANNER = "DRAFT prepared with Claude Code for Loïc Houpert to review and rewrite before submission."
COPYRIGHT = ("_**Copyright:** © 2026 [Add Author name(s)]_", "_**Copyright:** © 2026 TODO(Loïc): author names_")
NOTICES = "_[Add third-party copyright notices here, or state “None”.]_"


def cells(path):
    return [(c["cell_type"], "".join(c["source"]), c.get("metadata", {})) for c in json.loads(path.read_text())["cells"]]


def headings(cs):
    """(level, text) of every markdown heading; '(Optional) ' dropped, template placeholders (_..._ or [...]) skipped."""
    out = []
    for kind, src, _ in cs:
        if kind != "markdown":
            continue
        for m in re.finditer(r"^(#{1,6})\s+(.+?)\s*$", src, re.M):
            text = m.group(2).replace("(Optional) ", "")
            if not re.fullmatch(r"_.*_|\[.*\]", text):
                out.append((len(m.group(1)), text))
    return out


tpl, nb = cells(TEMPLATE), cells(NOTEBOOK)
fail = []

# 1. template headings, in order, as a subsequence of the notebook's headings
want, have = headings(tpl), headings(nb)
i = 0
for h in have:
    if i < len(want) and h == want[i]:
        i += 1
if i < len(want):
    fail.append(f"heading missing or out of order: {'#' * want[i][0]} {want[i][1]}")

# 2. section 3 table columns (header row taken from the template)
header = next(l for _, s, _ in tpl for l in s.splitlines() if l.startswith("| Dataset"))
cols = [c.strip() for c in header.strip("|").split("|")]
sec3 = next((s for k, s, _ in nb if k == "markdown" and s.lstrip().startswith("## 3.")), "")
rows = [[c.strip() for c in l.strip().strip("|").split("|")] for l in sec3.splitlines() if l.strip().startswith("|")]
if not rows or rows[0] != cols:
    fail.append(f"section 3 table header is not {cols}")
elif len(rows) < 4:
    fail.append("section 3 table has fewer than 2 datasets")

# 3. exactly one parameter cell
n_param = sum(k == "code" and "parameters" in m.get("tags", []) for k, _, m in nb)
if n_param != 1:
    fail.append(f"{n_param} cells tagged 'parameters' (want exactly 1)")

# 4. prose words: markdown cells before '## Copyright and licensing' (licence block and footer excluded)
prose = []
for k, s, _ in nb:
    if k == "markdown" and s.lstrip().startswith("## Copyright and licensing"):
        break
    if k == "markdown":
        prose.append(re.sub(r"```.*?```|<[^>]+>|\(https?://[^)]*\)", " ", s, flags=re.S))
words = len([w for w in " ".join(prose).split() if re.search(r"[A-Za-z0-9]", w)])
if not 900 <= words <= 1800:
    fail.append(f"prose is {words} words (want 900-1,800)")

# 5. DRAFT banner in the first cell (submit: no banner and no TODO anywhere)
if not SUBMIT and BANNER not in nb[0][1]:
    fail.append("first cell does not carry the DRAFT banner")
if SUBMIT:
    fail += [f"cell {n} carries the DRAFT banner" for n, (_, s, _) in enumerate(nb) if "DRAFT prepared with Claude Code" in s]
    fail += [f"cell {n} has {s.count('TODO')} TODO(s)" for n, (_, s, _) in enumerate(nb) if "TODO" in s]

# 6. licence block and footer verbatim from the template (submit: copyright holder and third-party notices filled in)
template_licence = next(s for k, s, _ in tpl if s.startswith("## Copyright and licensing"))
licence = template_licence.replace(*COPYRIGHT)
footer = tpl[-1][1]
if SUBMIT:
    head_, rest = template_licence.strip().split(COPYRIGHT[0])
    mid, tail = rest.split(NOTICES)
    shape = re.escape(head_) + r"_\*\*Copyright:\*\* © 2026 (.+?)_" + re.escape(mid) + r"(.+?)" + re.escape(tail)
    found = [re.fullmatch(shape, s.strip(), re.S) for k, s, _ in nb if s.lstrip().startswith("## Copyright and licensing")]
    m = found[0] if len(found) == 1 else None
    if m is None:
        fail.append("licence block differs from the template (outside the copyright holder and third-party notices)")
    else:
        if re.search(r"TODO|\[Add", m.group(1)) or not m.group(1).strip():
            fail.append(f"copyright holder not filled in: {m.group(1)!r}")
        if re.search(r"TODO|\[Add", m.group(2)) or not m.group(2).strip():
            fail.append("third-party copyright notices not filled in")
elif licence.strip() not in [s.strip() for _, s, _ in nb]:
    fail.append("licence block differs from the template")
if nb[-1][1].strip() != footer.strip():
    fail.append("last cell is not the template's EODH footer")

print(f"{NOTEBOOK.name}{' (submit mode)' if SUBMIT else ''}: {len(have)} headings, {words} prose words, {n_param} parameter cell(s)")
for f in fail:
    print("FAIL", f)
print("check_structure:", "FAIL" if fail else "PASS")
sys.exit(1 if fail else 0)
