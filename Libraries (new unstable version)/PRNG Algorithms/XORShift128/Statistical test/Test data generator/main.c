


#include <stdio.h>
#include <stdint.h>

#include "xorshift128.h"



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


// начальные значения генератора (seed)
// -------------------------------------------------------------------------------
// initial values of the generator (seeds)
//
const uint32_t seed0 = 0x12345678;
const uint32_t seed1 = 0x90ABCDEF;
const uint32_t seed2 = 0xFEDCBA09;
const uint32_t seed3 = 0x87654321;


// объект генератора
// -------------------------------------------------------------------------------
// generator object
//
XORShift128_t generator;


int main()
{
    FILE* fp = fopen(filename, "wb");


    if (fp != NULL)
    {
        // инициализация ГПСЧ
        // -------------------------------------------------------------------------------
        // PRNG initialization
        //
        XORShift128_Initialize_Object(&generator, seed0, seed1, seed2, seed3);



        for (size_t i = 0; i < num_of_prng_values; ++i)
        {
            // генерация очередного значения ГПСЧ
            // -------------------------------------------------------------------------------
            // generation of the next value of the PRNG
            //
            uint32_t prng_value = XORShift128_Get_Value(&generator);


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

