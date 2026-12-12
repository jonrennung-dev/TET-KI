#include <iostream>
#include <vector>
#include <algorithm>

int main() {
    std::vector<int> werte{1, 2, 3, 4, 5};
    std::for_each(werte.begin(), werte.end(), [](int wert) {
        if (wert % 2 == 0) std::cout << wert << '\\n';
    });
    return 0;
}
