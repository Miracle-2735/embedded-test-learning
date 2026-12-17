# -*- coding: utf-8 -*-
"""双通道分析：D0 是被测脉冲，D1 是中断标记。

回答两个问题：
  1. 每个 D0 高电平里面，究竟插进了几个中断边沿
  2. 第一个边沿停在离上升沿多远的地方（也就是中断点在脉冲的哪个位置）

只依赖标准库。
"""
import sys
import zipfile

SR = 24e6                      # 采样率 Hz，和 PulseView 里设的一致
CH_PULSE = 0                   # D0 = PA0
CH_MARK = 1                    # D1 = PA1


def load_logic(path):
    with zipfile.ZipFile(path) as z:
        return z.read('metadata').decode('utf-8', 'ignore'), z.read('logic-1-1')


def find_edges(data, ch):
    """返回 (上升沿采样点列表, 下降沿采样点列表)"""
    mask = 1 << ch
    prev = data[0] & mask
    ups, downs = [], []
    for i in range(1, len(data)):
        cur = data[i] & mask
        if cur != prev:
            (ups if cur else downs).append(i)
            prev = cur
    return ups, downs


def main(path):
    meta, data = load_logic(path)
    n = len(data)
    print('--- %s ---' % path.split('\\')[-1])
    print('  样本数 %d   窗口 %.3f ms' % (n, n / SR * 1000))

    d0u, d0d = find_edges(data, CH_PULSE)
    d1u, d1d = find_edges(data, CH_MARK)
    print('  D0 上升沿 %d / 下降沿 %d    D1 上升沿 %d / 下降沿 %d'
          % (len(d0u), len(d0d), len(d1u), len(d1d)))

    if len(d1u) > 1:
        gaps = [(d1u[i + 1] - d1u[i]) / SR * 1e6 for i in range(len(d1u) - 1)]
        gaps_sorted = sorted(gaps)
        print('  D1 上升沿间隔 us: min %.3f  中位 %.3f  max %.3f'
              % (min(gaps), gaps_sorted[len(gaps_sorted) // 2], max(gaps)))
        print('  D1 第一个上升沿 %.4f ms' % (d1u[0] / SR * 1000))

    marks = sorted(d1u + d1d)
    print()
    print('  脉冲 |   上升沿 ms |  宽度 us | 高电平内边沿数 | 第一个边沿偏移 us')
    pairs = min(len(d0u), len(d0d))
    for k in range(pairs):
        up, dn = d0u[k], d0d[k]
        inside = [p for p in marks if up <= p <= dn]
        off = (inside[0] - up) / SR * 1e6 if inside else None
        print('  %4d | %11.4f | %8.3f | %14d | %s'
              % (k + 1, up / SR * 1000, (dn - up) / SR * 1e6, len(inside),
                 ('%.3f' % off) if off is not None else '无'))

    # 高电平内边沿数为 0 的那些脉冲，宽度对比
    hit, miss = [], []
    for k in range(pairs):
        up, dn = d0u[k], d0d[k]
        w = (dn - up) / SR * 1e6
        cnt = len([p for p in marks if up <= p <= dn])
        (hit if cnt else miss).append(w)
    print()
    if hit:
        print('  被打断 %d 个，宽度 min %.3f / 中位 %.3f / max %.3f us'
              % (len(hit), min(hit), sorted(hit)[len(hit) // 2], max(hit)))
    if miss:
        print('  没打断 %d 个，宽度 min %.3f / 中位 %.3f / max %.3f us'
              % (len(miss), min(miss), sorted(miss)[len(miss) // 2], max(miss)))
    if hit and miss:
        print('  两者中位差 %.3f us' % (sorted(hit)[len(hit) // 2] - sorted(miss)[len(miss) // 2]))
    elif hit and not miss:
        print('  这批脉冲全部被打断，窗口内没有"干净"样本可比，只能靠增大样本数')


if __name__ == '__main__':
    main(sys.argv[1])
