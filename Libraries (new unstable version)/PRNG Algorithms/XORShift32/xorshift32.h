

// ===============================================================================
//
// Библиотека генератора псевдослучайных чисел.
// В ней реализуется ГПСЧ семейства Xorshift с длиной регистра 32 бит.
// Описание алгоритма взято из Википедии: https://ru.wikipedia.org/wiki/Xorshift
//
// При генерации числа в пределах диапазона min и max необходимо учитывать,
// что стандартные функции "XORShift32_Get_UInt32_Value" и
// "XORShift32_Get_Int32_Value" имеют смещение в сторону младших бит (bias)
// при больших значениях диапазонов.
// Для небольших диапазонов с разницей в 10-1000 это смещение
// практически незаметно, однако при бОльшей разнице это смещение становится
// значительно заметнее.
//
// При использовании ГПСЧ в простых сценариях с небольшим диапазоном
// или при необходимости экономии памяти программы используйте функции
// "XORShift32_Get_UInt32_Value" и "XORShift32_Get_Int32_Value".
// Для более серьёзных задач используйте функции, нивелирующие смещения
// (функции "XORShift32_Get_UInt32_Value_Without_Bias"
// и "XORShift32_Get_Int32_Value_Without_Bias")
//
// -------------------------------------------------------------------------------
//
// The library of the pseudorandom number generator.
// It implements the Xorshift family RNG with a register length of 32 bits.
// The description of the algorithm is taken
// from Wikipedia: https://en.wikipedia.org/wiki/Xorshift
//
// When generating a number within the range min and max,
// it is necessary to take into account that the standard functions
// "XORShift32_Get_UInt32_Value" and "XORShift32_Get_Int32_Value"
// have a bias towards the lower bits (bias) when the ranges are large.
// For small ranges with a difference of 10–1000, this bias
// is practically unnoticeable, but with a larger difference, this bias
// becomes significantly more noticeable.
//
// When using a PRNG in simple scenarios with a small range or
// when you need to save program memory,
// use the "XORShift32_Get_UInt32_Value"
// and "XORShift32_Get_Int32_Value" functions; for more serious tasks,
// use functions that eliminate biases
// (the "XORShift32_Get_UInt32_Value_Without_Bias" and
// "XORShift32_Get_Int32_Value_Without_Bias" functions)
//
// ===============================================================================


#ifndef XORSHIFT32_H_
#define XORSHIFT32_H_


#include <stdint.h>
#include <stdbool.h>



typedef struct
{
	uint32_t state;
	
} XORShift32_t;


XORShift32_t XORShift32_Create_Object(uint32_t seed);


// ===============================================================================


uint32_t XORShift32_Get_Value(XORShift32_t *generator);


// ===============================================================================


bool XORShift32_Get_Bool_Value(XORShift32_t *generator);




uint32_t XORShift32_Get_UInt32_Value(XORShift32_t *generator, uint32_t min, uint32_t max);

int32_t XORShift32_Get_Int32_Value(XORShift32_t *generator, int32_t min, int32_t max);



uint32_t XORShift32_Get_UInt32_Value_Without_Bias(XORShift32_t *generator, uint32_t min, uint32_t max);

int32_t XORShift32_Get_Int32_Value_Without_Bias(XORShift32_t *generator, int32_t min, int32_t max);


#endif



