

#include "xorshift16.h"



XORShift16_t XORShift16_Create_Object(uint16_t seed)
{
	XORShift16_t generator;
	
	generator.state = seed;
	
	return generator;
}


// ===============================================================================


uint16_t XORShift16_Get_Value(XORShift16_t *generator)
{
	uint16_t t = generator->state;
	
	t ^= (t << 7);
	t ^= (t >> 9);
	t ^= (t << 8);
	
	generator->state = t;
	
	return generator->state;
}


// ===============================================================================


bool XORShift16_Get_Bool_Value(XORShift16_t *generator)
{
	return (bool)(XORShift16_Get_Value(generator) & 0x8000);
}


uint16_t XORShift16_Get_Value_From_Range(XORShift16_t *generator, uint16_t min, uint16_t max)
{
	if (min == max)
	{
		return min;
	}
	
	if (min > max)
	{
		uint16_t tmp = min;
		
		min = max;
		
		max = tmp;
	}
	
	
	uint16_t r = XORShift16_Get_Value(generator);

	return min + (r % (max - min));
}


uint16_t XORShift16_Get_Value_From_Range_Without_Bias(XORShift16_t *generator, uint16_t min, uint16_t max)
{
	if (min == max)
	{
		return min;
	}

	if (min > max)
	{
		uint16_t tmp = min;
		
		min = max;
		
		max = tmp;
	}


	uint16_t range = max - min;

	uint16_t limit = (uint16_t)(0x10000u % range);


	if (limit == 0)
	{
		return min + (XORShift16_Get_Value(generator) % range);
	}

	uint16_t threshold = (uint16_t)(0U - limit);

	uint16_t r;
	

	do
	{
		r = XORShift16_Get_Value(generator);
	}
	while (r >= threshold);


	return min + (r % range);
}


