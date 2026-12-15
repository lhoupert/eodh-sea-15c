"""Access-pattern table and chart, v2 (11 Dec 2026). Offline: 0 network requests.

Fixes v1: every CEDA wait now uses ONE basis, the pace our tools actually run at (one read started every 0.5 s,
one request in flight), measured today from the running --wide read's log. v1 mixed 2 GET/s with the G2 build's
2.19 chunks/s, which made "5 requests per chunk" look faster than 1.

Flags: M measured, C computed from measured inputs, A assumed.
Copied into this repository on 11 Dec 2026 (from the data-access review): it now reads only repository files. The pace
comes from data/crop_manifest_wide.csv (each day's read time and the time its crop was saved, from the --wide read's
log), the one-beach bytes from data/crop_manifest.csv, and the shipped row's size from data/onset_product.npz, which
since then covers the wide box too. Since 11 Dec 2026 evening the shipped row is the live recompute of one summer at the
beach (139 requests; it was a 10-request live check). Since the final reviews (11 Dec 2026, night) its bytes are
the 2023 pieces read from CEDA only (106 MB; the 5.5 MB saved result ships in the repository, as its label says), and
its basis records the two live timings. Writes outputs/access_patterns_v2.csv and outputs/access_patterns_v2.png, shown in
section 6 of the notebook.
Run: python build/access_patterns_v2.py
"""
import csv, datetime as dt, os, statistics as st
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, "outputs")
WIDE = list(csv.DictReader(open(os.path.join(ROOT, "data", "crop_manifest_wide.csv"))))   # the --wide read, per day
ONE = list(csv.DictReader(open(os.path.join(ROOT, "data", "crop_manifest.csv"))))
DAYS = len(ONE)                 # 15 May-30 Sep, 2003-2023: 2,919                                     [M]
BYTES_A = sum(int(r["length"]) for r in ONE)   # chunk 0.3.1 lengths: 2,073,968,324 B                 [M]
PRODUCT = os.path.getsize(os.path.join(ROOT, "data", "onset_product.npz"))   # the saved result      [M]
K032 = 418e3                    # chunk 0.3.2 median, 9 sampled refs                                 [M, small sample]
NAT_CHUNK = 1.285e6             # 365 x 100 x 100 int16 zstd-3+shuffle median of sampled chunk sizes
                                # (test cube = 365 SUMMER days of the UK crop, not a calendar year)  [C/A]
GAP = 0.5                       # seconds between read starts: notebook ceda_get and rebuild_crops.py --gap
RECOMPUTE = sum(r["day"].startswith("2023") for r in ONE)      # the notebook's live recompute: 139 days, 1 GET each
BYTES_2023 = sum(int(r["length"]) for r in ONE if r["day"].startswith("2023"))   # their pieces' lengths   [M]

# measured pace of the running --wide read (2 GETs per read, gap 0.5 s, one in flight)
med_read = st.median(float(r["read_s"]) for r in WIDE)         # seconds per 2-GET read
mtimes = sorted(dt.datetime.fromisoformat(r["saved_at"]).timestamp() for r in WIDE)
# second run only (the first run saved 2 days before a restart)
run2 = [t for t in mtimes if t >= mtimes[2]]
reads_per_s = (len(run2) - 1) / (run2[-1] - run2[0])
per_read_s = 1 / reads_per_s
mbps = (719e3 + K032) / med_read / 1e6                        # single-stream MB/s, approximate
print(f"wide read: {sum(int(r['attempts']) for r in WIDE)} reads logged, {sum(int(r['gets']) for r in WIDE)} GETs, "
      f"{sum(int(r['attempts']) - 1 for r in WIDE)} failed; "
      f"{reads_per_s:.2f} reads/s ({2 * reads_per_s:.2f} GET/s); median read {med_read:.2f} s; ~{mbps:.1f} MB/s")

def wait_ceda(n_reads, gets_per_read=1, nbytes=0):
    """Same basis for every CEDA row: one read started every GAP s (measured ~per_read_s), one in flight;
    a read that takes longer than the gap (big chunk) is limited by the measured single-stream speed."""
    per = max(per_read_s, nbytes / max(n_reads, 1) / (mbps * 1e6))
    return n_reads * per

def fmt_t(s):
    return f"{s / 60:.0f} min" if s >= 90 else f"{s:.0f} s"

out = []
def add(key, label, task, gets, nbytes, secs, flags, basis):
    label = label or out[-1]["pattern"]
    out.append(dict(key=key, pattern=label, task=task, requests=gets,
                    bytes="" if nbytes is None else f"{nbytes:.3g}",
                    wait="n/a" if secs is None else (secs if isinstance(secs, str) else fmt_t(secs)),
                    requests_flag=flags[0], bytes_flag=flags[1], wait_flag=flags[2], basis=basis))

# A: one beach, 21 summers of daily values; B: UK box 47-61.5N 12W-10E, same days
add("today", "Today: virtual store over one netCDF file per day on CEDA, 1 request per chunk", "A",
    DAYS, BYTES_A, wait_ceda(DAYS), "CMC",
    "1 GET/chunk measured on a local server with the single-GET config; wait at the measured 11 Dec pace")
add("today", "", "B", 2 * DAYS, BYTES_A + DAYS * K032, wait_ceda(DAYS, 2), "MCM",
    "2 GETs/day logged by rebuild_crops --wide; wait = measured pace x 2,919 reads (v1 said 49 min: it paced per GET)")
