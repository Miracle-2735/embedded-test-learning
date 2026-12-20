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
    # 两类文件分开列：step* 是九档主实验（有规整的脉冲，宽度/周期都有意义），
    # threshold* 是门槛实验的慢斜坡采集（用来读翻转时刻，不是规整方波，
    # 上面那几列对它没意义），混在一张表里会让人以为门槛实验的脉冲是歪的。
    step_rows = [r for r in rows if not r['name'].startswith('threshold')]
    la_rows = [r for r in rows if r['name'].startswith('threshold')]

    buf = io.StringIO()
    old = sys.stdout
    sys.stdout = buf
    analyze_sr.markdown_table(step_rows)
    sys.stdout = old
    table = buf.getvalue()

    la_table = '| 文件 | 采样率 | 采样点 | 采集窗口 |\n| --- | --- | --- | --- |\n'
    for r in la_rows:
        win_ms = r['n'] / (r['sr_mhz'] * 1e6) * 1e3
        la_table += f'| `{r["name"]}` | {r["sr_mhz"]:g} MHz | {r["n"]} | {win_ms:.1f} ms |\n'

    print('=' * 64)
    print('[2/3] 汇总表')
    print(table)
    print(la_table)
    SUMMARY.write_text(
        '# T-2 全部档位汇总\n\n'
        '由 `tools/run_all.py` 自动生成，不要手改。\n'
        '重新生成：在本目录执行 `py tools\\run_all.py`\n\n'
        '## 这张表怎么读\n\n'
        '- **高电平宽度**：一个脉冲本身有多宽。括号里写"几个脉冲"，是因为一份采样里落进了好几个周期，'
        '它们宽度略有出入，给的是范围\n'
        '- **点数**：这个宽度在逻辑分析仪里占了多少个采样点（24MHz 采样 → 一个点 41.7ns）。'
        '点数是"数出来的"，宽度是"点数 × 41.7ns"，所以两个数是同一件事的两种写法\n'
        '- **周期**：相邻两个脉冲上升沿之间的时间，理论上等于 MCU 那一轮循环的总时长\n'
        '- **占空比（全窗）**：**整份采样里高电平点占总点数的比例**，不是"一个周期内的高/低比"。'
        '采集窗口两头经常被切在脉冲中间，所以它和单周期占空比会差一点（第 9 档 1M 那份最明显，'
        '51.95% 对理论 50%）。要单周期占空比，拿宽度除周期\n'
        '- **采样点 1M 还是 10M**：只影响"窗口有多长、装几个周期"，不影响单脉冲宽度的读数精度——'
        '精度由采样率（24MHz）决定，不由点数是 100 万还是 1000 万决定\n\n'
        '## 一、九档主实验（对应 README 第六节）\n\n' + table.replace('| 占空比 |', '| 占空比（全窗） |') +
        '\n## 二、门槛实验的采集文件（对应 `门槛实验.md` 13.13、13.15）\n\n'
        '这几个文件是"RC 慢斜坡"的采集，用来读**芯片在哪一伏翻转**，不是规整方波。'
        '所以这里只列采样参数——宽度、周期、占空比那几列对它们没有意义，'
        '真要读它们，用 `analyze_sr.py` 看上升沿时刻，方法见 `门槛实验.md` 13.13.5。'
        '其中 `threshold_la_2k2_12m.sr` 是 12MHz / 500 万点，与其余不同，因为慢斜坡需要在更长的窗口里看。\n\n'
        + la_table,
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
