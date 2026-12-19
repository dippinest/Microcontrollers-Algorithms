

// ===============================================================================
//
// Библиотека генератора псевдослучайных чисел.
// В ней реализуется ГПСЧ семейства Xorshift с длиной регистра 16 бит.
// Описание алгоритма взято из Википедии: https://ru.wikipedia.org/wiki/Xorshift
//
// При генерации числа в пределах диапазона min и max необходимо учитывать,
// что стандартная функция "XORShift16_Get_Value_From_Range"
// имеют смещение в сторону младших бит (bias) при больших значениях диапазонов.
// Для небольших диапазонов с разницей в 10-1000 это смещение
// практически незаметно, однако при бОльшей разнице это смещение становится
// значительно заметнее.
//
// При использовании ГПСЧ в простых сценариях с небольшим диапазоном
// или при необходимости экономии памяти программы используйте функцию
// "XORShift16_Get_Value_From_Range".
// Для более серьёзных задач используйте функцию, нивелирующию смещение
// (функция "XORShift16_Get_Value_From_Range_Without_Bias")
//
// -------------------------------------------------------------------------------
//
// The library of the pseudorandom number generator.
// It implements the Xorshift family RNG with a register length of 16 bits.
// The description of the algorithm is taken
// from Wikipedia: https://en.wikipedia.org/wiki/Xorshift
//
// When generating a number within the range min and max,
// it is necessary to take into account that the standard function
// "XORShift16_Get_Value_From_Range"
// have a bias towards the lower bits (bias) when the ranges are large.
// For small ranges with a difference of 10–1000, this bias
// is practically unnoticeable, but with a larger difference, this bias
// becomes significantly more noticeable.
//
// When using a PRNG in simple scenarios with a small range or
// when you need to save program memory,
// use the "XORShift16_Get_Value_From_Range" function;
// for more serious tasks, use functions that eliminate biases
// (the "XORShift16_Get_Value_From_Range_Without_Bias" function)
//
// ===============================================================================


#ifndef XORSHIFT16_H_
#define XORSHIFT16_H_


#include <stdint.h>
#include <stdbool.h>



typedef struct
{
	uint16_t state;
	
} XORShift16_t;


XORShift16_t XORShift16_Create_Object(uint16_t seed);


// ===============================================================================


uint16_t XORShift16_Get_Value(XORShift16_t *generator);


// ===============================================================================


bool XORShift16_Get_Bool_Value(XORShift16_t *generator);


uint16_t XORShift16_Get_Value_From_Range(XORShift16_t *generator, uint16_t min, uint16_t max);

uint16_t XORShift16_Get_Value_From_Range_Without_Bias(XORShift16_t *generator, uint16_t min, uint16_t max);


#endif



