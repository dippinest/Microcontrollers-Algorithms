


#include "suncalculator.h"

#include <stdio.h>




int main(void)
{
	// объекты времени солнечного восхода и заката
	// 
	// -------------------------------------------------------------------------------
	// objects related to the time of sunrise and sunset
	//
	SunCalculator_SunTime_t sunrise_time;
	SunCalculator_SunTime_t sunset_time;


	// объект даты, для которой расчитывается время восхода и захода Солнца
	// 
	// -------------------------------------------------------------------------------
	// date object for which the sunrise and sunset times are calculated
	//
	SunCalculator_Date_t date;


	// объект локации места, для которого расчитывается время восхода и захода Солнца
	// 
	// -------------------------------------------------------------------------------
	// location object for which the sunrise and sunset times are calculated
	//
	SunCalculator_Location_t location;




	// инициализация объекта даты
	// 
	// -------------------------------------------------------------------------------
	// initialization of the date object
	//
	date.day_of_month =   27;
	date.month        =   12;
	date.year         = 2026;




	// инициализация объекта локации.
	// 
	// в качестве примера для расчёта используется моя локация (Россия, Тамбов):
	// 
	// 52°43' северной широты   (52.7213 в десятичном виде)
	// 41°26' восточной долготы (41.4528 в десятичном виде)
	// UTC Offset: UTC+3
	// 
	// -------------------------------------------------------------------------------
	// initialization of the location object
	//
	// as an example for calculation, my location (Russia, Tambov) is used:
	//
	// 52°43' N latitude (52.7213 in decimal)
	// 41°26' E longitude (41.4528 in decimal)
	// UTC offset: UTC+3
	//
	location.latitude   = 52.7213f;
	location.longitude  = 41.4528f;
	location.utc_offset = 3;




	// вычисление времени восхода и заката Солнца
	// 
	// -------------------------------------------------------------------------------
	// calculation of the time of sunrise and sunset
	//
	SunCalculator_Result result = SUN_Calculate_Sunrise_Sunset
	(
		&date,
		&location,

		&sunrise_time,
		&sunset_time
	);




	// вывод входных параметров и полученных данных
	// 
	// -------------------------------------------------------------------------------
	// output of input parameters and received data
	//
	printf("\n\n");

	printf("\tDay of month: %d, Month: %d, Year: %d\n\n", date.day_of_month, date.month, date.year);

	printf("\tLatitude: %f, Longitude: %f, UTC Offset: %+d\n\n", location.latitude, location.longitude, location.utc_offset);

	printf("\n\n");



    switch (result)
    {
		case SUNCALC_OK:
        
		printf("\tSunrice Time: %.2d:%.2d; ", sunrise_time.hours, sunrise_time.minutes);
		printf("\tSunset Time: %.2d:%.2d",    sunset_time.hours, sunset_time.minutes);

        break;


		case SUNCALC_ERR_POLAR_DAY:

		printf("\tIt's a polar day in this location, and the sun doesn't set below the horizon)!");

        break;


		case SUNCALC_ERR_POLAR_NIGHT:
        
		printf("\tIt's a polar night in this location, and the sun doesn't rise above the horizon)!");

        break;


		case SUNCALC_ERR_INVALID_INPUT_PARAMETERS:
		default:

		printf("\tInput parameters is invalid!");

        break;
    }



	printf("\n\n");


    return 0;
}






