"""Addendum 6: unattended runner. Drives every eligible site to a per-pass CSV, then reruns the analysis.

Earth Engine batch tasks with the shared-fit route (passes.submit_stacked, tasks 'a6s_<code>'), tallest first.
Each loop (every 5 min): submit eligible sites that have no CSV and no live task; download COMPLETED ones (wide ->
long, same columns as before); resubmit a FAILED one once; when new CSVs arrived, rerun src/a6/analyse.py
(data/processed/a6/site_effects.csv, analysis_latest.log). Every step is wrapped, so one error never stops the loop.
Exits when every eligible site has a CSV or has failed twice.

Usage (keeps the Mac from idle-sleeping):
  caffeinate -i nohup python3 -u src/a6/run_all.py >> data/processed/a6/run_all.log 2>&1 &
"""
import json
import os
import subprocess
import sys
import time
import traceback

import ee
import geopandas as gpd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from a6 import passes as P  # noqa: E402

PFX, POLL, MAX_QUEUED = "a6s_", 300, 10
BUDGET_EECU_H = 850  # (old monthly stop; replaced 2026-12-07 by the run cap below)
# Run cap (user go 2026-12-07 "burn through"; memory compute-budget-rules): EECU-h of a6s_ tasks started since RUN_START
# PLUS worst case for every queued/running task must stay under RUN_CAP_H. WORST_H = 12 (max measured without
# tileScale=8 was 8.7). Set RUN_CAP_H from the one-site test before starting.
RUN_START_MS = int(os.environ.get("RUN_START_MS", 0))
RUN_CAP_H = float(os.environ.get("RUN_CAP_H", 0))
WORST_H = float(os.environ.get("WORST_H", 12))
AUTO_ANALYSE = False  # no rerun of the superseded analysis; Amendment 4 analysis is run by hand once validated
PRIORITY = ["458", "498"]  # Amendment 2 case-study sites first (352 is already local)
OPFX, PARTS = "a6o_", "data/processed/a6/passes/parts"  # memory fallback: one task per orbit, "a6o_<code>_<orbit>"
STATE = "data/processed/a6/run_all_state.json"


def log(*a):
    print(time.strftime("%Y-%m-%d %H:%M"), *a, flush=True)


def have(code):
    return os.path.exists(f"{P.OUT}/{code}.csv")


