#include "stm32f10x.h"                  // Device header
#include "OLED.h"
#include "Key.h"
#include "Delay.h"

/*
 * T-2 工程：四种实验共用一份代码，靠下面这个宏切换
 *
 *   1 = 脉冲延时精度测试（轮1 / 轮2，已完成，数据已归档）
 *   2 = 门槛实验：测 GPIO 输入认"高"的电压阈值（已完成，MCU 侧 1.67V）
 *   3 = VIL 认低门槛：电压从 3.3V 往下掉，掉到多少它就不认"高"了（已完成，1.32V）
 *   4 = 1us × N 累积误差：连续调 N 次 Delay_us(1)，看总时长是不是 N 倍
 *
 * 改完宏要重新编译下载。
 */
#define TEST_MODE     3


#if TEST_MODE == 1

/* ============================================================
 *  第一部分：脉冲延时精度测试（原样保留，不要再改）
 * ============================================================ */

/*
 * T-2 软件延时精度测试
 *
 * 输出一个高电平宽度 = 软件延时的脉冲，剩下的时间空着。
 *
 *   PA0 高电平 = Delay_us(N)，这段是被测对象
 *   PA0 低电平 = Delay_ms(10)，陪跑用，不参与判据
 *
 *   Key1（PB1）      短按：档位 +1
 *   Key2（PB11）     短按：档位 -1
 *   Key2 长按        回第 1 档
 *
 * 为什么要按键切档，而不是写死一个：误差是"固定开销 + 相对误差"两部分，
 * 只测一个点分不出这两部分。要在 1us 到 10ms 之间扫一条曲线，
 * 斜率是相对误差，截距就是每次调用固定要付的那点开销。
 *
 * 为什么全程不用硬件定时器：这个项目测的就是软件延时本身。
 * 一旦用 TIM 去发这个脉冲，测出来的是定时器准不准，和 Delay 一点关系都没有，
 * 整个实验就白做了。陪跑段也只许用 Delay_ms。
 *
 * WITH_IRQ 开关：
 *   0 = 裸奔，什么中断都不开，测最好的情况
 *   1 = 开一个 1kHz 中断，每毫秒抢一次 CPU，测真实系统里的情况
 * 两轮的差别就是中断的代价。改完这个宏要重新编译。
 */

#define WITH_IRQ      1           //0=裸奔  1=开 1kHz 中断

#define PULSE_BIT     (1 << 0)    //PA0，被测脉冲
#define IRQ_MARK_BIT  (1 << 1)    //PA1，中断标记，接 LA 的 D1

/* 九个档位，单位 us。第 9 档走 Delay_ms(10)，顺便验一下"多次调用开销会不会叠加" */
static const uint16_t StepUs[9] = {1, 2, 5, 10, 50, 100, 500, 1000, 10000};

uint8_t  Step = 0;                //当前档位，0~8
volatile uint32_t IrqCount = 0;   //中断进去过多少次，调试用

/* PA0 配成推挽输出默认拉低；PA1 也配成推挽，专门给中断留记号 */
void Pulse_Init(void)
{
	GPIO_InitTypeDef GPIO_InitStructure;

	RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA, ENABLE);

	GPIO_InitStructure.GPIO_Mode = GPIO_Mode_Out_PP;
	GPIO_InitStructure.GPIO_Pin = GPIO_Pin_0 | GPIO_Pin_1;
	GPIO_InitStructure.GPIO_Speed = GPIO_Speed_50MHz;
	GPIO_Init(GPIOA, &GPIO_InitStructure);

	GPIO_ResetBits(GPIOA, GPIO_Pin_0 | GPIO_Pin_1);
}

