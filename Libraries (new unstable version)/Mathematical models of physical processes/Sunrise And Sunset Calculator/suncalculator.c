


#include "suncalculator.h"




// ===============================================================================


static uint16_t _SunCalculator_Get_Day_Of_Year(const SunCalculator_Date_t *date)
{
	static const uint16_t days_before_month[12] =
	{
		0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334
	};

	uint16_t doy = days_before_month[date->month - 1] + date->day_of_month;


	// если год високосный, корректируем число дней в году
	//
	// -------------------------------------------------------------------------------
	// if the year is a leap year, adjust the number of days in the year
	//
	if (date->month > 2)
	{
		if ((date->year % 4 == 0) && ((date->year % 100 != 0) || (date->year % 400 == 0)))
		{
			++doy;
		}
	}

	return doy;
}


static void _SunCalculator_Convert_Minutes_To_SunCalc_Time(const int16_t minutes_utc, const int8_t utc_offset, SunCalculator_SunTime_t *out)
{
	// добавляем часовой пояс (в минутах)
	//
	// -------------------------------------------------------------------------------
	// add a time zone (in minutes)
	//
	int32_t total = (int32_t)minutes_utc + (int32_t)utc_offset * 60L;


	// ограничение диапазона минут в диапазоне [0; 1440] (0 - 24 часа)
	//
	// -------------------------------------------------------------------------------
	// limiting the range of minutes within the range [0; 1440] (0–24 hours)
	//
	while (total < 0)
	{
		total += 1440;
	}
	if (total >= 1440)
	{
		total %= 1440;
	}
	
	

	out->hours = (uint8_t)(total / 60);
	out->minutes = (uint8_t)(total % 60);
}


// ===============================================================================




// ===============================================================================


SunCalculator_Result SUN_Calculate_Sunrise_Sunset
(
	const SunCalculator_Date_t     *date,
	const SunCalculator_Location_t *location,

	SunCalculator_SunTime_t *sunrise,
	SunCalculator_SunTime_t *sunset
)
{
	if ((date->day_of_month < 1) || (date->day_of_month > 31) || (date->month < 1) || (date->month > 12))
	{
		return SUNCALC_ERR_INVALID_INPUT_PARAMETERS;
	}
	
	if
	(
		(location->latitude < -90.0f)   ||
		(location->latitude > 90.0f)    ||
		(location->longitude < -180.0f) ||
		(location->longitude > 180.0f)
	)
	{
		return SUNCALC_ERR_INVALID_INPUT_PARAMETERS;
	}


	if (location->utc_offset < -12 || location->utc_offset > 14)
	{
		return SUNCALC_ERR_INVALID_INPUT_PARAMETERS;
	}



	uint16_t doy = _SunCalculator_Get_Day_Of_Year(date);


	// решение уравнения времени
	//
	// -------------------------------------------------------------------------------
	// solving the time equation
	//
	const float gamma = 2.0f * (float)SUNCALC_M_PI / 365.0f * ((float)doy - 1.0f);

	const float sin_g = sinf(gamma);
	const float cos_g = cosf(gamma);
	
	const float sin_2g = 2.0 * sin_g * cos_g;
	const float cos_2g = (cos_g * cos_g) - (sin_g * sin_g);

	const float eqtime = 229.18f * (0.000075f
	+ 0.001868f * cos_g
	- 0.032077f * sin_g
	- 0.014615f * cos_2g
	- 0.040849f * sin_2g);


	// ограничиваем диапазон минут в диапазоне [0; 1440] (0 - 24 часа)
	//
	// -------------------------------------------------------------------------------
	// limiting the range of minutes within the range [0; 1440] (0–24 hours)
	//
	const float sin_3g = (sin_2g * cos_g) + (cos_2g * sin_g);
	const float cos_3g = (cos_2g * cos_g) - (sin_2g * sin_g);

	const float decl = 0.006918f - 0.399912f * cos_g
	+ 0.070257f * sin_g
	- 0.006758f * cos_2g
	+ 0.000907f * sin_2g
	- 0.002697f * cos_3g
	+ 0.001480f * sin_3g;



	// вычисление косинуса часового угла
	//
	// -------------------------------------------------------------------------------
	// calculation of the cosine of the hour angle
	//
	const float lat_rad = location->latitude * SUNCALC_DEG_TO_RAD;
	const float cos_lat = cosf(lat_rad);
	const float tan_lat = tanf(lat_rad);
	const float cos_decl = cosf(decl);
	const float tan_decl = tanf(decl);

	const float cos_zenith = cosf(SUNCALC_ZENITH_DEG * SUNCALC_DEG_TO_RAD);
	
	if (fabsf(cos_lat) < 1E-6f)
	{
		return SUNCALC_ERR_POLAR_NIGHT;
	}
	
	const float cos_ha = (cos_zenith / (cos_lat * cos_decl)) - (tan_lat * tan_decl);
	
	

	// проверка на полярный день и полярную ночь
	//
	// -------------------------------------------------------------------------------
	// check for the polar day and polar night
	//
	if (cos_ha > 1.0f)
	{
		return SUNCALC_ERR_POLAR_NIGHT;
	}
	if (cos_ha < -1.0f)
	{
		return SUNCALC_ERR_POLAR_DAY;
	}

	const float ha_rad = acosf(cos_ha);
	const float ha_deg = ha_rad * SUNCALC_RAD_TO_DEG;



	// вычисление времени восхода и захода (в минутах)
	//
	// -------------------------------------------------------------------------------
	// calculation of sunrise and sunset times (in minutes)
	//
	const float sunrise_min_f = 720.0f - 4.0f * (location->longitude + ha_deg) - eqtime;
	const float sunset_min_f = 720.0f - 4.0f * (location->longitude - ha_deg) - eqtime;



	// округление до целых минут
	//
	// -------------------------------------------------------------------------------
	// rounding to whole minutes
	//
	const int16_t sunrise_min = (int16_t)(sunrise_min_f + 0.5f);
	const int16_t sunset_min = (int16_t)(sunset_min_f + 0.5f);




	// преобразование времени в SunCalc_Time_t с учётом часового пояса
	//
	// -------------------------------------------------------------------------------
	// converting time to SunCalc_Time_t, taking into account the time zone
	//
	_SunCalculator_Convert_Minutes_To_SunCalc_Time(sunrise_min, location->utc_offset, sunrise);
	_SunCalculator_Convert_Minutes_To_SunCalc_Time(sunset_min, location->utc_offset, sunset);




	return SUNCALC_OK;
}