def main():
    geoms = gpd.read_file("data/processed/a6/geoms.gpkg")
    try:
        st = json.load(open(STATE))
    except Exception:
        st = {"fails": {}}
    st.setdefault("split", {})  # code -> orbits submitted one per task
    n_seen = -1
    while True:
        try:
            elig = list(P.eligible().code)  # tallest first
            elig = [c for c in PRIORITY if c in elig] + [c for c in elig if c not in PRIORITY]
            tasks = {}
            for t in ee.data.getTaskList():  # newest first
                if t["description"].startswith(PFX):
                    tasks.setdefault(t["description"][len(PFX):], t)
            for c, t in tasks.items():
                if t["state"] == "COMPLETED" and not have(c):
                    try:
                        P.fetch(c, prefix=PFX)
                        import pandas as pd
                        d = pd.read_csv(f"{P.OUT}/{c}.csv")
                        log(f"{c} downloaded: {len(d)} rows, zones {sorted(d.zone.unique())}, orbits {sorted(d.orbit.unique())}; {t.get('batch_eecu_usage_seconds', 0) / 3600:.2f} EECU-h, "
                            f"{(t['update_timestamp_ms'] - t['start_timestamp_ms']) / 60000:.0f} min")
                    except Exception as e:
                        log("fetch", c, "error", str(e)[:150])
                elif t["state"] == "FAILED" and not have(c) and st["fails"].get(c + t["id"]) is None:
                    st["fails"][c + t["id"]] = 1
                    st["fails"][c] = st["fails"].get(c, 0) + 1
                    log(f"{c} FAILED ({st['fails'][c]}x): {t.get('error_message', '')[:200]}")
                    if "memory" in t.get("error_message", "").lower() and c not in st["split"]:
                        st["fails"][c] = 2  # whole-site job will not fit; never resubmit it whole
                        try:
                            orbs = P.orbits_for(c, geoms)
                            for o in orbs:
                                P.submit_stacked(c, geoms, prefix=OPFX, only=[o], name=f"{c}_{o}")
                            st["split"][c] = orbs
                            log(f"{c} split into one task per orbit: {orbs}")
                        except Exception as e:
                            log("split", c, "error", str(e)[:200])
            # per-orbit parts: fetch, then join into the site CSV once every orbit is in
            otasks = {}
            for t in ee.data.getTaskList():
                if t["description"].startswith(OPFX):
                    otasks.setdefault(t["description"][len(OPFX):], t)
            for c, orbs in st["split"].items():
                if have(c):
                    continue
                for o in orbs:
                    t = otasks.get(f"{c}_{o}")
                    if t and t["state"] == "COMPLETED" and not os.path.exists(f"{PARTS}/{c}_{o}.csv"):
                        try:
                            P.fetch(f"{c}_{o}", prefix=OPFX, out=PARTS)
                        except Exception as e:
                            log("fetch part", c, o, "error", str(e)[:150])
                    elif t and t["state"] == "FAILED" and st["fails"].get(f"{c}_{o}{t['id']}") is None:
                        st["fails"][f"{c}_{o}{t['id']}"] = 1
                        log(f"{c} orbit {o} FAILED: {t.get('error_message', '')[:200]} (site left out)")
                if all(os.path.exists(f"{PARTS}/{c}_{o}.csv") for o in orbs):
                    import pandas as pd
                    d = pd.concat([pd.read_csv(f"{PARTS}/{c}_{o}.csv") for o in orbs]).sort_values(["zone", "date", "orbit"])
                    d.to_csv(f"{P.OUT}/{c}.csv.tmp", index=False)
                    os.replace(f"{P.OUT}/{c}.csv.tmp", f"{P.OUT}/{c}.csv")
                    log(f"{c} joined from per-orbit parts: {len(d)} rows, orbits {sorted(d.orbit.unique())}")
            m0 = time.mktime(time.strptime(time.strftime("%Y-%m-01"), "%Y-%m-%d")) * 1000
            used = sum(t.get("batch_eecu_usage_seconds", 0) for t in ee.data.getTaskList()
                       if t.get("start_timestamp_ms", 0) >= m0) / 3600
            queued = sum(1 for t in tasks.values() if t["state"] in ("READY", "RUNNING"))
            run_used = sum(t.get("batch_eecu_usage_seconds", 0) for t in ee.data.getTaskList()
                           if t["description"].startswith((PFX, OPFX)) and t.get("start_timestamp_ms", t.get("creation_timestamp_ms", 0)) >= RUN_START_MS) / 3600
            for c in elig:
                if queued >= MAX_QUEUED:
                    break
                if run_used + (queued + 1) * WORST_H > RUN_CAP_H:
                    log(f"run cap: {run_used:.0f} used + {queued + 1} x {WORST_H:g} worst case > {RUN_CAP_H:g}; not submitting more")
                    break
                t = tasks.get(c)
                if have(c) or st["fails"].get(c, 0) >= 2 or (t and t["state"] in ("READY", "RUNNING", "COMPLETED")):
                    continue
                try:
                    P.submit_stacked(c, geoms, prefix=PFX)
                    queued += 1
                except Exception as e:
                    st["fails"][c] = st["fails"].get(c, 0) + 1
                    log("submit", c, "error", str(e)[:200])
            json.dump(st, open(STATE, "w"))
            n = sum(have(c) for c in elig)
            states = {}
            for c in elig:
                s = "local" if have(c) else tasks.get(c, {}).get("state", "not submitted")
                states[s] = states.get(s, 0) + 1
            log(f"progress {n}/{len(elig)} {states}; {used:.0f} EECU-h used this month; {run_used:.1f} this run (cap {RUN_CAP_H:g})")
            if AUTO_ANALYSE and n != n_seen:
                n_seen = n
                try:
                    r = subprocess.run([sys.executable, "src/a6/analyse.py"], capture_output=True, text=True, timeout=1800)
                    open("data/processed/a6/analysis_latest.log", "w").write(r.stdout + r.stderr)
                    for line in r.stdout.splitlines():
                        if line.startswith(("Z1", "Z2")):
                            log("analysis:", line)
                except Exception as e:
                    log("analysis error", str(e)[:200])
            def finished(c):
                if have(c):
                    return True
                if c in st["split"]:  # done only when no part is still queued or running
                    return not any(otasks.get(f"{c}_{o}", {}).get("state") in ("READY", "RUNNING") for o in st["split"][c])
                return st["fails"].get(c, 0) >= 2
            if all(finished(c) for c in elig):
                log("ALL DONE", n, "of", len(elig), "sites; failed twice:", [c for c in elig if not have(c)])
                return
        except Exception:
            log("loop error", traceback.format_exc()[-400:])
        time.sleep(POLL)


if __name__ == "__main__":
    main()