add("defaults", "Same, icechunk 2.3.1 default settings (~5 range requests per chunk)", "A",
    5 * DAYS, BYTES_A, "about the same as today", "CMA",
    "5x split measured on a local server, CEDA only inferred; the 5 pieces run in "
    "parallel, so the cost is 5x the requests the server sees, not a longer wait; no like-for-like timing exists")
add("defaults", "", "B", 10 * DAYS, BYTES_A + DAYS * K032, "about the same as today", "CCA", "as above")
add("timechunk", "Proposed: a copy stored by time (chunks of 365 days x 100 x 100 cells)", "A",
    21, 21 * NAT_CHUNK, wait_ceda(21, 1, 21 * NAT_CHUNK), "CAC",
    "1 chunk per summer if chunks start on 1 Jan (42 if they start mid-year); chunk bytes from a UK summer-cube test; "
    "wait at today's CEDA pace and speed, no object-store assumption")
add("timechunk", "", "B", 420, 420 * NAT_CHUNK, wait_ceda(420, 1, 420 * NAT_CHUNK), "CAC",
    "4 x 5 tiles per year x 21 years")
LIVE_TIMED = "timed live on 11 Dec 2026: 71 s for 139 requests, and 89 s in a run where one request was retried"
add("shipped", f"What this notebook ships: saved {PRODUCT / 1e6:.1f} MB result in the repo + {RECOMPUTE}-request live recompute",
    "A", RECOMPUTE, BYTES_2023, wait_ceda(RECOMPUTE), "CCC",
    "the latest summer (15 May-30 Sep 2023) re-read at one beach's cell, 1 GET a day (one cell sits in one piece); bytes: "
    "read from CEDA, the 2023 piece lengths in data/crop_manifest.csv (the saved result is in the repository, not read); "
    f"wait at the measured pace, as for every row; {LIVE_TIMED}")
add("shipped", "", "B", RECOMPUTE, BYTES_2023, wait_ceda(RECOMPUTE), "CCC",
    "the saved product covers 47-61.5N 12W-10E; the live recompute is for one beach's cell, as in A")

with open(os.path.join(HERE, "access_patterns_v2.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=[k for k in out[0] if k != "key"])
    w.writeheader()
    for r in out:
        w.writerow({k: ("" if v is None else v) for k, v in r.items() if k != "key"})

def hb(b):
    return f"{b / 1e9:.2f} GB" if b >= 1e9 else f"{b / 1e6:.0f} MB"

# chart: task A only, one bar per row, log scale, direct labels
A = [r for r in out if r["task"] == "A"]
names = {"today": "Today: one file per day",
         "defaults": "Today, library defaults\n(each piece fetched in 5 parts)",
         "timechunk": "A copy stored by time\n(proposed, estimate)",
         "shipped": "What this notebook ships\n(saved result + one summer live)"}
colour = {"today": "#f47230", "defaults": "#f47230", "timechunk": "#257de0", "shipped": "#00b894"}
wait_txt = {"today": f"~{fmt_t(float(wait_ceda(DAYS)))}", "defaults": f"~{fmt_t(float(wait_ceda(DAYS)))}",
            "timechunk": f"~{fmt_t(wait_ceda(21, 1, 21 * NAT_CHUNK))}", "shipped": f"~{fmt_t(wait_ceda(RECOMPUTE))}"}
fig, ax = plt.subplots(figsize=(10, 5.4), dpi=150)
for i, r in enumerate(A):
    k = r["key"]
    nbytes = float(r["bytes"])
    ax.barh(i, r["requests"], height=0.62, color=colour[k], edgecolor="white", linewidth=2)
    ax.text(r["requests"] * 1.15, i, f"{r['requests']:,} requests · {hb(nbytes)} · {wait_txt[k]}",
            va="center", fontsize=9, color="#1f1f1f")
ax.set_xscale("log")
ax.set_xlim(1, 1e6)
ax.set_xticks([1, 10, 100, 1000, 10000, 100000], ["1", "10", "100", "1,000", "10,000", "100,000"])
ax.minorticks_off()
ax.set_yticks(range(len(A)), [names[r["key"]] for r in A], fontsize=9.5)
ax.invert_yaxis()
ax.set_xlabel("Web requests to the data server (log scale)", fontsize=9)
for s in ("top", "right", "left"):
    ax.spines[s].set_visible(False)
ax.tick_params(axis="y", length=0)
ax.grid(axis="x", color="#e5e5e5", linewidth=0.6)
ax.set_axisbelow(True)
fig.suptitle("How many requests 21 summers need, depending on how the data is stored (estimates)", x=0.01, ha="left", fontsize=13, fontweight="bold")
ax.set_title("Getting 21 summers (2,919 days) of daily sea temperature at one UK beach", loc="left",
             fontsize=10, color="#4a4a4a", pad=8)
fig.text(0.01, 0.015,
         "Requests: counted from the store's chunk list; the 5-part split was measured on a test server.\n"
         "Waits: one read every 0.5 s, the pace measured on CEDA on 11 Dec 2026.\n"
         "Stored-by-time row is an estimate (chunk sizes from a compression test; chunks start on 1 January).\n"
         "The notebook ships the dated product in the repository and reads one summer at your beach live from CEDA "
         "(its bytes shown). Data: access_patterns_v2.csv",
         fontsize=8.5, color="#4a4a4a")
fig.tight_layout(rect=(0, 0.17, 0.96, 0.97))
fig.savefig(os.path.join(HERE, "access_patterns_v2.png"))
for r in out:
    print(r["key"], r["task"], r["requests"], r["bytes"], r["wait"])