/* 屏幕上显示当前档位和名义值。要拍照留证，屏幕上的数就是这一炮的标签 */
void Show_Step(void)
{
	OLED_ShowString(1, 1, "T2 Step");
	OLED_ShowNum(1, 9, Step + 1, 1);

	OLED_ShowString(2, 1, "N=");
	OLED_ShowNum(2, 3, StepUs[Step], 5);
	OLED_ShowString(2, 9, "us");

	OLED_ShowString(3, 1, "IRQ ");
	if (WITH_IRQ)
	{
		OLED_ShowString(3, 5, "1kHz");
	}
	else
	{
		OLED_ShowString(3, 5, "OFF ");
	}
}

#if WITH_IRQ
/* TIM3 每 1ms 进一次中断。除了计数，还要翻一下 PA1：
 * 不翻这一下，就永远分不清"中断真的进来了"和"中断根本没跑"。
 * D1 上出现均匀的边沿，说明中断确实在执行；边沿落进 D0 的高电平里，那一段就是被抢走的时间。 */
void Irq_Init(void)
{
	TIM_TimeBaseInitTypeDef TIM_TimeBaseStructure;
	NVIC_InitTypeDef NVIC_InitStructure;

	RCC_APB1PeriphClockCmd(RCC_APB1Periph_TIM3, ENABLE);

	TIM_TimeBaseStructure.TIM_Prescaler = 72 - 1;      //72MHz/72 = 1MHz，1 个计数 1us
	TIM_TimeBaseStructure.TIM_Period = 1000 - 1;       //数到 1000 就是 1ms
	TIM_TimeBaseStructure.TIM_ClockDivision = TIM_CKD_DIV1;
	TIM_TimeBaseStructure.TIM_CounterMode = TIM_CounterMode_Up;
	TIM_TimeBaseInit(TIM3, &TIM_TimeBaseStructure);

	TIM_ClearFlag(TIM3, TIM_FLAG_Update);
	TIM_ITConfig(TIM3, TIM_IT_Update, ENABLE);
	TIM_Cmd(TIM3, ENABLE);

	NVIC_PriorityGroupConfig(NVIC_PriorityGroup_2);
	NVIC_InitStructure.NVIC_IRQChannel = TIM3_IRQn;
	NVIC_InitStructure.NVIC_IRQChannelPreemptionPriority = 0;
	NVIC_InitStructure.NVIC_IRQChannelSubPriority = 0;
	NVIC_InitStructure.NVIC_IRQChannelCmd = ENABLE;
	NVIC_Init(&NVIC_InitStructure);
}

void TIM3_IRQHandler(void)
{
	IrqCount++;
	GPIOA->ODR ^= IRQ_MARK_BIT;              //每进来一次 PA1 翻一次，D1 上就多一个边沿
	TIM_ClearITPendingBit(TIM3, TIM_IT_Update);
}
#endif

/* 发一个脉冲：高电平那段就是被测的延时 */
void One_Pulse(void)
{
	uint16_t n = StepUs[Step];

	GPIOA->BSRR = PULSE_BIT;          //直接写寄存器拉高，把 GPIO 的开销压到一两个周期

	if (n >= 1000)                    //1ms 及以上走毫秒通道
	{
		Delay_ms(n / 1000);
	}
	else
	{
		Delay_us(n);
	}

	GPIOA->BRR = PULSE_BIT;           //拉低
}

int main(void)
{
	OLED_Init();
	Key_Init();
	Pulse_Init();

#if WITH_IRQ
	Irq_Init();
#endif

	Show_Step();

	while (1)
	{
		uint8_t KeyNum = Key_GetNum();

		if (KeyNum == 1)              //Key1：加一档，到顶就不再加
		{
			if (Step < 8)
			{
				Step++;
			}
			Show_Step();
		}

		if (KeyNum == 2)              //Key2 短按：减一档，到底就不再减
		{
			if (Step > 0)
			{
				Step--;
			}
			Show_Step();
		}

		if (KeyNum == 3)              //Key2 长按：直接回第 1 档
		{
			Step = 0;
			Show_Step();
		}

		One_Pulse();
		Delay_ms(10);                 //陪跑段，固定 10ms，不参与判据
	}
}


#elif TEST_MODE == 2

