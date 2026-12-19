

#include "xorshift32.h"



XORShift32_t XORShift32_Create_Object(uint32_t seed)
{
	XORShift32_t generator;
	
	generator.state = seed;
	
	return generator;
}


// ===============================================================================


uint32_t XORShift32_Get_Value(XORShift32_t *generator)
{
	uint32_t t = generator->state;
	
	t ^= (t << 13);
	t ^= (t >> 17);
	t ^= (t << 5);
	
	generator->state = t;
	
	return generator->state;
}


// ===============================================================================


bool XORShift32_Get_Bool_Value(XORShift32_t *generator)
{
	return (bool)(XORShift32_Get_Value(generator) & (1UL << 31));
}


uint32_t XORShift32_Get_Value_From_Range(XORShift32_t *generator, uint32_t min, uint32_t max)
{
	if (min == max)
	{
		return min;
	}
	
	if (min > max)
	{
		uint32_t tmp = min;
		
		min = max;
		
		max = tmp;
	}
	
	
	uint32_t r = XORShift32_Get_Value(generator);

	return min + (r % (max - min));
}


uint32_t XORShift32_Get_Value_From_Range_Without_Bias(XORShift32_t *generator, uint32_t min, uint32_t max)
{
	if (min == max)
	{
		return min;
	}
	
	if (min > max)
	{
		uint32_t tmp = min;
		
		min = max;
		
		max = tmp;
	}
	
	
	uint32_t range = max - min;

	uint32_t limit = (uint32_t)(0UL - range) % range;
	

	if (limit == 0)
	{
		return min + (XORShift32_Get_Value(generator) % range);
	}
	

	uint32_t threshold = 0UL - limit;

	uint32_t r;
	

	do
	{
		r = XORShift32_Get_Value(generator);
	}
	while (r >= threshold);
	

	return min + (r % range);
}



