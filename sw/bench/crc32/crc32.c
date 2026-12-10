// crc32: bitwise CRC-32 over 2 KiB - tight loops with a 50/50 inner branch
#include "util.h"
static unsigned char buf[2048];
int main(void)
{
    unsigned x = 12345;
    for (int i = 0; i < (int)sizeof buf; i++) { x = x * 1103515245u + 12345u; buf[i] = x >> 16; }
    setStats(1);
    unsigned crc = 0xFFFFFFFFu;
    for (int i = 0; i < (int)sizeof buf; i++) {
        crc ^= buf[i];
        for (int k = 0; k < 8; k++)
            crc = (crc & 1) ? (crc >> 1) ^ 0xEDB88320u : crc >> 1;
    }
    crc = ~crc;
    setStats(0);
    // reference value computed on the host with the same generator
    printf("crc32 = %x\n", crc);
    return crc == 0xce040015u ? 0 : 1;
}
