// nqueens: recursive backtracking - data-dependent branches + recursion
#include "util.h"
static int __attribute__((noinline)) solve(int row, int n, unsigned cols, unsigned d1, unsigned d2)
{
    if (row == n) return 1;
    int count = 0;
    for (int c = 0; c < n; c++) {
        unsigned a = 1u << c, b = 1u << (row + c), e = 1u << (row - c + n);
        if ((cols & a) || (d1 & b) || (d2 & e)) continue;
        count += solve(row + 1, n, cols | a, d1 | b, d2 | e);
    }
    return count;
}
int main(void)
{
    setStats(1);
    int r = solve(0, 7, 0, 0, 0);
    setStats(0);
    printf("7-queens solutions = %d\n", r);
    return r == 40 ? 0 : 1;
}
