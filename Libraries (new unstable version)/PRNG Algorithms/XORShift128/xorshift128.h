

// ===============================================================================
//
// Библиотека генератора псевдослучайных чисел.
// В ней реализуется ГПСЧ семейства Xorshift с длиной регистра 128 бит.
// Описание алгоритма взято из Википедии: https://ru.wikipedia.org/wiki/Xorshift
//
// При генерации числа в пределах диапазона min и max необходимо учитывать,
// что стандартная функция "XORShift128_Get_Value_From_Range"
// имеют смещение в сторону младших бит (bias) при больших значениях диапазонов.
// Для небольших диапазонов с разницей в 10-1000 это смещение
// практически незаметно, однако при бОльшей разнице это смещение становится
// значительно заметнее.
//
// При использовании ГПСЧ в простых сценариях с небольшим диапазоном
// или при необходимости экономии памяти программы используйте функцию
// "XORShift128_Get_Value_From_Range".
// Для более серьёзных задач используйте функцию, нивелирующию смещение
// (функция "XORShift128_Get_Value_From_Range_Without_Bias")
//
// -------------------------------------------------------------------------------
//
// The library of the pseudorandom number generator.
// It implements the Xorshift family RNG with a register length of 128 bits.
// The description of the algorithm is taken
// from Wikipedia: https://en.wikipedia.org/wiki/Xorshift
//
// When generating a number within the range min and max,
// it is necessary to take into account that the standard function
// "XORShift128_Get_Value_From_Range"
// have a bias towards the lower bits (bias) when the ranges are large.
// For small ranges with a difference of 10–1000, this bias
// is practically unnoticeable, but with a larger difference, this bias
// becomes significantly more noticeable.
//
// When using a PRNG in simple scenarios with a small range or
// when you need to save program memory,
// use the "XORShift128_Get_Value_From_Range" function;
// for more serious tasks, use functions that eliminate biases
// (the "XORShift128_Get_Value_From_Range_Without_Bias" function)
//
// ===============================================================================


#ifndef XORSHIFT128_H_
#define XORSHIFT128_H_



#include <stdint.h>
#include <stdbool.h>


typedef struct
{
	uint32_t state_0;
	uint32_t state_1;
	uint32_t state_2;
	uint32_t state_3;
	
} XORShift128_t;


void XORShift128_Initialize_Object
(
	XORShift128_t *generator,
	
	uint32_t seed_0,
	uint32_t seed_1,
	uint32_t seed_2,
	uint32_t seed_3
);


// ===============================================================================


uint32_t XORShift128_Get_Value(XORShift128_t *generator);


// ===============================================================================


bool XORShift128_Get_Bool_Value(XORShift128_t *generator);


uint32_t XORShift128_Get_Value_From_Range(XORShift128_t *generator, uint32_t min, uint32_t max);

uint32_t XORShift128_Get_Value_From_Range_Without_Bias(XORShift128_t *generator, uint32_t min, uint32_t max);


#endif



