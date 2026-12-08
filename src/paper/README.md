# Paper analyses

Scripts behind the working paper *Removing low weirs does not raise flood levels: hydraulic and gauge evidence from Spain*. All were added after the frozen analysis plan and are post hoc. Run them from the repository root, in this order:

| Script | What it does | Output (`exports/paper/`) |
|---|---|---|
| `collect_runs.py` | Collects every central and sensitivity run for Villagonzalo (N06) and Ribadesella (N10) into one table | `all_runs.csv` |
| `spain_reach.py` | Estimates how far upstream each of 161 weirs removed in 2016–2021 raised the water (P / S, upper 3.2 × P / S) | `spain_reach.csv` |
| `storage.py` | Extra water held upstream of the weir in 2-, 10- and 100-year floods, in m³ and minutes of flow | `storage.csv` |
| `calibration_test.py` | Brings the no-weir model at Villagonzalo into line with the GFM flood map of 14 Feb 2026 by raising flow or roughness, and recomputes the weir's effect | `calibration_test.csv` |
| `figures_model.py` | Figures from the model exports: rise against flow, backwater profile, gauges, map check | `fig_*.pdf`, `fig_*.png` |
| `figures_extra.py` | Figures from the tables above: common scale, Spain-wide reach, calibration test | `fig_*.pdf`, `fig_*.png` |

```
python3 src/paper/collect_runs.py
python3 src/paper/spain_reach.py
python3 src/paper/storage.py
python3 src/paper/calibration_test.py
python3 src/paper/figures_model.py exports/writeup_figures/ exports/paper data/processed/hydraulics/run_N06.npz
python3 src/paper/figures_extra.py exports/paper exports/paper
```

Return periods are GloFAS v4 reanalysis flows (1997–2026) at both sites. Terrain-derived values inherit FABDEM's CC BY-NC-SA 4.0 licence (see `DATA_SOURCES.md`).
