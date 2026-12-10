// fib: naive recursive Fibonacci - call/return heavy (stresses the RAS)
#include "util.h"
static int __attribute__((noinline)) fib(int n) { return n < 2 ? n : fib(n - 1) + fib(n - 2); }
int main(void)
{
    setStats(1);
    int r = fib(20);
    setStats(0);
    printf("fib(20) = %d\n", r);
    return r == 6765 ? 0 : 1;
}
