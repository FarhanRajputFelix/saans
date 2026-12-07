"""Bias correction from each city's recent errors: forecast_corrected(t) = forecast(t) - lambda * mean error of the forecasts whose
outcome is already known at t (issued between t-24h-K and t-24h). Settings chosen on the 2023-24 validation season, then tested."""
import json
import os
import sys

import lightgbm as lgb
import numpy as np
import pandas as pd

os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # repository root
sys.path.insert(0, os.getcwd())
from saans.config import PROCESSED  # noqa: E402

feat = pd.read_parquet(PROCESSED / "features.parquet")
GROUPS = json.loads((PROCESSED / "feature_groups.json").read_text())["groups"]
FEATURES = sum(GROUPS.values(), [])
t = feat.time_utc
PARAMS = dict(learning_rate=0.03, num_leaves=63, min_child_samples=50, subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
              reg_lambda=1.0, n_estimators=3000, verbose=-1, objective="regression",
              monotone_constraints=[1 if f in GROUPS["Upwind fires"] else 0 for f in FEATURES])
TRAIN_END = pd.Timestamp("2024-09-28", tz="UTC")
VALID = (t >= "2023-10-01") & (t < "2024-02-01")
ok = feat.target_24h.notna() & feat.target_48h.notna() & feat.pm25_24h.notna()
train_all = feat[(t < TRAIN_END) & ok]
fit_part, valid_part = train_all[~VALID.loc[train_all.index]], train_all[VALID.loc[train_all.index]]

out = {}
for target in ["target_24h", "target_48h"]:
    probe = lgb.LGBMRegressor(**PARAMS).fit(fit_part[FEATURES], fit_part[target] - fit_part.pm25_24h, eval_X=valid_part[FEATURES],
                                            eval_y=valid_part[target] - valid_part.pm25_24h, callbacks=[lgb.early_stopping(100, verbose=False)])
    final = lgb.LGBMRegressor(**dict(PARAMS, n_estimators=max(probe.best_iteration_, 50))).fit(train_all[FEATURES], train_all[target] - train_all.pm25_24h)
    out[target] = (probe, final)

lead = {"target_24h": 24, "target_48h": 48}   # hours until a forecast's outcome is fully known


def corrected(df, model, target, K_days, lam):
    """Forecasts for df's rows, corrected with each city's mean error over forecasts whose outcome was known at issue time."""
    d = df[df.pm25_24h.notna()].copy()
    d["pred"] = d.pm25_24h + model.predict(d[FEATURES])
    d["err"] = d.pred - d[target]
    res = []
    for city, c in d.groupby("city"):
        e = c.set_index("time_utc").err.sort_index()
        known = e.copy(); known.index = known.index + pd.Timedelta(hours=lead[target])   # available from issue time + lead
        roll = known.rolling(f"{K_days}D", min_periods=24).mean()
        bias = roll.reindex(c.time_utc, method="ffill").to_numpy()
        res.append(c.assign(bias=np.nan_to_num(bias), corr=c.pred.to_numpy() - lam * np.nan_to_num(bias)))
    return pd.concat(res)


def score(d, target, col):
    d = d[d[target].notna()]
    return (d[col] - d[target]).abs().mean(), (d.pm25_24h - d[target]).abs().mean()


# 1) choose K and lambda on the validation season with the probe models (which never saw 2023-24)
span_v = feat[(t >= "2023-09-01") & (t < "2024-02-01")]
best = {}
for target in ["target_24h", "target_48h"]:
    probe = out[target][0]
    grid = []
    for K in [2, 3, 5, 7, 10, 14]:
        for lam in [0.25, 0.5, 0.75, 1.0]:
            d = corrected(span_v, probe, target, K, lam)
            d = d[(d.time_utc >= "2023-10-01")]
            m, _ = score(d, target, "corr")
            grid.append((m, K, lam))
    base, _ = score(corrected(span_v, probe, target, 3, 0)[lambda x: x.time_utc >= "2023-10-01"], target, "pred")
    best[target] = min(grid)
    print(f"{target}: validation MAE without correction {base:.2f}; best with correction {best[target][0]:.2f} at K={best[target][1]} days, lambda={best[target][2]}")

# 2) test on both seasons with the final models (trained to Sep 2024)
pd.set_option("display.width", 200)
for season, (a, b) in {"2024-25": ("2024-09-01", "2025-02-01"), "2025-26": ("2025-09-01", "2026-02-01")}.items():
    span = feat[(t >= a) & (t < b)]
    for target in ["target_24h", "target_48h"]:
        _, K, lam = best[target]
        d = corrected(span, out[target][1], target, K, lam)
        d = d[(d.time_utc >= f"{a[:4]}-10-01") & d[target].notna()]
        rows = []
        for city, c in d.groupby("city"):
            m0, p = score(c, target, "pred"); m1, _ = score(c, target, "corr")
            rows.append({"city": city, "hours": len(c), "MAE_now": round(m0, 1), "MAE_corrected": round(m1, 1), "MAE_persistence": round(p, 1),
                         "bias_now": round((c.pred - c[target]).mean(), 1), "bias_corrected": round((c["corr"] - c[target]).mean(), 1)})
        r = pd.DataFrame(rows)
        w = lambda col: np.average(r[col], weights=r.hours)
        print(f"\n=== {season}, {target}: skill now {1 - w('MAE_now') / w('MAE_persistence'):+.1%} -> with correction {1 - w('MAE_corrected') / w('MAE_persistence'):+.1%}")
        print(r.to_string(index=False))
