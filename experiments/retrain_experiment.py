"""Does retraining with newer data improve the 2025-26 forecasts? Model A (train to Sep 2024) vs Model B (train to Sep 2025)."""
import json
import os
import sys

import lightgbm as lgb
import numpy as np
import pandas as pd

os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # repository root
sys.path.insert(0, os.getcwd())
from saans.aqi import HAZARDOUS_PM25  # noqa: E402
from saans.config import PROCESSED  # noqa: E402

feat = pd.read_parquet(PROCESSED / "features.parquet")
GROUPS = json.loads((PROCESSED / "feature_groups.json").read_text())["groups"]
FEATURES = sum(GROUPS.values(), [])
t = feat.time_utc
PARAMS = dict(learning_rate=0.03, num_leaves=63, min_child_samples=50, subsample=0.8, subsample_freq=1,
              colsample_bytree=0.8, reg_lambda=1.0, n_estimators=3000, verbose=-1)
MONO = [1 if f in GROUPS["Upwind fires"] else 0 for f in FEATURES]
test = feat[(t >= "2025-10-01") & (t < "2026-02-01")]


def setup(train_end, valid_start, valid_end):
    tr = feat[(t < train_end) & feat.target_24h.notna() & feat.target_48h.notna() & feat.pm25_24h.notna()]
    v = (tr.time_utc >= valid_start) & (tr.time_utc < valid_end)
    return tr, tr[~v], tr[v]


def fit_change(tr, fit_part, valid_part, target):
    p = dict(PARAMS, objective="regression", monotone_constraints=MONO)
    probe = lgb.LGBMRegressor(**p).fit(fit_part[FEATURES], fit_part[target] - fit_part.pm25_24h,
                                       eval_X=valid_part[FEATURES], eval_y=valid_part[target] - valid_part.pm25_24h,
                                       callbacks=[lgb.early_stopping(100, verbose=False)])
    n = max(probe.best_iteration_, 50)
    m = lgb.LGBMRegressor(**dict(p, n_estimators=n)).fit(tr[FEATURES], tr[target] - tr.pm25_24h)
    return m, n


def fit_clf(tr, fit_part, valid_part):
    p = dict(PARAMS, objective="binary")
    probe = lgb.LGBMClassifier(**p).fit(fit_part[FEATURES], fit_part.hazard_24h, eval_X=valid_part[FEATURES], eval_y=valid_part.hazard_24h,
                                        callbacks=[lgb.early_stopping(100, verbose=False)])
    pv = probe.predict_proba(valid_part[FEATURES])[:, 1]
    yv = valid_part.hazard_24h.to_numpy()
    grid = np.arange(0.1, 0.91, 0.05)
    f1 = lambda y, h: 2 * ((y == 1) & h).sum() / max(2 * ((y == 1) & h).sum() + ((y == 0) & h).sum() + ((y == 1) & ~h).sum(), 1)
    th = float(grid[np.argmax([f1(yv, pv >= g) for g in grid])])
    m = lgb.LGBMClassifier(**dict(p, n_estimators=max(probe.best_iteration_, 50))).fit(tr[FEATURES], tr.hazard_24h)
    return m, th


rows, crows = [], []
for name, (te, vs, ve) in {"A: train to Sep 2024": ("2024-09-28", "2023-10-01", "2024-02-01"),
                            "B: train to Sep 2025": ("2025-09-28", "2024-10-01", "2025-02-01")}.items():
    tr, fp, vp = setup(pd.Timestamp(te, tz="UTC"), vs, ve)
    for target, h in [("target_24h", "24 h"), ("target_48h", "48 h")]:
        m, n = fit_change(tr, fp, vp, target)
        d = test[test[target].notna() & test.pm25_24h.notna()]
        pred = d.pm25_24h.to_numpy() + m.predict(d[FEATURES])
        for city, idx in d.groupby("city").groups.items():
            c = d.loc[idx]
            e_m = np.abs(pred[d.index.get_indexer(idx)] - c[target]).mean()
            e_p = np.abs(c.pm25_24h - c[target]).mean()
            bias = (pred[d.index.get_indexer(idx)] - c[target]).mean()
            rows.append({"model": name, "horizon": h, "city": city, "hours": len(c), "MAE": e_m, "MAE_pers": e_p, "bias": bias, "trees": n})
    clf, th = fit_clf(tr, fp, vp)
    d = test[test.hazard_24h.notna() & test.pm25_24h.notna()]
    y = d.hazard_24h.to_numpy(); w = clf.predict_proba(d[FEATURES])[:, 1] >= th
    tp, fp_, fn, tn = ((y == 1) & w).sum(), ((y == 0) & w).sum(), ((y == 1) & ~w).sum(), ((y == 0) & ~w).sum()
    crows.append({"model": name, "threshold": th, "hit_rate": tp / (tp + fn), "false_alarm_rate": fp_ / (fp_ + tn), "F1": 2 * tp / (2 * tp + fp_ + fn)})
    print(f"{name}: {len(tr):,} training rows, cities {sorted(tr.city.unique())}")

r = pd.DataFrame(rows)
pd.set_option("display.width", 200)
for h in ["24 h", "48 h"]:
    x = r[r.horizon == h]
    per_city = x.pivot_table(index="city", columns="model", values=["MAE", "bias"]).round(1)
    per_city["MAE_persistence"] = x.groupby("city").MAE_pers.first().round(1)
    print(f"\n=== 2025-26, {h}: MAE and bias by city"); print(per_city.to_string())
    for name, g in x.groupby("model"):
        mae = np.average(g.MAE, weights=g.hours); pers = np.average(g.MAE_pers, weights=g.hours)
        print(f"   {name}: overall MAE {mae:.2f} vs persistence {pers:.2f} -> skill {1 - mae / pers:+.1%}")
print("\n=== hazard warnings, 2025-26"); print(pd.DataFrame(crows).round(3).to_string(index=False))
