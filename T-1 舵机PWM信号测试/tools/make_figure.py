# -*- coding: utf-8 -*-
"""重画 测试数据/测试数据总览.png。需要 numpy + matplotlib（可选，不看图不用装）。"""
import numpy as np, os
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib as mpl

mpl.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei']
mpl.rcParams['axes.unicode_minus'] = False

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, '..', '测试数据')

def load(path):
    rows = []
    with open(path, 'r', encoding='utf-8-sig', errors='ignore') as f:
        for i, line in enumerate(f):
            if i < 2: continue
            p = line.strip().strip(',').split(',')
            if len(p) < 2: continue
            try: rows.append((float(p[0]), float(p[1])))
            except ValueError: pass
    a = np.array(rows); return a[:, 0], a[:, 1]

g = lambda s: load(os.path.join(DATA, s))

fig = plt.figure(figsize=(13, 8.6), dpi=140)
gs = fig.add_gridspec(2, 2, hspace=0.38, wspace=0.26)

# (a) 三点脉宽
ax = fig.add_subplot(gs[0, 0])
for f, c, lb in [('03_重接探头后_500us档/0deg_500us.csv', '#1f77b4', '0°'),
                 ('03_重接探头后_500us档/90deg_500us.csv', '#2ca02c', '90°'),
                 ('03_重接探头后_500us档/180deg_500us.csv', '#d62728', '180°')]:
    t, v = g(f)
    ax.plot(t * 1e3, v, color=c, lw=1.5, label=lb)
ax.axhline(1.62, ls='--', color='gray', lw=0.8)
ax.set_xlim(-0.8, 3.2); ax.set_ylim(-0.4, 3.9)
ax.set_xlabel('时间 (ms)'); ax.set_ylabel('CH1 (V)')
ax.set_title('(a) 三点脉宽 500 / 1500 / 2500 µs\n500µs/div，600 点，10µs 一格', fontsize=10)
ax.legend(fontsize=9); ax.grid(alpha=0.3)

# (b) 探头前后对比
ax = fig.add_subplot(gs[0, 1])
before_t, before_v = g('02_补偿后_500us档/90deg_500us.csv')
after_t, after_v = g('03_重接探头后_500us档/90deg_500us.csv')
ax.plot(before_t * 1e3, before_v, color='#ff7f0e', lw=1.2, label='重接探头前')
ax.plot(after_t * 1e3, after_v, color='#2ca02c', lw=1.2, label='重接探头后')
ax.axhline(0, color='k', lw=0.6, ls=':')
ax.set_xlim(-0.8, 2.6); ax.set_ylim(-0.5, 3.9)
ax.set_xlabel('时间 (ms)'); ax.set_ylabel('CH1 (V)')
ax.set_title('(b) 同一个信号，探头重接一次\n低电平 +0.16V → −0.04V，高电平 3.16V → 3.28V', fontsize=10)
ax.legend(fontsize=9); ax.grid(alpha=0.3)
ax.annotate('+160mV', xy=(1.0, 0.16), xytext=(1.5, 0.75),
            arrowprops=dict(arrowstyle='->', color='#ff7f0e'), color='#ff7f0e', fontsize=9)

# (c) 5ms/div 为什么读错
ax = fig.add_subplot(gs[1, 0])
t2, v2 = g('01_首批_5ms档/90deg_5ms.csv')
tf, vf = g('03_重接探头后_500us档/90deg_500us.csv')
i2 = int(np.argmax(v2 > 1.5)); t02 = t2[i2]
if_ = int(np.argmax(vf > 1.5)); t0f = tf[if_]
m = (t2 - t02 > -1500e-6) & (t2 - t02 < 3500e-6)
mf = (tf - t0f > -1500e-6) & (tf - t0f < 3500e-6)
ax.plot((tf[mf] - t0f) * 1e6, vf[mf], color='#7f7f7f', lw=1.4, label='真实波形（10µs/格）')
ax.stem((t2[m] - t02) * 1e6, v2[m], linefmt='-', markerfmt='s', basefmt=' ')
ax.plot([], [], 's', color='#ff7f0e', label='5ms/div 抓到的点（100µs/格）')
ax.set_xlim(-1200, 3200); ax.set_ylim(-0.5, 4.4)
ax.set_xlabel('相对上升沿的时间 (µs)'); ax.set_ylabel('CH1 (V)')
ax.set_title('(c) 5ms/div 下 1.5ms 脉冲只有 15 个点\n边沿各丢一点 → 测出来 1.4ms', fontsize=10)
ax.legend(fontsize=8.5); ax.grid(alpha=0.3)

# (d) 分辨力 = 时基 / 50
ax = fig.add_subplot(gs[1, 1])
tb = np.array([5000, 2000, 1000, 500, 200, 100, 50, 20, 10])  # us/div
res = tb / 50.0
ax.loglog(tb, res, 'o-', color='#4c72b0')
for x, y, lb in [(5000, 100, '5ms/div'), (500, 10, '500µs/div'),
                 (10, 0.2, '10µs/div'), (0.1, 0.002, '100ns/div')]:
    pass
ax.axhline(10, color='#d62728', ls='--', lw=1)
ax.text(120, 11.5, '脉宽判据 ±20µs 的来源（10µs/格）', color='#d62728', fontsize=8.5)
ax.axhline(0.002, color='#2ca02c', ls='--', lw=1)
ax.text(120, 0.0024, '2ns/格 → 上升时间才量得出 10ns', color='#2ca02c', fontsize=8.5)
ax.set_xlabel('时基 (µs/div)'); ax.set_ylabel('一个采样点 (µs)')
ax.set_title('(d) 分辨力 = 时基 ÷ 50\n记录固定 600 点、一屏 12 格', fontsize=10)
ax.grid(alpha=0.3, which='both')

fig.suptitle('T-1 舵机 PWM 信号测试 · 示波器实测数据', fontsize=13, y=0.98)
fig.savefig(os.path.join(DATA, '测试数据总览.png'), bbox_inches='tight')
print('ok')