# -*- coding: utf-8 -*-
"""
从 .sr 会话文件画数字波形图（全景 + 单脉冲放大），同时导出两种 CSV。

不依赖 matplotlib，只用 Pillow 手绘，字体用系统的微软雅黑。

两张图各管一件事：
    全景     看整窗有几个脉冲、周期稳不稳、占空比是多少
    单脉冲   看一个脉冲有多宽，宽度用红框标死，配一行"点数 × 步进 = 微秒"

两种 CSV 各管一件事：
    *_D0.csv    只留边沿前后各 40 个采样点，给人看电平怎么翻的
    *_跳变表.csv 全部边沿的时刻表，给脚本核对用

用法：
    python plot_sr.py 测试数据\\raw\\step1_1us.sr 测试数据\\照片 测试数据\\csv
"""
import sys
import csv
import zipfile
import tempfile
import shutil
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

BG = (255, 255, 255)
FG = (30, 30, 30)
TRACE = (20, 90, 180)
GRID = (225, 225, 225)
HL = (200, 40, 40)
UNITS = {'Hz': 1, 'kHz': 1e3, 'MHz': 1e6, 'GHz': 1e9}

W_IMG, H_IMG = 1600, 620
BOX = (90, 70, 1560, 300)     # 波形区，左右留白给刻度和纵轴标签


def font(size):
    for p in (r'C:\Windows\Fonts\msyh.ttc', r'C:\Windows\Fonts\simhei.ttf'):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def load_sr(sr_path, ch=0):
    tmp = Path(tempfile.mkdtemp())
    try:
        with zipfile.ZipFile(sr_path) as z:
            logic = [n for n in z.namelist() if n.startswith('logic-1-')]
            if not logic:
                raise SystemExit(f'{sr_path} 里没有 logic-1-*，不是 sigrok 的会话文件')
            z.extractall(tmp)
        data = (tmp / logic[0]).read_bytes()
        sr = 0
        meta_path = tmp / 'metadata'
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
    return bits, sr


def find_pulses(bits):
    """返回 [(上升点, 下降点), ...]，下标都是采样点序号。"""
    pulses, prev, start = [], bits[0], None
    for i, v in enumerate(bits):
        if v != prev:
            if v == 1:
                start = i
            elif start is not None:
                pulses.append((start, i))
                start = None
            prev = v
    return pulses


