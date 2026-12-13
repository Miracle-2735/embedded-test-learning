# -*- coding: utf-8 -*-
"""
DS1102E 导出的 CSV 波形，重算脉宽 / 周期 / 电平 / 上升时间。

为什么不用示波器屏上的读数：
    屏上的自动测量只给 3~4 位有效数字，而且受它内部算法的最低点数限制
    （边沿不满 4 个采样点就只报 "< N"）。导出 CSV 后自己按 50% 阈值找穿越点，
    判据可以定得比屏幕读数更严。

只依赖 Python 标准库，不用装 numpy。

用法：
    python analyze_waveform.py 波形.csv [更多csv...]
"""
import sys
from statistics import median


def load(path):
    """DS1102E 的 CSV：前两行是表头 X,CH1, / Second,Volt,，后面每行 时间,电压, """
    t, v = [], []
    with open(path, 'r', encoding='utf-8-sig', errors='ignore') as f:
        for i, line in enumerate(f):
            if i < 2:
                continue
            p = line.strip().strip(',').split(',')
            if len(p) < 2:
                continue
            try:
                t.append(float(p[0]))
                v.append(float(p[1]))
            except ValueError:
                continue
    return t, v


def analyze(path):
    t, v = load(path)
    n = len(t)
    step = (t[-1] - t[0]) / (n - 1)

    lo_v, hi_v = min(v), max(v)
    mid = (lo_v + hi_v) / 2
    med_lo = median([x for x in v if x < mid])
    med_hi = median([x for x in v if x > mid])
    amp = med_hi - med_lo
    thr = med_lo + 0.5 * amp

    rise = [i for i in range(1, n) if v[i - 1] < thr <= v[i]]
    fall = [i for i in range(1, n) if v[i - 1] > thr >= v[i]]

    print('=' * 66)
    print(path)
    print('  点数 %d  跨度 %.4f ms  采样间隔 %.4f us'
          % (n, (t[-1] - t[0]) * 1e3, step * 1e6))
    print('  低电平 %.3f V   高电平 %.3f V   摆幅 %.3f V' % (med_lo, med_hi, amp))
    print('  Vmax %.3f V  过冲 %.0f mV' % (hi_v, (hi_v - med_hi) * 1e3))

    # 上升时间 10%~90%
    if rise:
        i = rise[0]
        t10 = med_lo + 0.1 * amp
        t90 = med_lo + 0.9 * amp
        j = i
        while j > 0 and v[j] > t10:
            j -= 1
        k = i
        while k < n - 1 and v[k] < t90:
            k += 1
        print('  上升时间 10-90%% = %.3f us  (跨 %d 个采样点，一点 %.3f us)'
              % ((t[k] - t[j]) * 1e6, k - j, step * 1e6))

    for r in rise:
        f = [x for x in fall if x > r]
        if f:
            print('  脉宽(50%%阈值) = %.3f us' % ((t[f[0]] - t[r]) * 1e6))

    if len(rise) >= 2:
        print('  周期 = %.4f ms' % ((t[rise[1]] - t[rise[0]]) * 1e3))

    # 电平只落在哪些值上 —— 看垂直量化台阶
    cnt = {}
    for x in v:
        cnt[round(x, 3)] = cnt.get(round(x, 3), 0) + 1
    top = sorted(cnt.items(), key=lambda kv: -kv[1])[:3]
    print('  出现最多的电平: ' + ', '.join('%.3fV(%d次)' % (k, c) for k, c in top))


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    for p in sys.argv[1:]:
        analyze(p)