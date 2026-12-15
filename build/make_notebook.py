"""Generate the notebook from build/notebook_source.txt.

Cells are separated by lines that read exactly '#%% md', '#%% code', '#%% code hidden' (source collapsed in JupyterLab)
or '#%% code parameters' (the one cell of settings, tagged "parameters").
Markdown may quote results as {{name}}: each is replaced by the value the last executed run wrote to
outputs/headline.json, so no result number in the text is typed by hand ('...' until a run exists).
Usage: make_notebook.py [SOURCE] [OUT_IPYNB]
"""
import json
import os
import re
import sys

import nbformat

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOTEBOOK = "When_does_my_sea_pass_15C.ipynb"


def headline_values(path=os.path.join(ROOT, "outputs", "headline.json")):
    return json.load(open(path)) if os.path.exists(path) else {}


def fill(text, values):
    return re.sub(r"\{\{(\w+)\}\}", lambda m: str(values.get(m.group(1), "...")), text)


def build(src, values):
    cells, kind, buf = [], None, []
    for line in open(src, encoding="utf-8").read().splitlines():
        if line.startswith("#%% "):
            if kind:
                cells.append((kind, "\n".join(buf).strip("\n")))
            kind, buf = line[4:], []
        else:
            buf.append(line)
    cells.append((kind, "\n".join(buf).strip("\n")))
    out = []
    for k, t in cells:
        if k == "md":
            out.append(nbformat.v4.new_markdown_cell(fill(t, values)))
        else:
            meta = {"code hidden": {"jupyter": {"source_hidden": True}}, "code parameters": {"tags": ["parameters"]}}
            out.append(nbformat.v4.new_code_cell(t, metadata=meta.get(k, {})))
    nb = nbformat.v4.new_notebook()
    nb.cells = out
    nb.metadata = {
        "eodh_competition": {"code_license": "MIT", "competition": "EODH Community Notebook Competition 2026",
                             "content_license": "CC BY 4.0", "template_version": "1.0"},
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3"},
    }
    return nb


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "build", "notebook_source.txt")
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, NOTEBOOK)
    nb = build(src, headline_values())
    nbformat.write(nb, out)
    print(f"wrote {out}: {len(nb.cells)} cells")