def draw_trace(draw, bits, sr, t0, t1, box, title):
    """按像素列取或运算决定高低：某列里既有高又有低，就画一根竖线当边沿。"""
    x0, y0, x1, y1 = box
    W, H = x1 - x0, y1 - y0
    i0 = max(0, int(t0 * sr))
    i1 = min(len(bits) - 1, int(t1 * sr))
    span = max(1, i1 - i0)

    high_y = y0 + int(H * 0.22)
    low_y = y0 + int(H * 0.78)

    draw.rectangle([x0, y0, x1, y1], outline=GRID, fill=(252, 252, 252))

    prev_y = None
    for px in range(W + 1):
        a = i0 + span * px // W
        b = min(i0 + span * (px + 1) // W, i1)
        seg = bits[a:b] if b > a else bits[a:a + 1]
        hi, lo = 1 in seg, 0 in seg
        if hi and lo:
            draw.line([x0 + px, high_y, x0 + px, low_y], fill=TRACE, width=1)
            prev_y = None
            continue
        y = high_y if hi else low_y
        if prev_y is not None and prev_y != y:
            draw.line([x0 + px - 1, prev_y, x0 + px, y], fill=TRACE, width=2)
        prev_y = y
        draw.point((x0 + px, y), fill=TRACE)

    f = font(16)
    span_s = t1 - t0
    unit, k, dec = ('us', 1e6, 2) if span_s < 1e-3 else ('ms', 1e3, 2)
    draw.text((x0, y0 - 26), title, fill=FG, font=f)
    for j in range(6):
        tx = x0 + (x1 - x0) * j // 5
        tv = (t0 + span_s * j / 5) * k
        draw.line([tx, y1, tx, y1 + 5], fill=FG)
        draw.text((tx - 26, y1 + 8), f'{tv:.{dec}f}', fill=FG, font=f)
    draw.text((x1 - 30, y1 + 28), unit, fill=FG, font=f)
    draw.text((x0 - 60, high_y - 8), 'H', fill=FG, font=font(14))
    draw.text((x0 - 60, low_y - 8), 'L', fill=FG, font=font(14))


def main():
    sr_path = Path(sys.argv[1])
    outdir = Path(sys.argv[2]) if len(sys.argv) > 2 else sr_path.parent
    csvdir = Path(sys.argv[3]) if len(sys.argv) > 3 else outdir
    outdir.mkdir(parents=True, exist_ok=True)
    csvdir.mkdir(parents=True, exist_ok=True)

    bits, sr = load_sr(sr_path)
    n = len(bits)
    stem = sr_path.stem
    pulses = find_pulses(bits)
    print(f'{stem}: {n} 点 @ {sr/1e6:g} MHz，{len(pulses)} 个脉冲')
    for s, e in pulses:
        print(f'  上升 @ {s/sr*1e3:.4f} ms  宽 {(e-s)/sr*1e6:.3f} us（{e-s} 点）')

    # —— 全景 ——
    img = Image.new('RGB', (W_IMG, H_IMG), BG)
    d = ImageDraw.Draw(img)
    draw_trace(d, bits, sr, 0, n / sr, BOX,
               f'D0  全景  0 ~ {n/sr*1e3:.2f} ms（{len(pulses)} 个脉冲）')
    for idx, (s, _e) in enumerate(pulses):
        tx = BOX[0] + int((s / sr) / (n / sr) * (BOX[2] - BOX[0]))
        d.line([tx, BOX[3], tx, BOX[3] + 20], fill=HL, width=2)
        d.text((tx - 10, BOX[3] + 25), str(idx + 1), fill=HL, font=font(15))

    pix_us = (n / sr * 1e6) / (BOX[2] - BOX[0])
    if pulses:
        p_pts = sum(e - s for s, e in pulses) / len(pulses)
        p_us = p_pts / sr * 1e6
        duty = sum(e - s for s, e in pulses) / n * 100
        head = (f'采样率 {sr/1e6:g} MHz，{n} 点，一个像素列约 {pix_us:.2f} us；'
                f'占空比 {duty:.3f}%。')
        if p_us > pix_us:
            note = head + f' 脉冲宽约 {p_us:.2f} us，约 {p_us/pix_us:.0f} 个像素列，形状是真的。'
        else:
            note = head + f' 脉冲宽约 {p_us:.2f} us，窄于一列，所以画成竖线，真实宽度见单脉冲图。'
    else:
        note = f'采样率 {sr/1e6:g} MHz，{n} 点，窗口内没有检测到脉冲。'
    d.text((BOX[0], 380), note, fill=FG, font=font(17))
    img.save(outdir / f'{stem}_全景.png')

    # —— 单脉冲放大 ——
    if pulses:
        s, e = pulses[0]
        pad = max(int(2.5e-6 * sr), int((e - s) * 0.05))
        t0 = max(0, (s - pad) / sr)
        t1 = min(n / sr, (e + pad) / sr)
        img2 = Image.new('RGB', (W_IMG, H_IMG), BG)
        d2 = ImageDraw.Draw(img2)
        win_s = t1 - t0
        win_txt = f'{win_s*1e6:.1f} us 窗口' if win_s < 1e-3 else f'{win_s*1e3:.2f} ms 窗口'
        draw_trace(d2, bits, sr, t0, t1, BOX, f'D0  单脉冲放大  {win_txt}')

        xa = BOX[0] + int(((s / sr) - t0) / (t1 - t0) * (BOX[2] - BOX[0]))
        xb = BOX[0] + int(((e / sr) - t0) / (t1 - t0) * (BOX[2] - BOX[0]))
        ym = 110
        d2.line([xa, ym, xa, ym + 26], fill=HL, width=2)
        d2.line([xb, ym, xb, ym + 26], fill=HL, width=2)
        d2.line([xa, ym + 8, xb, ym + 8], fill=HL, width=2)
        d2.text(((xa + xb) // 2 - 70, ym - 34),
                f'{(e-s)/sr*1e6:.3f} us', fill=HL, font=font(18))
        d2.text((BOX[0], 380),
                f'高电平 {e-s} 点 × 1/{sr/1e6:g} us = {(e-s)/sr*1e6:.3f} us'
                f'（一个采样点 = {1/sr*1e9:.1f} ns，这就是量化步进）',
                fill=FG, font=font(17))
        img2.save(outdir / f'{stem}_单脉冲.png')

    # —— 逐点 CSV：只留边沿附近 ——
    keep = set()
    for s, e in pulses:
        keep.update(range(max(0, s - 40), min(n, s + 40)))
        keep.update(range(max(0, e - 40), min(n, e + 40)))
    with open(csvdir / f'{stem}_D0.csv', 'w', newline='', encoding='utf-8') as fp:
        w = csv.writer(fp, lineterminator='\n')
        w.writerow(['sample', 'time_us', 'D0'])
        for k in sorted(keep):
            w.writerow([k, f'{k/sr*1e6:.4f}', bits[k]])

    # —— 跳变表：全部边沿 ——
    with open(csvdir / f'{stem}_跳变表.csv', 'w', newline='', encoding='utf-8') as fp:
        w = csv.writer(fp, lineterminator='\n')
        w.writerow(['edge', 'sample', 'time_us', 'D0_after'])
        prev, idx = bits[0], 0
        for i in range(1, n):
            if bits[i] != prev:
                idx += 1
                w.writerow([idx, i, f'{i/sr*1e6:.4f}', bits[i]])
                prev = bits[i]

    print(f'  → {outdir/stem}_全景.png / _单脉冲.png')
    print(f'  → {csvdir/stem}_D0.csv（{len(keep)} 行）/ _跳变表.csv（{idx} 个边沿）')


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    main()
