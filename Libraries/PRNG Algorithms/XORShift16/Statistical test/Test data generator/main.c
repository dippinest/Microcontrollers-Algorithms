


#include <stdio.h>
#include <stdint.h>

#include "xorshift16.h"



// имя генерируемого файла
// -------------------------------------------------------------------------------
// name of the generated file
//
const char filename[] = "R:data.bin";


// количество генерируемых значений
// (максимальный период для 16-ти битного регистра - 65535 значений)
// -------------------------------------------------------------------------------
// number of generated values
// (maximum period for a 16‑bit register - 65535 значений)
//
const size_t num_of_prng_values = 60000;


// начальное значение генератора (seed)
// -------------------------------------------------------------------------------
// initial value of the generator (seed)
//
const uint16_t seed = 0x1234;


// объект генератора
// -------------------------------------------------------------------------------
// generator object
//
XORShift16_t generator;


int main()
{
    FILE* fp = fopen(filename, "wb");


    if (fp != NULL)
    {
        // инициализация ГПСЧ
        // -------------------------------------------------------------------------------
        // PRNG initialization
        //
        generator = XORShift16_Create_Object(seed);



        for (size_t i = 0; i < num_of_prng_values; ++i)
        {
            // генерация очередного значения ГПСЧ
            // -------------------------------------------------------------------------------
            // generation of the next value of the PRNG
            //
            uint16_t prng_value = XORShift16_Get_Value(&generator);


            fwrite(&prng_value, sizeof(uint16_t), 1, fp);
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