/* ============================================================
 *  第二部分：门槛实验（测 GPIO 输入认"高"的电压阈值）
 * ============================================================ */

/*
 * 要回答的问题：这颗芯片的被测脚，节点电压爬到多少伏，它才认"高"？
 *   （12-18～12-19 测的是 PA3；12-20 换脚复验起改成 PA5，以宏 SENSE_PIN 为准。
 *     下面注释里写 PA3 的地方，都是当年的记录，接线时按宏来。）
 * 数据手册（DS5319 Rev 20，Table 36，第 61 页）对标准 IO 给的是
 *   VIH ≥ 0.41×(VDD-2)+1.3 ≈ 1.83V（VDD=3.3V），那是"保证线"，不是实测翻转点。
 *   VIL ≤ 0.28×(VDD-2)+0.8 ≈ 1.16V。见 门槛实验.md 13.17。
 *
 * 接线（面包板右侧空区）：
 *
 *     PA2 ──[1k]───┬── PA5（被测脚）
 *                  │
 *               [22uF]
 *                  │
 *                 GND
 *                  │
 *              示波器 CH1
 *
 *     PA4 ── 示波器 CH2（只做标记，不参与充放电）
 *
 * 原理：
 *   芯片判断"高/低"是瞬时的，示波器看不见那一瞬间。
 *   所以用 RC 把瞬间拉成一条慢斜坡——电容从 0V 慢慢往上爬，
 *   爬到某个电压时它突然翻转，我们让 PA4 在那一刻跳一下。
 *   CH2 那条竖线打在 CH1 曲线上的高度，就是门槛电压。
 *
 * 为什么必须串 1k：
 *   PA2 直接怼电容，回路里只有几十欧姆输出内阻，
 *   τ = 50Ω × 22uF = 1.1ms，一条竖线，什么都读不出来。
 *   串 1k 后 τ = 22ms，整个过程被拉长 20 倍。
 *
 * 为什么被测脚必须用浮空输入：
 *   开内部上拉等于在节点上并一个 40k 到 3.3V，
 *   充电回路变成 1k // 40k，还会把最终电压带偏。浮空最干净。
 *
 * 为什么用寄存器读 IDR 而不是库函数：
 *   GPIO_ReadInputDataBit 是个函数调用，几十个周期，
 *   会把"认高"的时刻往后拖一点点。直接读 IDR 只要几个周期。
 *   IDR 在头文件里是 volatile 的，编译器不会把这个 while 优化掉。
 */

#define CHG_PIN       GPIO_Pin_2   //PA2  充电输出（经 1k 给 22uF 充电）
#define SENSE_PIN     GPIO_Pin_5   //PA5  检测输入（12-20 换脚复验；原先是 PA3）
#define MARK_PIN      GPIO_Pin_4   //PA4  标记输出（认高的那一刻跳高）

/* 死等的保险丝：正常 12ms 就该翻转，这里给到 200ms 左右。
 * 超时只有一种可能——被测脚那根线没插好，或者电容根本没接上。
 * 没有这个保护，程序会永久卡在 while 里，屏幕不动，看起来像板子死了。 */
#define GUARD_MAX     2000000U

uint8_t TimeoutFlag = 0;

void Threshold_Init(void)
{
	GPIO_InitTypeDef GPIO_InitStructure;

	RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA, ENABLE);

	/* PA2 / PA4：推挽输出，上电先拉低 */
	GPIO_InitStructure.GPIO_Mode = GPIO_Mode_Out_PP;
	GPIO_InitStructure.GPIO_Pin = CHG_PIN | MARK_PIN;
	GPIO_InitStructure.GPIO_Speed = GPIO_Speed_50MHz;
	GPIO_Init(GPIOA, &GPIO_InitStructure);

	/* PA3：浮空输入 */
	GPIO_InitStructure.GPIO_Mode = GPIO_Mode_IN_FLOATING;
	GPIO_InitStructure.GPIO_Pin = SENSE_PIN;
	GPIO_Init(GPIOA, &GPIO_InitStructure);

	GPIOA->BRR = CHG_PIN | MARK_PIN;
}

