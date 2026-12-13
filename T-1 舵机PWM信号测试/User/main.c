#include "stm32f10x.h"                  // Device header
#include "OLED.h"
#include "Servo.h"
#include "Key.h"

/*
 * T-1 舵机PWM信号测试
 *
 * 输出 50Hz、脉宽随角度变化的舵机信号。
 *   Key1（PB1） 短按：角度 +10°
 *   Key2（PB11）短按：角度 -10°
 *   Key2（PB11）长按（超过 1 秒）：回到初始位 90°
 * 角度范围锁在 0~180°，对应的脉宽就是 500~2500us。
 *
 * 为什么要按键：写死一个角度，改一次就得重新烧一次，找舵机的实际行程太慢。
 * 有了按键，可以一路点过去，看它在哪个脉宽开始顶死、在哪个脉宽真的到头。
 *
 * 为什么要有上下限：舵机只认 0.5~2.5ms。CCR 一旦超出 500~2500，舵机会顶死、
 * 堵转、发烫。所以按键到边界就不再加，宁可少走一步，也不让脉宽越界。
 */

uint8_t  KeyNum;
uint16_t Angle = 90;              //角度，整数，锁在 0~180
uint16_t Pulse;                   //当前角度对应的脉宽，单位 us

#define HOME_ANGLE   90           //初始位：正中间

/* 把角度换算成脉宽，并刷新 OLED 上的两行显示 */
void Show_All(void)
{
	Pulse = Angle / 180.0 * 2000 + 500;   //0°→500us，180°→2500us

	OLED_ShowString(1, 1, "Angle");
	OLED_ShowNum(1, 7, Angle, 3);

	OLED_ShowString(2, 1, "Pulse");
	OLED_ShowNum(2, 7, Pulse, 4);
	OLED_ShowString(2, 12, "us");
}

int main(void)
{
	OLED_Init();
	Servo_Init();                 //内部调 PWM_Init：TIM2_CH2 → PA1，50Hz
	Key_Init();

	Servo_SetAngle(Angle);        //上电先给 90°，脉宽 1500us
	Show_All();

	while(1)
	{
		KeyNum = Key_GetNum();

		if (KeyNum == 1)          //Key1：角度 +10°，最高停在 180°，再按不再加
		{
			if (Angle <= 170)
			{
				Angle += 10;
			}
			Servo_SetAngle(Angle);
			Show_All();
		}

		if (KeyNum == 2)          //Key2 短按：角度 -10°，最低停在 0°，再按不再减
		{
			if (Angle >= 10)
			{
				Angle -= 10;
			}
			Servo_SetAngle(Angle);
			Show_All();
		}

		if (KeyNum == 3)          //Key2 长按：不论现在在哪，都回初始位
		{
			Angle = HOME_ANGLE;
			Servo_SetAngle(Angle);
			Show_All();
		}
	}
}
