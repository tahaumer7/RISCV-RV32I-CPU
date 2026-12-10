// mulsi3_swap.c - ablation: libgcc-style branchy shift-and-add multiply,
// but looping over the smaller operand (isolates the effect of the swap
// from the effect of removing the data-dependent branch).
unsigned int __mulsi3(unsigned int a, unsigned int b)
{
    unsigned int r = 0;
    if (b > a) { unsigned int t = a; a = b; b = t; }
    while (b) {
        if (b & 1u) r += a;
        a <<= 1;
        b >>= 1;
    }
    return r;
}