/* 跑一次：放空 → 充电 → 死等 → 打标记 */
void Threshold_Run(void)
{
	uint32_t Guard = 0;

	TimeoutFlag = 0;

	/* 1. 放电。PA2 拉低，电容经 1k 往回放。
	 *    50ms = 2.3τ（τ = 1k × 22uF = 22ms），残压约 0.34V
	 *    （13.13.1 那张表里 1k 那一行就是 0.34V），
	 *    残留那点电压对门槛读数的影响远小于示波器一格。 */
	GPIOA->BRR = CHG_PIN;
	GPIOA->BRR = MARK_PIN;             // 标记一起清掉，保证 CH2 每次都从低起跳
	Delay_ms(50);

	/* 2. 开始充电。这一行的时刻就是示波器上的计时起点 */
	GPIOA->BSRR = CHG_PIN;

	/* 3. 死等翻转 */
	while ((GPIOA->IDR & SENSE_PIN) == 0)
	{
		if (++Guard >= GUARD_MAX)
		{
			TimeoutFlag = 1;
			break;
		}
	}

	/* 4. 跳出循环的这一行，就是芯片"认高"的那一瞬间。
	 *    用 BSRR 直接写，一个周期就出去，不给判定时刻加尾巴。
	 *    超时的话不打标记——示波器上看不到 CH2 上升沿，就是明确的异常信号。 */
	if (TimeoutFlag == 0)
	{
		GPIOA->BSRR = MARK_PIN;
	}

	/* 5. 留 20ms 让示波器把标记之后的曲线也抓全，再进下一轮 */
	Delay_ms(20);
}

int main(void)
{
	OLED_Init();
	Threshold_Init();

	OLED_ShowString(1, 1, "T2 Threshold");
	OLED_ShowString(2, 1, "CHG PA2");
	OLED_ShowString(3, 1, "SEN PA5");

	while (1)
	{
		Threshold_Run();

		if (TimeoutFlag)
		{
			OLED_ShowString(4, 1, "TIMEOUT !");
		}
		else
		{
			OLED_ShowString(4, 1, "MRK PA4  ");
		}
	}
}

#elif TEST_MODE == 3

/* ============================================================
 *  第三部分：VIL 认低门槛（2026-12-20）
 * ============================================================ */

