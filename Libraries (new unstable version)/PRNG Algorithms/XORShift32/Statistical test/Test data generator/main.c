


#include <stdio.h>
#include <stdint.h>

#include "xorshift32.h"



// имя генерируемого файла
// -------------------------------------------------------------------------------
// name of the generated file
//
const char filename[] = "R:data.bin";


// количество генерируемых значений (1 миллиард значений)
// -------------------------------------------------------------------------------
// number of generated values (1 billion values)
//
const size_t num_of_prng_values = 1000000000;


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
    FILE* fp = fopen(filename, "wb");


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


            fwrite(&prng_value, sizeof(uint32_t), 1, fp);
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


