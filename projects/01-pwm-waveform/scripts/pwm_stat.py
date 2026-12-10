# -*- coding: utf-8 -*-
"""
pwm_stat.py —— 用 Python 分析示波器导出的 PWM 波形
用法:
    python pwm_stat.py pwm1.csv      # 分析单个文件
    python pwm_stat.py 全部           # 批量分析当前目录所有 csv
依赖: pandas numpy
"""
import sys, re, io, os, glob
import numpy as np
import pandas as pd


def load_wave(path):
    """读 RIGOL 导出的 CSV，自动容错编码和表头。"""
    # 1) 编码容错：RIGOL 老机型多为 GBK
    for enc in ("gbk", "utf-8-sig", "utf-8", "latin-1"):
        try:
            with open(path, "r", encoding=enc) as f:
                lines = f.readlines()
            break
        except UnicodeDecodeError:
            continue

    # 2) 定位数据起始行：前两个字段都能转数字的第一行
    start = 0
    for i, ln in enumerate(lines):
        s = ln.strip()
        if not s:
            continue
        parts = [p.strip() for p in re.split(r"[,\t;]", s)]
        if len(parts) >= 2:
            try:
                float(parts[0]); float(parts[1])
                start = i
                break
            except ValueError:
                pass

    # 3) 只取前两列（时间、电压）
    df = pd.read_csv(io.StringIO("".join(lines[start:])),
                     sep=r"[,\t;]", engine="python", header=None)
    df = df.iloc[:, :2]
    df.columns = ["time", "volt"]
    df = df.apply(pd.to_numeric, errors="coerce").dropna()
    return df.reset_index(drop=True)


def read_scope_stat(path):
    """抠出示波器自己写在 CSV 里的统计值，用于对账。"""
    keys = {"MAX": "Vmax", "MIN": "Vmin", "AVERAGE": "平均", "VPP": "Vpp"}
    out = {}
    for enc in ("gbk", "utf-8-sig", "utf-8", "latin-1"):
        try:
            text = open(path, "r", encoding=enc).read()
            break
        except UnicodeDecodeError:
            continue
    for line in text.splitlines():
        for k, name in keys.items():
            m = re.search(k + r"\s*[：:]\s*,?\s*(-?\d+\.?\d*)", line, re.I)
            if m:
                out[name] = float(m.group(1))
    return out


def stat(df):
    t, v = df["time"].values, df["volt"].values
    n = len(v)
    vmax, vmin = float(v.max()), float(v.min())

    # 用中点做门限，把点分成高电平组和低电平组
    mid = (vmax + vmin) / 2
    high, low = v[v > mid], v[v <= mid]

    # 频率：找所有上升沿，用相邻上升沿的间隔求平均周期
    idx = np.where((v[:-1] <= mid) & (v[1:] > mid))[0]
    if len(idx) >= 2:
        period = float(np.diff(t[idx]).mean())
        freq = 1 / period if period > 0 else float("nan")
    else:
        period, freq = float("nan"), float("nan")

    span = float(t[-1] - t[0])

    return {
        "点数": n,
        "记录时长(ms)": span * 1000,
        "点间隔(us)": span / (n - 1) * 1e6,
        "Vmax(V)": vmax,
        "Vmin(V)": vmin,
        "Vpp(V)": vmax - vmin,
        "平均(V)": float(v.mean()),
        "高电平均值(V)": float(high.mean()),
        "低电平均值(V)": float(low.mean()),
        "高点数": int(len(high)),
        "低点数": int(len(low)),
        "占空比(%)": float(len(high) / n * 100),
        "频率(Hz)": freq,
    }


def cpk(values, usl, lsl):
    """过程能力指数。values: 一组测量值，每个样本一个数"""
    v = np.asarray(values, dtype=float)
    n = len(v)
    mu = float(v.mean())
    sigma = float(v.std(ddof=1))        # 样本标准差，分母是 n-1
    if n < 2 or sigma <= 0:
        return {"n": n, "均值": mu, "标准差": sigma,
                "Cp": float("nan"), "CPU": float("nan"),
                "CPL": float("nan"), "Cpk": float("nan")}
    cp  = (usl - lsl) / (6 * sigma)     # 潜在能力：只看宽度
    cpu = (usl - mu) / (3 * sigma)      # 上限侧
    cpl = (mu - lsl) / (3 * sigma)      # 下限侧
    return {"n": n, "均值": mu, "标准差": sigma,
            "Cp": cp, "CPU": cpu, "CPL": cpl, "Cpk": min(cpu, cpl)}


def show(path):
    df = load_wave(path)
    res = stat(df)
    line = "=" * 50
    print(f"\n{line}\n文件: {os.path.basename(path)}    采样点: {res['点数']}\n{line}")
    for k, val in res.items():
        if k == "点数":
            continue
        print(f"{k:>14}: {val:.4f}" if isinstance(val, float) else f"{k:>14}: {val}")

    ref = read_scope_stat(path)
    if ref:
        print(f"\n{'-' * 50}\n对账：Python 算的  vs  示波器屏幕自己算的\n{'-' * 50}")
        for mine, theirs in [("Vmax(V)", "Vmax"), ("Vmin(V)", "Vmin"),
                             ("Vpp(V)", "Vpp"), ("平均(V)", "平均")]:
            if theirs in ref:
                print(f"{mine:>14}: {res[mine]:>9.4f}   |  仪器 {ref[theirs]:>9.4f}"
                      f"   差 {res[mine] - ref[theirs]:+.4f}")
    else:
        print("\n（这个文件没有示波器自带的统计行，跳过对账）")


def find_csvs():
    """在 当前目录 / ../data / ./data 中找 csv，返回可用列表"""
    for d in (".", os.path.join("..", "data"), "data"):
        if os.path.isdir(d):
            fs = [os.path.join(d, f) for f in os.listdir(d)
                  if f.lower().endswith(".csv")]
            if fs:
                return sorted(fs)
    return []


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "全部"

    if arg.lower() == "cpk":
        usl = float(sys.argv[2]) if len(sys.argv) > 2 else 3.20
        lsl = float(sys.argv[3]) if len(sys.argv) > 3 else 2.80
        files = find_csvs()
        vals = []
        for f in sorted(files):
            vals.append(stat(load_wave(f))["Vpp(V)"])
        print(f"规格: LSL={lsl}  USL={usl}   样本数 n={len(vals)}")
        print("各样本 Vpp(V): " + "  ".join(f"{x:.4f}" for x in vals))
        r = cpk(vals, usl, lsl)
        print("-" * 46)
        for k, val in r.items():
            print(f"{k:>8}: {val:.4f}" if isinstance(val, float) else f"{k:>8}: {val}")
        c = r["Cpk"]
        if c == c:
            if c >= 1.67:   v = "优秀（可放宽检验）"
            elif c >= 1.33: v = "良好（量产通常要求）"
            elif c >= 1.00: v = "勉强（需改善）"
            else:           v = "不合格（必须整改）"
            print(f"\n判定: {v}")
        print(f"\n提醒: n={len(vals)} 太少，Cpk 的置信区间极宽，以上结果只能验证算法，不能作为判定依据。")
        sys.exit()
    if arg.lower() in ("全部", "all", "*"):
        files = find_csvs()
        if not files:
            print("没找到 csv 文件，请把 CSV 放在当前目录、data/ 或 ../data/ 下")
            sys.exit()
        for f in sorted(files):
            show(f)
    else:
        show(arg)