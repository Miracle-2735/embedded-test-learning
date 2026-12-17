#include "stm32f10x.h"                  // Device header
#include "OLED.h"
#include "Key.h"
#include "Delay.h"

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
