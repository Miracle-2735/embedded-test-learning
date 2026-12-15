# -*- coding: utf-8 -*-
"""
读 PulseView 存的 .sr 会话文件，重算高电平宽度 / 周期 / 占空比，最后吐一张 Markdown 表。

为什么不用 PulseView 屏上那几个数：
    屏上是界面按像素光标量出来的，宽度只有 3~4 位有效数字，而且改窗口就变。
    .sr 里存的是原始采样点（1 个采样点 = 1/24 us = 41.7 ns），边沿位置直接数点，
    这个分辨率就是整套测试的量化步进。

.sr 的结构（就是个 zip，解开看）：
    logic-1-1    原始采样流，1 字节存 1 个采样点，通道 k 对应每字节的 bit k
    metadata     纯文本，samplerate=24 MHz、probe1=D0 … probe8=D7
    version      版本号

只依赖 Python 标准库，不用装 numpy。

用法：
    python analyze_sr.py 测试数据\\raw\\step1_1us.sr
    python analyze_sr.py 测试数据\\raw\\*.sr          # 批量，最后吐汇总表
"""
import sys
import zipfile
import tempfile
import shutil
from pathlib import Path

UNITS = {'Hz': 1, 'kHz': 1e3, 'MHz': 1e6, 'GHz': 1e9}


def load_sr(sr_path, ch=0):
    """解开 .sr，返回 (bits, samplerate, 采样点数)。bits 里只有 0/1。"""
    tmp = Path(tempfile.mkdtemp())
    try:
        with zipfile.ZipFile(sr_path) as z:
            names = z.namelist()
            logic = [n for n in names if n.startswith('logic-1-')]
            if not logic:
                raise SystemExit(f'{sr_path} 里没有 logic-1-*，不是 sigrok 的会话文件')
            z.extractall(tmp)
        data = (tmp / logic[0]).read_bytes()
        meta_path = tmp / 'metadata'
        sr = 0
        if meta_path.exists():
            for line in meta_path.read_text(encoding='utf-8', errors='replace').splitlines():
                line = line.strip()
                if line.startswith('samplerate='):
                    num, unit = line.split('=', 1)[1].split()
                    sr = int(float(num) * UNITS[unit])
        if not sr:
            raise SystemExit(f'{sr_path} 的 metadata 里没读到 samplerate')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    mask = 1 << ch
    bits = bytes(1 if (b & mask) else 0 for b in data)
    return bits, sr, len(data)


def measure(bits, sr):
    """找所有边沿，量高电平宽度和相邻上升沿的距离。

    宽度 = 从上跳点到下跳点的点数差；周期 = 相邻两个上跳点的点数差。
    两者都含边界点本身的一次量化误差，1 个点 = 1/sr 秒。
    """
    edges = []
    prev = bits[0]
    for i in range(1, len(bits)):
        if bits[i] != prev:
            edges.append((i, bits[i]))
            prev = bits[i]

    widths = []
    for (i0, v0), (i1, v1) in zip(edges, edges[1:]):
        if v0 == 1 and v1 == 0:
            widths.append(i1 - i0)

    rises = [i for i, v in edges if v == 1]
    periods = [rises[k + 1] - rises[k] for k in range(len(rises) - 1)]
    return widths, periods, len(edges)


def centre_times(bits, sr, limit=20):
    """每个脉冲的上升沿时刻（ms）。用它对齐示波器的时间轴很方便。"""
    out, prev = [], bits[0]
    for i in range(1, len(bits)):
        if bits[i] == 1 and prev == 0:
            out.append(i / sr * 1e3)
            if len(out) >= limit:
                break
        prev = bits[i]
    return out


def one(path, ch=0, verbose=True):
    bits, sr, n = load_sr(path, ch)
    widths, periods, nedge = measure(bits, sr)
    step_ns = 1 / sr * 1e9
    win_ms = n / sr * 1e3
    duty = bits.count(1) / n * 100 if n else 0.0

    if verbose:
        print(f'--- {path.name} ---')
        print(f'  通道 D{ch}  采样率 {sr/1e6:g} MHz  点数 {n}  窗口 {win_ms:.4f} ms')
        print(f'  一个采样点 = {step_ns:.2f} ns   占空比 {duty:.4f}%   边沿数 {nedge}')
        if widths:
            us = [w / sr * 1e6 for w in widths]
            print(f'  高电平宽度  点数 {widths[:20]}')
            print(f'              微秒 ' + ', '.join(f'{u:.3f}' for u in us[:20]))
            print(f'              min/中位/max = {min(us):.3f} / '
                  f'{sorted(us)[len(us)//2]:.3f} / {max(us):.3f} us')
        else:
            print('  高电平宽度  窗口内没有完整脉冲')
        if periods:
            ms = [p / sr * 1e3 for p in periods]
            print(f'  周期        毫秒 ' + ', '.join(f'{m:.4f}' for m in ms[:20]))
            print(f'              min/max = {min(ms):.4f} / {max(ms):.4f} ms')
            jitter_ns = (max(periods) - min(periods)) / sr * 1e9
            print(f'              抖动 = {max(periods)-min(periods)} 点 = {jitter_ns:.1f} ns')
        rises = centre_times(bits, sr)
        if rises:
            print(f'  上升沿时刻  ' + ', '.join(f'{t:.4f}' for t in rises) + ' ms')
        print()

    return {
        'name': path.name,
        'sr_mhz': sr / 1e6,
        'n': n,
        'win_ms': win_ms,
        'step_ns': step_ns,
        'duty': duty,
        'widths': [w / sr * 1e6 for w in widths],
        'width_pts': widths,
        'periods': [p / sr * 1e3 for p in periods],
    }


def markdown_table(rows):
    """把九档结果排成一张表，直接贴进 README。

    宽度相同时只写一个数并注明"几个全同"，不同时写 min~max，
    这样表不会被一串重复值撑宽。
    """
    def span(values, fmt, unit):
        lo, hi = fmt.format(min(values)), fmt.format(max(values))
        return f'{lo} {unit}' if lo == hi else f'{lo}~{hi} {unit}'

    print('| 文件 | 采样率 | 采样点 | 高电平宽度 | 点数 | 周期 | 占空比 |')
    print('| --- | --- | --- | --- | --- | --- | --- |')
    for r in rows:
        if r['widths']:
            w = span(r['widths'], '{:.3f}', 'us')
            pts = span(r['width_pts'], '{}', '点')
            tail = '' if len(r['widths']) < 2 else f'（{len(r["widths"])} 个脉冲）'
            w = f'{w}{tail}'
        else:
            w, pts = '无', '—'
        per = span(r['periods'], '{:.4f}', 'ms') if r['periods'] else '—'
        print(f'| `{r["name"]}` | {r["sr_mhz"]:g} MHz | {r["n"]} | {w} | {pts} | {per} | {r["duty"]:.4f}% |')


def main(argv):
    if not argv:
        print(__doc__)
        return
    ch = 0
    files = []
    for a in argv:
        if a.startswith('-c'):
            ch = int(a[2:])
        else:
            files.append(Path(a))
    rows = [one(f, ch, verbose=len(files) == 1) for f in files]
    if len(rows) > 1:
        print()
        markdown_table(rows)


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    main(sys.argv[1:])
