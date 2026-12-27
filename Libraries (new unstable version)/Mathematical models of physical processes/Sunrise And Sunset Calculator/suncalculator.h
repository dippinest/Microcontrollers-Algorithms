

// ===============================================================================
//
// Эта библиотека реализует калькулятор,
// рассчитывающий время восхода и захода Солнца на планете Земля (в часах и минутах),
// учитывая следующие параметры:
//
// -- день месяца
// -- месяц
// -- текущий год
// -- широту
// -- долготу
// -- смещение времени по UTC
//
// Данный калькулятор удобно использовать в автоматизированных системах управления
// (например, для управления освещеним, когда нет возможности
// использовать внешние датчики освещения).
//
// Используемые формулы и коэффициенты реализуют упрощённую модель
// NOAA Solar Calculator (https://gml.noaa.gov/grad/solcalc/).
//
// ВНИМАНИЕ! Данная библиотека использует операции с плавающей точкой
// и тригонометрические функции для вычислений!
// Используйте данную библиотеку с осторожностью на слабых системах!
//
// -------------------------------------------------------------------------------
//
// This library implements a calculator that calculates
// the sunrise and sunset times on planet Earth (in hours and minutes),
// taking into account the following parameters:
//
// -- day of the month
// -- month
// -- current year
// -- latitude
// -- longitude
// -- UTC time offset
//
// This calculator is convenient to use in automated control systems
// (for example, for lighting control when it is not possible
// to use external light sensors).
//
// The formulas and coefficients used implement a simplified model
// of the NOAA Solar Calculator (https://gml.noaa.gov/grad/solcalc/).
//
// ATTENTION! This library uses floating‑point operations
// and trigonometric functions for calculations!
// Use this library with caution on low‑performance systems!
//
// ===============================================================================


#ifndef SUNCALCULATOR_H_
#define SUNCALCULATOR_H_


#include <math.h>

#include <stdint.h>

#include <stdlib.h>




// ===============================================================================


#define SUNCALC_M_PI  3.14159265358979f
#define SUNCALC_DEG_TO_RAD  (SUNCALC_M_PI / 180.0f)
#define SUNCALC_RAD_TO_DEG  (180.0f / SUNCALC_M_PI)

// стандартный зенит для восхода/захода (90°50').
// он учитывает рефракцию и радиус солнечного диска
//
// -------------------------------------------------------------------------------
// standard zenith for sunrise/sunset (90°50').
// it takes into account the refraction and the radius of the solar disk
//
#define SUNCALC_ZENITH_DEG  (90.833f)


// cos(90.833°) - константа для стандартного зенита
//
// -------------------------------------------------------------------------------
// cos(90.833°) — a constant for the standard zenith
//
#define SUNCALC_COS_ZENITH  (-0.0145388f)


// ===============================================================================




// ===============================================================================


typedef struct
{
	float   latitude;
	float   longitude;
	
	int8_t  utc_offset;

} SunCalculator_Location_t;


typedef struct
{
	uint8_t  day_of_month;
	uint8_t  month;
	uint16_t year;

} SunCalculator_Date_t;


typedef struct
{
	uint8_t hours;
	uint8_t minutes;

} SunCalculator_SunTime_t;


typedef enum
{
	SUNCALC_OK = 0,
	SUNCALC_ERR_POLAR_DAY,
	SUNCALC_ERR_POLAR_NIGHT,
	SUNCALC_ERR_INVALID_INPUT_PARAMETERS

} SunCalculator_Result;


// ===============================================================================




// ===============================================================================

SunCalculator_Result SUN_Calculate_Sunrise_Sunset
(
const SunCalculator_Date_t     *date,
const SunCalculator_Location_t *location,

SunCalculator_SunTime_t *sunrise,
SunCalculator_SunTime_t *sunset
);

// ===============================================================================




#endif