/*
 * 要回答的问题：这颗芯片的被测脚（12-20 起 PA5，之前是 PA3），
 * 电压从 3.3V 往下掉，掉到多少伏，它就不认"高"了？——这个数就是 VIL。
 *
 * 和第二部分是一对：
 *   第二部分问"爬多高才认高"（VIH，测出来 1.67V）
 *   这里问"掉多低就不认高"（VIL）
 * 两个数中间的这段是"死区"，也是芯片抗噪的余量。
 *
 * 接线：和第二部分的 RC 完全一样，一个元件都不用换（1k + 22uF）。
 *       第二部分等的是"往上爬时在哪认高"，这里等的是"往下掉时在哪不认高"，
 *       同一个回路，只改软件等哪个方向。
 *
 *     PA2 ──[1k]──┬── PA5（被测脚）
 *                 │
 *               [22uF]
 *                 │
 *                GND
 *                 │
 *             示波器 CH1
 *
 *     PA4 ── 示波器 CH2（标记）
 *
 * 跑法：
 *   1. PA2 拉低 100ms，把电容放空（顺便清掉上一轮的标记）
 *   2. PA2 拉高 100ms，经 1k 充到接近 3.3V
 *   3. 确认被测脚这时候真的读到高了，读不到就报 CHG FAIL 跳过
 *   4. PA2 拉低，电容经同一只 1k 放电，电压按 e^(-t/22ms) 往下走
 *   5. 死等它读成 0，那一刻 PA4 跳高打标记
 *
 * 读数：
 *   示波器 Trigger 选「单次」，触发源 CH2、上升沿。
 *   抓一次之后，用 Y 光标（水平那条线）横着量，
 *   量到 PA4 上升沿那一刻 CH1 曲线的高度，那个数就是 VIL。
 *
 * 为什么用 Y 光标而不是眼看交点：
 *   CH2 是 0/3.3V 的数字跳变，CH1 是缓降的模拟曲线，
 *   两路垂直档位不一样，屏幕上"看交点"会差几十 mV。
 *   光标读的是数值，不受档位影响。
 *
 * 为什么这个 RC 值够用：
 *   τ = 1k × 22uF = 22ms。从 3.23V 掉到 VIL（约 1.2V）要
 *   22 × ln(3.23/1.2) ≈ 22ms，一格里能拉出明显斜度，光标压得准。
 *   第二部分已经用这套 RC 跑过四档电阻（1k / 1k+510 / 2k / 2.2k），
 *   读数落在 1.64～1.68V 没变，说明 RC 本身不参与结论（13.14）。
 *
 * 为什么充电给 100ms：
 *   4.5 个 τ，充到 98.9%，约 3.23V。差那 0.04V 对读 VIL 没影响——
 *   量的是放电段，不是起点。
 *
 * 为什么软件延迟不影响精度：
 *   跳出 while 到 PA4 拉高，中间隔十几个周期，约 0.2us。
 *   放电斜率在 VIL 附近是 dV/dt = -VIL/τ ≈ -1.2V/22ms ≈ -55mV/ms，
 *   0.2us 里电压只掉了 0.01mV。比示波器一格小四个数量级。
 */

#define CHG_PIN3      GPIO_Pin_2   //PA2  充电/放电，经 1k 接电容
#define SENSE_PIN3    GPIO_Pin_5   //PA5  浮空输入（12-20 换脚复验；原先是 PA3）
#define MARK_PIN3     GPIO_Pin_4   //PA4  认低的那一刻跳高

/* 保险丝：正常情况下放电 22ms 就认低了；就算一路掉到 0V，也只要 127ms。
 * 这里给到 2000 万次空循环——按每次 0.05~0.1us 算，实际 1~2 秒，
 * 比最坏情况还大一个数量级。它只干一件事：万一 1k 断了、电容没接，
 * 被测脚永远读不到低，让它自己跳出来显示 TIMEOUT，
 * 而不是静悄悄卡死、看着像板子坏了。
 *
 * 原来写 600 万是拍脑袋估的（按 0.1us/次 → 600ms），
 * 但编译器实际编出来只要 3~5 条指令，可能只有 250~420ms，
 * 换成大阻值（比如 10k，τ = 220ms）就会误报。改成 2000 万，不用再算。 */
#define GUARD_MAX3    20000000U

uint8_t TimeoutFlag3 = 0;
uint8_t ChargeFlag3  = 0;          //1 = 充完电被测脚还是低，线没接好

void Vil_Init(void)
{
	GPIO_InitTypeDef GPIO_InitStructure;

	RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA, ENABLE);

	/* PA2 / PA4：推挽输出，上电先拉低 */
	GPIO_InitStructure.GPIO_Mode = GPIO_Mode_Out_PP;
	GPIO_InitStructure.GPIO_Pin = CHG_PIN3 | MARK_PIN3;
	GPIO_InitStructure.GPIO_Speed = GPIO_Speed_50MHz;
	GPIO_Init(GPIOA, &GPIO_InitStructure);

	/* 被测脚：浮空输入，不能开上拉，否则等于在节点上并一个 40k */
	GPIO_InitStructure.GPIO_Mode = GPIO_Mode_IN_FLOATING;
	GPIO_InitStructure.GPIO_Pin = SENSE_PIN3;
	GPIO_Init(GPIOA, &GPIO_InitStructure);

	GPIOA->BRR = CHG_PIN3 | MARK_PIN3;
}

