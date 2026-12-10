// bsearch: binary searches for pseudo-random keys - hard-to-predict branches
#include "util.h"
#define N 1024
static int arr[N];
int main(void)
{
    for (int i = 0; i < N; i++) arr[i] = 3 * i + 1;
    unsigned x = 987654321u; int found = 0;
    setStats(1);
    for (int q = 0; q < 1500; q++) {
        x ^= x << 13; x ^= x >> 17; x ^= x << 5;
        int key = x % (3 * N);
        int lo = 0, hi = N - 1;
        while (lo <= hi) {
            int mid = (lo + hi) >> 1;
            if (arr[mid] == key) { found++; break; }
            if (arr[mid] < key) lo = mid + 1; else hi = mid - 1;
        }
    }
    setStats(0);
    printf("found = %d\n", found);
    return found == 478 ? 0 : 1;
}
