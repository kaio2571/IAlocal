#include <stddef.h>

int main(void) {
    const size_t value = sizeof(void *);
    return value > 0 ? 0 : 1;
}