/* 跑一次：放空 → 充满 → 放电 → 死等认低 → 打标记 */
void Vil_Run(void)
{
	uint32_t Guard = 0;

	TimeoutFlag3 = 0;
	ChargeFlag3  = 0;

	/* 1. 放空。PA2 拉低，电容经 1k 往回放，100ms 约 4.5τ，放到 1% 以下。
	 *    顺手清掉 MARK，保证 CH2 每一轮都从低起跳。 */
	GPIOA->BRR = CHG_PIN3;
	GPIOA->BRR = MARK_PIN3;
	Delay_ms(100);

	/* 2. 充电。这一行是示波器上的计时起点 */
	GPIOA->BSRR = CHG_PIN3;
	Delay_ms(100);

	/* 3. 充完先验一下：被测脚这时候必须是高。
	 *    读到低只有三种可能——跳线没插、电容没接、被测脚短到地。
	 *    这时候不能往下测，否则"根本没充上电"会被读成"VIL 高得离谱"。 */
	if ((GPIOA->IDR & SENSE_PIN3) == 0)
	{
		ChargeFlag3 = 1;
		GPIOA->BRR = CHG_PIN3;
		Delay_ms(20);
		return;
	}

	/* 4. 开始放电。电压从约 3.23V 往下走，τ = 22ms */
	GPIOA->BRR = CHG_PIN3;

	/* 5. 死等认低 */
	while ((GPIOA->IDR & SENSE_PIN3) != 0)
	{
		if (++Guard >= GUARD_MAX3)
		{
			TimeoutFlag3 = 1;
			break;
		}
	}

	/* 6. 跳出的这一行就是"认低"的瞬间。用 BSRR 一个周期打出去。
	 *    超时就不打标记——CH2 上没有上升沿，就是明确的异常。 */
	if (TimeoutFlag3 == 0)
	{
		GPIOA->BSRR = MARK_PIN3;
	}

	/* 7. 留 20ms 让示波器把标记之后的曲线也抓全 */
	Delay_ms(20);
}

int main(void)
{
	OLED_Init();
	Vil_Init();

	OLED_ShowString(1, 1, "T2 VIL");
	OLED_ShowString(2, 1, "CHG PA2");
	OLED_ShowString(3, 1, "SEN PA5");

	while (1)
	{
		Vil_Run();

		if (ChargeFlag3)
		{
			OLED_ShowString(4, 1, "CHG FAIL");
		}
		else if (TimeoutFlag3)
		{
			OLED_ShowString(4, 1, "TIMEOUT !");
		}
		else
		{
			OLED_ShowString(4, 1, "MRK PA4 ");
		}
	}
}

#elif TEST_MODE == 4

/* ============================================================
 *  第四部分：1us × N 累积误差（2026-12-20）
 * ============================================================ */

