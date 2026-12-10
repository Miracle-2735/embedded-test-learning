# -*- coding: utf-8 -*-
"""
make_figures.py —— 生成 README 用的两张图
用法: python make_figures.py
依赖: pandas numpy matplotlib
"""
import os, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
from pwm_stat import load_wave, stat

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "images")
os.makedirs(OUT, exist_ok=True)

plt.rcParams["figure.dpi"] = 160
plt.rcParams["axes.grid"] = True
plt.rcParams["grid.alpha"] = 0.3

# ---------- 图 1：不同占空比的波形叠放 ----------
files = [("pwm2.csv", "Duty 25.2%"), ("pwm1.csv", "Duty 49.7%"),
         ("pwm3.csv", "Duty 75.2%")]
fig, axes = plt.subplots(len(files), 1, figsize=(9, 6.6), sharex=True)
for ax, (f, label) in zip(axes, files):
    df = load_wave(os.path.join(DATA, f))
    r = stat(df)
    t = (df["time"].values - df["time"].values[0]) * 1000  # us
    v = df["volt"].values
    ax.plot(t, v, lw=1.1, color="#0a7d5a")
    ax.axhline(0, color="gray", lw=0.6)
    ax.set_ylim(-0.6, 3.6)
    ax.set_ylabel("Volt (V)")
    ax.set_title(f"{label}    Vpp={r['Vpp(V)']:.3f} V    "
                 f"Avg={r['平均(V)']:.3f} V    f={r['频率(Hz)']:.0f} Hz",
                 loc="left", fontsize=9, color="#333333")
axes[-1].set_xlabel("Time (us)")
fig.suptitle("STM32F103C8T6 PWM captured by RIGOL DS1102E (1 kHz, 600 points)",
             fontsize=10.5, y=1.0)
fig.tight_layout(rect=[0, 0, 1, 0.97])
fig.savefig(os.path.join(OUT, "waveform_duty.png"), bbox_inches="tight")
plt.close(fig)

# ---------- 图 2：平均值随占空比线性变化 ----------
duty, avg, theory = [], [], []
for f in ["pwm1.csv", "pwm2.csv", "pwm3.csv", "pwm4.csv"]:
    df = load_wave(os.path.join(DATA, f))
    r = stat(df)
    duty.append(r["占空比(%)"])
    avg.append(r["平均(V)"])
    theory.append(r["高电平均值(V)"] * r["占空比(%)"] / 100
                  + r["低电平均值(V)"] * (1 - r["占空比(%)"] / 100))

order = np.argsort(duty)
duty, avg, theory = np.array(duty)[order], np.array(avg)[order], np.array(theory)[order]

fig, ax = plt.subplots(figsize=(6.6, 4.4))
ax.plot(duty, theory, "-", lw=1.6, color="#888888",
        label="Theoretical: Vh*D + Vl*(1-D)")
ax.plot(duty, avg, "o", ms=8, color="#c0504d", label="Measured average")
for i, (d, a) in enumerate(zip(duty, avg)):
    dy = 12 if i % 2 == 0 else -20
    ax.annotate(f"{a:.3f}V", (d, a), textcoords="offset points",
                xytext=(0, dy), ha="center", fontsize=8)
ax.set_xlabel("Duty cycle (%)")
ax.set_ylabel("Average voltage (V)")
ax.set_title("Average voltage vs. duty cycle: measured matches theory", fontsize=10)
ax.legend(fontsize=8.5, loc="upper left")
ax.set_xlim(15, 90)
ax.set_ylim(0, 2.5)
fig.tight_layout()
fig.savefig(os.path.join(OUT, "duty_vs_average.png"), bbox_inches="tight")
plt.close(fig)

print("saved:", os.listdir(OUT))