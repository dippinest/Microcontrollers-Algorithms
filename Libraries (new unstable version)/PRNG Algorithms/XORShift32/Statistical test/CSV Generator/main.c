


#include <stdio.h>
#include <stdint.h>

#include "xorshift32.h"



// имя генерируемого файла
// -------------------------------------------------------------------------------
// name of the generated file
//
const char filename[] = "data.csv";


// количество генерируемых значений
// -------------------------------------------------------------------------------
// number of generated values
//
const size_t num_of_prng_values = 10000000;


// начальное значение генератора (seed)
// -------------------------------------------------------------------------------
// initial value of the generator (seed)
//
const uint32_t seed = 0x12345678;


// объект генератора
// -------------------------------------------------------------------------------
// generator object
//
XORShift32_t generator;


int main()
{
    FILE* fp = fopen(filename, "w");

    if (fp != NULL)
    {
        // инициализация ГПСЧ
        // -------------------------------------------------------------------------------
        // PRNG initialization
        //
        generator = XORShift32_Create_Object(seed);


        for (size_t i = 0; i < num_of_prng_values; ++i)
        {
            // генерация очередного значения ГПСЧ
            // -------------------------------------------------------------------------------
            // generation of the next value of the PRNG
            //
            uint32_t prng_value = XORShift32_Get_Value(&generator);


            if (i < (num_of_prng_values - 1))
            {
                fprintf(fp, "%d,", prng_value);
            }
            else
            {
                fprintf(fp, "%d", prng_value);
            }
        }

        fclose(fp);

        printf("File has been written!\n");
    }
    else
    {
        printf("File writing error!\n");

        return 1;
    }
}



