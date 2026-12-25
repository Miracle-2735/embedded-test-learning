#include "stm32f10x.h"
#include "Delay.h"

/*
 * T-5 电容 RC 反测
 * 目的：给 RC 电路灌一个 3.3V 方波，看电容电压怎么爬，反算 C 到底多大
 *
 * 接线：PA0 -- 1kΩ -- C 正极；C 负极 -- GND
 *       示波器探头夹 C 正极、地夹 GND；CH2 可以夹 PA0 看输入那一步
 * 波形：PA0 低 300ms（放电）-> PA0 高 300ms（充电），一个周期 0.6s
 *
 * 为什么是 300ms：tau = 1kΩ x 22uF = 22ms，300ms 约等于 13.6 个 tau，
 * 电容每次都放到 0V、充到 99.99% 以上，不会把上一次的残压带进下一次测量。
 * 这里只要"够长"，不追求精确——精确的毫秒开销已经在 T-2 测过了。
 */

#define T5_PORT      GPIOA
#define T5_PIN       GPIO_Pin_0
#define T5_HOLD_MS   300

static void T5_GPIO_Init(void)
{
	GPIO_InitTypeDef GPIO_InitStructure;

	RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA, ENABLE);

	GPIO_InitStructure.GPIO_Mode  = GPIO_Mode_Out_PP;
	GPIO_InitStructure.GPIO_Pin   = T5_PIN;
	GPIO_InitStructure.GPIO_Speed = GPIO_Speed_50MHz;
	GPIO_Init(T5_PORT, &GPIO_InitStructure);

	GPIO_ResetBits(T5_PORT, T5_PIN);
}

int main(void)
{
	T5_GPIO_Init();

	while (1)
	{
		/* 低电平：电容通过 1kΩ 与 PA0 拉到 0V，放电 */
		GPIO_ResetBits(T5_PORT, T5_PIN);
		Delay_ms(T5_HOLD_MS);

		/* 高电平：3.3V 经 1kΩ 给电容充电，示波器就看这一段 */
		GPIO_SetBits(T5_PORT, T5_PIN);
		Delay_ms(T5_HOLD_MS);
	}
}
