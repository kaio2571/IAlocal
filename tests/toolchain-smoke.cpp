#include <cstddef>
#include <string_view>

int main() {
    constexpr std::string_view name{"IAlocal toolchain"};
    return name.empty() || sizeof(std::size_t) == 0 ? 1 : 0;
}
