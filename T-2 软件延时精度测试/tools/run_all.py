# -*- coding: utf-8 -*-
"""
一键跑完 T-2 的全部数据：解析所有 .sr → 出汇总表 → 重画全景/单脉冲图 → 重导 CSV。

为什么要这个脚本：
    analyze_sr.py 和 plot_sr.py 一次只吃一个文件，九档就是九次、十二个 .sr 就是十二次，
    手动敲很容易漏掉某一档，而且顺序一乱就看不出规律。这里按文件名排序全跑一遍，
    最后把汇总表写进 测试数据/汇总表.md，README 里那张表就是从它来的。

用法（在「T-2 软件延时精度测试」目录下执行）：
    py tools\\run_all.py

也可以直接双击同目录的「跑全部数据.bat」，效果一样，跑完窗口会停住等你按键。
"""
import sys
import io
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJ = HERE.parent
RAW = PROJ / '测试数据' / 'raw'
PHOTO = PROJ / '测试数据' / '照片'
CSV = PROJ / '测试数据' / 'csv'
SUMMARY = PROJ / '测试数据' / '汇总表.md'

sys.path.insert(0, str(HERE))
import analyze_sr


def have_pillow():
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        return False


def main():
    files = sorted(RAW.glob('*.sr'))
    if not files:
        print(f'[错误] 在 {RAW} 里没找到 .sr 文件')
        return 1

    # —— 1/3 解析 ——
    print(f'[1/3] 解析 {len(files)} 个 .sr')
    print('=' * 64)
    rows = [analyze_sr.one(f, 0, verbose=True) for f in files]

    # —— 2/3 汇总表 ——
    buf = io.StringIO()
    old = sys.stdout
    sys.stdout = buf
    analyze_sr.markdown_table(rows)
    sys.stdout = old
    table = buf.getvalue()

    print('=' * 64)
    print('[2/3] 汇总表')
    print(table)
    SUMMARY.write_text(
        '# T-2 全部档位汇总\n\n'
        '由 `tools/run_all.py` 自动生成，不要手改。\n'
        '重新生成：在本目录执行 `py tools\\run_all.py`\n\n' + table,
        encoding='utf-8')
    print(f'已写入 {SUMMARY}')

    # —— 3/3 重画图 ——
    print('[3/3] 重画全景图 / 单脉冲图 / CSV')
    if not have_pillow():
        print('  跳过：本机没装 Pillow，先执行  py -m pip install pillow')
        print('\n解析部分已完成。')
        return 0

    PHOTO.mkdir(parents=True, exist_ok=True)
    CSV.mkdir(parents=True, exist_ok=True)
    ok = 0
    for f in files:
        r = subprocess.run(
            [sys.executable, str(HERE / 'plot_sr.py'), str(f), str(PHOTO), str(CSV)],
            capture_output=True, text=True, encoding='utf-8', errors='replace')
        if r.returncode == 0:
            ok += 1
            print(f'  {f.name}  OK')
        else:
            tail = (r.stderr or '').strip().splitlines()
            print(f'  {f.name}  失败: {tail[-1] if tail else "未知错误"}')

    print(f'\n画图完成 {ok}/{len(files)}。全部结束。')
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
