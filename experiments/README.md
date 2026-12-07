# Accuracy experiments

Two attempts to improve the forecasts, run after the main evaluation (notebook 05). Their settings were chosen on the 2023-24 validation season, never on the test seasons.

| Script | What it tests | Result (next-24-hour skill against persistence) |
|---|---|---|
| `retrain_experiment.py` | Retrain with data up to September 2025 (2024-25 used for early stopping), then test on 2025-26 | Worse: +1.6% against +6.8%; its warnings caught 60% of hazardous hours against 93% |
| `bias_experiment.py` | Correct each forecast by half the city's mean error over the previous 10 days (only errors already known at issue time) | Mixed: 2025-26 rises to +9.2% from +6.8% and Lahore is fixed (MAE 25.3 against 26.1 for persistence), but 2024-25 falls to +13.4% from +13.7% and the 48-hour forecast loses about half a point |

Neither change improved the forecasts consistently, so the model of notebook 05 is kept.

Run from the repository root, for example `python experiments/retrain_experiment.py` (a few minutes each).
