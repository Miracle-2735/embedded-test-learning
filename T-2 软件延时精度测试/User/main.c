#include "stm32f10x.h"                  // Device header
#include "OLED.h"
#include "Key.h"
#include "Delay.h"

/*
 * T-2 工程：两种实验共用一份代码，靠下面这个宏切换
 *
 *   1 = 脉冲延时精度测试（轮1 / 轮2，已完成，数据已归档）
 *   2 = 门槛实验：测 GPIO 输入认"高"的电压阈值（T-2 欠的那笔账）
 *
 * 改完宏要重新编译下载。
 */
#define TEST_MODE     2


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


#else

/* ============================================================
 *  第二部分：门槛实验（测 GPIO 输入认"高"的电压阈值）
 * ============================================================ */

/*
 * 要回答的问题：这颗芯片的 PA3，节点电压爬到多少伏，它才认"高"？
 * 数据手册写的是 0.7 × VDD ≈ 2.31V，那是典型值，不是你这颗的实测值。
 *
 * 接线（面包板右侧空区）：
 *
 *     PA2 ──[10k]──┬── PA3
 *                  │
 *                [1uF]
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
 *   爬到某个电压时 PA3 突然翻转，我们让 PA4 在那一刻跳一下。
 *   CH2 那条竖线打在 CH1 曲线上的高度，就是门槛电压。
 *
 * 为什么必须串 10k：
 *   PA2 直接怼电容，回路里只有几十欧姆输出内阻，
 *   τ = 50Ω × 1uF = 50us，一条竖线，什么都读不出来。
 *   串 10k 后 τ = 10ms，整个过程被拉长 200 倍。
 *
 * 为什么 PA3 用浮空输入：
 *   开内部上拉等于在节点上并一个 40k 到 3.3V，
 *   充电回路变成 10k // 40k，还会把最终电压带偏。浮空最干净。
 *
 * 为什么用寄存器读 IDR 而不是库函数：
 *   GPIO_ReadInputDataBit 是个函数调用，几十个周期，
 *   会把"认高"的时刻往后拖一点点。直接读 IDR 只要几个周期。
 *   IDR 在头文件里是 volatile 的，编译器不会把这个 while 优化掉。
 */

#define CHG_PIN       GPIO_Pin_2   //PA2  充电输出（经 10k 给电容充电）
#define SENSE_PIN     GPIO_Pin_3   //PA3  检测输入（就是被测的那只脚）
#define MARK_PIN      GPIO_Pin_4   //PA4  标记输出（认高的那一刻跳高）

/* 死等的保险丝：正常 12ms 就该翻转，这里给到 200ms 左右。
 * 超时只有一种可能——PA3 那根线没插好，或者电容根本没接上。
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

	/* 1. 放电。PA2 拉低，电容经 10k 往回放。
	 *    50ms = 5τ（τ = 10k × 1uF = 10ms），放到初始值的 0.7% 以下，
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
	OLED_ShowString(3, 1, "SEN PA3");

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

#endif
