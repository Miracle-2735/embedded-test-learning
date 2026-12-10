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


def find_csvs():
    """按优先级找 csv：当前目录 → ../data → data，都没找到就往下递归搜。
    这样脚本放在 scripts/ 里、数据放在 data/ 里，或者从仓库根目录跑，都能用。"""
    for d in (".", os.path.join("..", "data"), "data"):
        files = sorted(f for f in glob.glob(os.path.join(d, "*.csv")))
        if files:
            return files
    # 兜底：从当前位置往下递归找
    return sorted(glob.glob(os.path.join("**", "*.csv"), recursive=True))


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


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "全部"

    if arg.lower() == "cpk":
        # 闸门一：规格必须由人给出。默认值等于自己出题自己打分。
        if len(sys.argv) < 4:
            print("Cpk 必须显式给出规格：")
            print("    python pwm_stat.py cpk <USL> <LSL>")
            print("    例：python pwm_stat.py cpk 3.20 2.80")
            print("\n为什么不给默认值：")
            print("  规格来自图纸、客户要求或产品标准，不是分析者能决定的。")
            print("  自己设一个规格再算 Cpk，等于自己出题自己打分，数字再漂亮也没有意义。")
            sys.exit(1)

        usl, lsl = float(sys.argv[2]), float(sys.argv[3])
        if usl <= lsl:
            print("USL 必须大于 LSL，请检查输入")
            sys.exit(1)

        files = find_csvs()
        if not files:
            print("没找到 csv 文件（已查找当前目录、../data、data）")
            sys.exit()

        recs = []
        for f in files:
            r0 = stat(load_wave(f))
            recs.append((f, r0["Vpp(V)"], r0["占空比(%)"], r0["频率(Hz)"]))
        vals = [x[1] for x in recs]
        tol = usl - lsl

        print(f"规格: LSL={lsl}  USL={usl}   公差带={tol:.4f} V   样本数 n={len(vals)}")
        print(f"{'文件':<14}{'Vpp(V)':>10}{'占空比(%)':>12}{'频率(Hz)':>12}")
        for f, vpp, duty, fq in recs:
            print(f"{f:<14}{vpp:>10.4f}{duty:>12.4f}{fq:>12.2f}")

        r = cpk(vals, usl, lsl)
        print("-" * 46)
        for k, val in r.items():
            print(f"{k:>8}: {val:.4f}" if isinstance(val, float) else f"{k:>8}: {val}")

        # ---------- 三道闸门：任何一道不过，就不出结论 ----------
        SCOPE_DC_ERR = 0.24   # DS1102E 直流误差 ±3%×8V 满量程（1 V/div 下约 ±0.24 V）
        blockers = []

        duties = [x[2] for x in recs]
        if max(duties) - min(duties) > 1.0:
            blockers.append(
                f"占空比跨度 {max(duties) - min(duties):.2f}%，这些样本来自不同工况。"
                f"Cpk 的 σ 必须是同一过程的重复波动，现在 σ 混进了工况差异")

        if len(vals) < 30:
            blockers.append(f"n={len(vals)}，远低于 30。Cpk 的置信区间极宽，样本少时算出的数接近随机数")

        if tol < 4 * SCOPE_DC_ERR:
            blockers.append(
                f"公差带 {tol:.3f} V 小于仪器误差量级（1 V/div 下约 ±{SCOPE_DC_ERR:.2f} V）。"
                f"测量系统误差已大于被测公差，此时 Cpk 反映的是仪器，不是过程")

        print()
        if blockers:
            print("判定：不可判定 —— 前提不成立")
            for i, b in enumerate(blockers, 1):
                print(f"  {i}. {b}")
            print("\n上面的 Cp / CPU / CPL / Cpk 只能用来验证算法是否写对，不能作为质量判定依据。")
        else:
            c = r["Cpk"]
            if c >= 1.67:   verdict = "优秀（能力富余，是否放宽检验由质量部门决定）"
            elif c >= 1.33: verdict = "良好（量产通常要求）"
            elif c >= 1.00: verdict = "勉强（需改善）"
            else:           verdict = "不合格（必须整改）"
            print(f"判定：{verdict}")
        sys.exit()
    if arg.lower() in ("全部", "all", "*"):
        files = find_csvs()
        if not files:
            print("没找到 csv 文件（已查找当前目录、../data、data）")
            sys.exit()
        for f in sorted(files):
            show(f)
    else:
        show(arg)