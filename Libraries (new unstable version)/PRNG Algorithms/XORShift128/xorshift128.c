

#include "xorshift128.h"



void XORShift128_Initialize_Object
(
	XORShift128_t *generator,

	uint32_t seed_0,
	uint32_t seed_1,
	uint32_t seed_2,
	uint32_t seed_3
)
{
	generator->state_0 = seed_0;
	generator->state_1 = seed_1;
	generator->state_2 = seed_2;
	generator->state_3 = seed_3;
}


// ===============================================================================


uint32_t XORShift128_Get_Value(XORShift128_t *generator)
{
	uint32_t t = generator->state_3;
	
	uint32_t s = generator->state_0;
	
	generator->state_3 = generator->state_2;
	generator->state_2 = generator->state_1;
	generator->state_1 = s;
	
	t ^= (t << 11);
	t ^= (t >> 8);
	
	generator->state_0 = t ^ s ^ (s >> 19);
	
	return generator->state_0;
}


// ===============================================================================


bool XORShift128_Get_Bool_Value(XORShift128_t *generator)
{
	return (bool)(XORShift128_Get_Value(generator) & (1UL << 31));
}


uint32_t XORShift128_Get_Value_From_Range(XORShift128_t *generator, uint32_t min, uint32_t max)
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
	
	
	uint32_t r = XORShift128_Get_Value(generator);

	return min + (r % (max - min));
}


uint32_t XORShift128_Get_Value_From_Range_Without_Bias(XORShift128_t *generator, uint32_t min, uint32_t max)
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
		return min + (XORShift128_Get_Value(generator) % range);
	}
	

	uint32_t threshold = 0UL - limit;

	uint32_t r;
	

	do
	{
		r = XORShift128_Get_Value(generator);
	}
	while (r >= threshold);
	

	return min + (r % range);
}



