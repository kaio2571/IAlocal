#include <cstddef>
#include <string_view>

constexpr std::string_view toolchain_name{"IAlocal C++17"};
static_assert(sizeof(std::size_t) >= 1, "size_t must be available");

int main() {
    return toolchain_name.size() > 0 ? 0 : 1;
}
