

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




uint32_t XORShift32_Get_UInt32_Value(XORShift32_t *generator, uint32_t min, uint32_t max)
{
	uint32_t r = XORShift32_Get_Value(generator);

	return min + (r % (max - min));
}

int32_t XORShift32_Get_Int32_Value(XORShift32_t *generator, int32_t min, int32_t max)
{
	uint32_t r = XORShift32_Get_UInt32_Value(generator, (uint32_t)min, (uint32_t)max);

	return (int32_t)r;
}




uint32_t XORShift32_Get_UInt32_Value_Without_Bias(XORShift32_t *generator, uint32_t min, uint32_t max)
{
	uint32_t range = max - min;
	

	uint32_t limit = (uint32_t)(0U - range) % range;
	

	if (limit == 0)
	{
		return min + (XORShift32_Get_Value(generator) % range);
	}
	

	uint32_t threshold = 0U - limit;

	uint32_t r;
	

	do
	{
		r = XORShift32_Get_Value(generator);
	}
	while (r >= threshold);
	

	return min + (r % range);
}

int32_t XORShift32_Get_Int32_Value_Without_Bias(XORShift32_t *generator, int32_t min, int32_t max)
{
	uint32_t range = (uint32_t)max - (uint32_t)min;

	uint32_t limit = (uint32_t)(0U - range) % range;


	uint32_t offset;


	if (limit == 0)
	{
		offset = XORShift32_Get_Value(generator) % range;
	}
	else
	{
		uint32_t threshold = 0U - limit;

		uint32_t r;
		

		do
		{
			r = XORShift32_Get_Value(generator);
		}
		while (r >= threshold);
		

		offset = r % range;
	}


	return (int32_t)((uint32_t)min + offset);
}