/*
 * 要回答的问题：7.2 说"Delay_us 每次调用固定多收 792ns"。
 * 这个数是这么来的——1us 档实测 1.92us，减掉名义 1us，
 * 剩下的 0.92us 全算成"固定开销"。这是单点外推，
 * 没人验证过"连续调 N 次，总时长真的是 N 倍"。
 *
 * 这里直接量总时长，用斜率说话：
 *   每次调用都付一次开销  → T(N) 对 N 是过原点的直线，斜率 ≈ 1.79us
 *   开销只在第一次出现    → 斜率会掉到 1.00us 附近
 *   两点一测，曲线一画，就没得争了。
 *
 * 接线：只有一根
 *
 *     PA0 ── 示波器 CH1，地夹接 GND
 *
 *   门槛那套 1k + 22uF 挂在 PA2 / PA5 上，和 PA0 无关，不用拆。
 *
 * 跑法：
 *   PA0 拉高 → for(i=0;i<N;i++) Delay_us(1) → PA0 拉低
 *   高电平宽度 = N 次调用的总耗时
 *
 *   Key1 加档 / Key2 减档 / Key2 长按回第 1 档（和第一部分一样）
 *
 * 为什么这里允许出现 for 循环（第一部分明令禁止）：
 *   第一部分量的是"一次调用的纯成本"，所以只许出现一个 Delay_us。
 *   这里量的是"连续调用到底花多少"，循环本身的开销就是真实成本的一部分，
 *   拿掉反而失真。但它是混进来的，得说清楚——
 *   每次循环约 5~8 个周期（72MHz 下 0.07~0.11us），
 *   N=1000 时叠 70~110us，占 1790us 的 5% 左右。
 *   所以斜率会比"纯 Delay_us 开销"略大一点，写结论时要把这层扣掉。
 *
 * 九档的预期总时长（按每次 1.79us 算）和推荐时基：
 *
 *   档 | N    | 预期     | 时基      | 占几格
 *   ---|------|----------|-----------|-------
 *   1  | 1    | 1.79us   | 500ns/div | 3.6
 *   2  | 2    | 3.58us   | 1us/div   | 3.6
 *   3  | 5    | 8.95us   | 2us/div   | 4.5
 *   4  | 10   | 17.9us   | 5us/div   | 3.6
 *   5  | 20   | 35.8us   | 10us/div  | 3.6
 *   6  | 50   | 89.5us   | 20us/div  | 4.5
 *   7  | 100  | 179us    | 50us/div  | 3.6
 *   8  | 500  | 895us    | 200us/div | 4.5
 *   9  | 1000 | 1790us   | 500us/div | 3.6
 *
 * 时间紧就只测 1 / 7 / 9 三档，三个点已经够定斜率和截距。
 *
 * 读数：还是用时间光标（X 光标）量脉宽，别用 Vpp 那一路。
 *   触发选 CH1、上升沿、Single，触发电平 1.5V。
 */

#define BURST_PIN     GPIO_Pin_0   //PA0  被测信号

/* 九档，单位是"调用次数"。和第一部分的九档不是一回事，别混 */
static const uint16_t BurstN[9] = {1, 2, 5, 10, 20, 50, 100, 500, 1000};

uint8_t Step4 = 0;

void Burst_Init(void)
{
	GPIO_InitTypeDef GPIO_InitStructure;

	RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA, ENABLE);

	GPIO_InitStructure.GPIO_Mode = GPIO_Mode_Out_PP;
	GPIO_InitStructure.GPIO_Pin = BURST_PIN;
	GPIO_InitStructure.GPIO_Speed = GPIO_Speed_50MHz;
	GPIO_Init(GPIOA, &GPIO_InitStructure);

	GPIOA->BRR = BURST_PIN;
}

void Burst_Show(void)
{
	OLED_ShowString(1, 1, "T2 1usxN");
	OLED_ShowNum(1, 9, Step4 + 1, 1);

	OLED_ShowString(2, 1, "N=");
	OLED_ShowNum(2, 3, BurstN[Step4], 4);

	OLED_ShowString(3, 1, "PA0 to CH1");
}

/* 拉高 → 连续调 N 次 → 拉低。高电平宽度就是被测的总时长 */
void Burst_One(void)
{
	uint16_t i;
	uint16_t n = BurstN[Step4];

	GPIOA->BSRR = BURST_PIN;          //直接写寄存器，把两端的 GPIO 开销压到一两个周期

	for (i = 0; i < n; i++)
	{
		Delay_us(1);
	}

	GPIOA->BRR = BURST_PIN;
}

int main(void)
{
	OLED_Init();
	Key_Init();
	Burst_Init();

	Burst_Show();

	while (1)
	{
		uint8_t KeyNum = Key_GetNum();

		if (KeyNum == 1 && Step4 < 8)
		{
			Step4++;
			Burst_Show();
		}

		if (KeyNum == 2 && Step4 > 0)
		{
			Step4--;
			Burst_Show();
		}

		if (KeyNum == 3)
		{
			Step4 = 0;
			Burst_Show();
		}

		Burst_One();
		Delay_ms(10);                 //陪跑段，固定 10ms，不参与判据
	}
}

#endif
