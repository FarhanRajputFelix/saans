"""Draw the SAANS pipeline flowchart used in the reports (reports/figures/saans_flowchart.png)."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

OUT = Path(__file__).parent / "figures" / "saans_flowchart.png"
INK, MUTED = "#1f2430", "#5b6170"
FILL = {"data": "#e8f0fb", "py": "#e9f6ef", "ml": "#fdf1e3", "out": "#f3ecfa", "live": "#fbe9e9"}
EDGE = {"data": "#2a78d6", "py": "#1baf7a", "ml": "#eb6834", "out": "#7b52c7", "live": "#d03b3b"}

fig, ax = plt.subplots(figsize=(10, 12.6), dpi=200)
ax.set_xlim(0, 102)
ax.set_ylim(0, 126)
ax.axis("off")


def box(x, y, w, h, title, lines, kind):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.6", facecolor=FILL[kind],
                                edgecolor=EDGE[kind], linewidth=1.6))
    ax.text(x + w / 2, y + h - 2.3, title, ha="center", va="top", fontsize=10.5, fontweight="bold", color=INK)
    ax.text(x + w / 2, y + h - 5.6, "\n".join(lines), ha="center", va="top", fontsize=8.4, color=MUTED, linespacing=1.35)
    return (x, y, w, h)


def arrow(p, q, color=INK, style="-|>", ls="-"):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle=style, mutation_scale=14, color=color, linewidth=1.5, linestyle=ls,
                                 shrinkA=2, shrinkB=2))


# 1. data sources
src = [("OpenAQ sensors", ["PM2.5 and PM10", "200 sensors, 5 cities"]),
       ("NASA FIRMS", ["VIIRS + MODIS", "satellite fire detections"]),
       ("Open-Meteo (ERA5)", ["hourly weather", "wind, humidity, mixing"]),
       ("GDELT news", ["2,255 Pakistani", "smog headlines"])]
for i, (t, l) in enumerate(src):
    box(2 + i * 24.5, 112, 21.5, 11, t, l, "data")
ax.text(50, 125.4, "1 Jan 2020 to 31 Jan 2026 · Lahore, Faisalabad, Multan, Islamabad, Karachi", ha="center", fontsize=9, color=MUTED)

b2 = box(18, 96, 64, 10.5, "Python data collection", ["API requests in monthly or 5-day batches, retries on errors and quotas",
                                                       "2,048,724 raw records saved unchanged"], "py")
for i in range(4):
    arrow((12.75 + i * 24.5, 111.6), (50 + (i - 1.5) * 9, 106.9))
b3 = box(18, 79, 64, 12.5, "Cleaning and filtering (9 logged steps)", ["timestamps, units, nulls and invalid values, stuck sensors, spikes and dropouts,",
                                                                      "humidity-correction check, fire de-duplication, gaps, merge",
                                                                      "→ hourly master table: 266,760 city-hours"], "py")
arrow((50, 95.6), (50, 92.0))
b_llm = box(84, 79, 15, 12.5, "LLM events", ["news → 387 dated", "events (Gemini)", "76% accurate"], "ml")
arrow((93.5, 111.6), (91.5, 92.0), color=EDGE["ml"])
b4 = box(18, 64, 64, 10.5, "Feature engineering (44 features)", ["recent PM2.5 lags, Upwind Fire Exposure Index (wind-weighted),",
                                                                "Stagnation Index, weather, calendar and event flags"], "py")
arrow((50, 78.6), (50, 75.0))
arrow((91.5, 78.6), (82.4, 71.0), color=EDGE["ml"])
b5 = box(18, 46, 64, 13.5, "Machine learning (LightGBM)", ["24 h and 48 h forecasts of the change in PM2.5, with an 80% band",
                                                          "hazard classifier: will the next 24 h exceed AQI 300?",
                                                          "time split: train 2020 to Sep 2024, test 2024-25 and 2025-26",
                                                          "compared with persistence and a seasonal average"], "ml")
arrow((50, 63.6), (50, 60.0))
b6 = box(18, 30, 64, 11.5, "Explain and advise", ["SHAP: recent pollution, weather, upwind fires, calendar",
                                                   "what-if on fires · English and Urdu advisories (LLM, number-checked)"], "ml")
arrow((50, 45.6), (50, 42.0))
outs = [("Streamlit web dashboard", ["live + replay, 3D map"]), ("Power BI dashboard", ["6 pages, Power Query"]),
        ("Reports", ["data quality, evaluation"])]
for i, (t, l) in enumerate(outs):
    box(4 + i * 32, 13, 28, 9.5, t, l, "out")
    arrow((50, 29.6), (18 + i * 32, 23.0))
box(18, 0.8, 64, 8.4, "Live mode (daily)", ["fetch the last 4 days → same cleaning and features → forecast today"], "live")
arrow((82.4, 5.0), (100.5, 5.0), color=EDGE["live"], style="-")
arrow((100.5, 5.0), (100.5, 62.0), color=EDGE["live"], style="-")
arrow((100.5, 62.0), (82.6, 68.5), color=EDGE["live"], ls="--")
arrow((50, 12.6), (50, 9.6), color=EDGE["live"], style="<|-")
fig.savefig(OUT, bbox_inches="tight", facecolor="white")
print(OUT)
