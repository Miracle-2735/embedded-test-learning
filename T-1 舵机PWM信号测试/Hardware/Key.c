#include "stm32f10x.h"                  // Device header
#include "Delay.h"

/*
 * 按键：
 *   PB1  → Key1，短按，返回 1
 *   PB11 → Key2，短按返回 2，按住超过 1 秒返回 3
 *
 * 长按怎么判：按下之后不是马上等松手，而是一边等一边数十毫秒。
 * 数到 100 次（也就是 1 秒）还没松手，就认定是长按，直接返回 3；
 * 中途松了，就是短按，返回 2。
 *
 * 为什么长按要有个上限：不设上限的话，手指一直按着，程序就一直在等，
 * 舵机也就一直不动。数到 1 秒就出手，用户多按一会儿也不会没响应。
 */

#define LONG_PRESS_MS   1000      //按住超过这么久算长按
#define CHECK_STEP_MS   10        //每 10ms 数一次

void Key_Init(void)
{
	RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOB, ENABLE);
	
	GPIO_InitTypeDef GPIO_InitStructure;
	GPIO_InitStructure.GPIO_Mode = GPIO_Mode_IPU;
	GPIO_InitStructure.GPIO_Pin = GPIO_Pin_1 | GPIO_Pin_11;
	GPIO_InitStructure.GPIO_Speed = GPIO_Speed_50MHz;
	GPIO_Init(GPIOB, &GPIO_InitStructure);
}

/* 等按键松手，同时数按了多久，最长数到 LONG_PRESS_MS 就停 */
static uint16_t Key_WaitRelease(uint16_t Pin)
{
	uint16_t HoldTime = 0;
	
	while (GPIO_ReadInputDataBit(GPIOB, Pin) == 0)
	{
		Delay_ms(CHECK_STEP_MS);
		HoldTime += CHECK_STEP_MS;
		
		if (HoldTime >= LONG_PRESS_MS)
		{
			break;                       //按够久了，不用再等
		}
	}
	
	return HoldTime;
}

uint8_t Key_GetNum(void)
{
	uint8_t  KeyNum = 0;
	uint16_t HoldTime;

	/* Key1：只有短按 */
	if (GPIO_ReadInputDataBit(GPIOB, GPIO_Pin_1) == 0)
	{
		Delay_ms(20);                    //消抖
		Key_WaitRelease(GPIO_Pin_1);
		Delay_ms(20);
		KeyNum = 1;
	}

	/* Key2：短按 2，长按 3 */
	if (GPIO_ReadInputDataBit(GPIOB, GPIO_Pin_11) == 0)
	{
		Delay_ms(20);                    //消抖
		HoldTime = Key_WaitRelease(GPIO_Pin_11);

		if (HoldTime >= LONG_PRESS_MS)
		{
			KeyNum = 3;                  //长按
			while (GPIO_ReadInputDataBit(GPIOB, GPIO_Pin_11) == 0);  //等真的松手，防止连着触发
			Delay_ms(20);
		}
		else
		{
			KeyNum = 2;                  //短按
			Delay_ms(20);
		}
	}

	return KeyNum;
}
