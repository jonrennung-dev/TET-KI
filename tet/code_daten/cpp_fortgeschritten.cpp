// Fortgeschrittenes C++: Templates, Smart Pointer, RAII, STL-Algorithmen

#include <algorithm>
#include <cmath>
#include <functional>
#include <iostream>
#include <map>
#include <memory>
#include <numeric>
#include <optional>
#include <ranges>
#include <stdexcept>
#include <string>
#include <variant>
#include <vector>

// ── Generics via Templates ────────────────────────────────────────────────────

template<typename T>
class Stapel {
    std::vector<T> daten;
public:
    void ablegen(T wert) { daten.push_back(std::move(wert)); }
    std::optional<T> aufnehmen() {
        if (daten.empty()) return std::nullopt;
        T top = std::move(daten.back());
        daten.pop_back();
        return top;
    }
    [[nodiscard]] bool leer() const noexcept { return daten.empty(); }
    [[nodiscard]] std::size_t groesse() const noexcept { return daten.size(); }
};

// ── RAII-Ressourcenverwaltung ─────────────────────────────────────────────────

class Datei {
    std::string pfad;
    bool offen = false;
public:
    explicit Datei(std::string p) : pfad(std::move(p)), offen(true) {
        std::cout << "Datei geöffnet: " << pfad << '\n';
    }
    ~Datei() {
        if (offen) {
            std::cout << "Datei geschlossen: " << pfad << '\n';
            offen = false;
        }
    }
    Datei(const Datei&) = delete;
    Datei& operator=(const Datei&) = delete;
    Datei(Datei&& other) noexcept : pfad(std::move(other.pfad)), offen(other.offen) {
        other.offen = false;
    }
    [[nodiscard]] bool ist_offen() const noexcept { return offen; }
};

// ── Polymorphismus und Smart Pointer ─────────────────────────────────────────

struct Form {
    virtual ~Form() = default;
    [[nodiscard]] virtual double flaeche() const = 0;
    [[nodiscard]] virtual std::string name() const = 0;
    void ausgeben() const {
        std::cout << name() << ": Fläche = " << flaeche() << '\n';
    }
};

struct Kreis : Form {
    double radius;
    explicit Kreis(double r) : radius(r) {}
    [[nodiscard]] double flaeche() const override { return M_PI * radius * radius; }
    [[nodiscard]] std::string name() const override { return "Kreis(r=" + std::to_string(radius) + ")"; }
};

struct Rechteck : Form {
    double breite, hoehe;
    Rechteck(double b, double h) : breite(b), hoehe(h) {}
    [[nodiscard]] double flaeche() const override { return breite * hoehe; }
    [[nodiscard]] std::string name() const override {
        return "Rechteck(" + std::to_string(breite) + "×" + std::to_string(hoehe) + ")";
    }
};

// ── std::variant ─────────────────────────────────────────────────────────────

using Ergebnis = std::variant<double, std::string>;

Ergebnis dividiere(double zaehler, double nenner) {
    if (nenner == 0.0) return std::string{"Division durch null"};
    return zaehler / nenner;
}

// ── Algorithmen & Ranges ─────────────────────────────────────────────────────

std::vector<int> primzahlen(int bis) {
    std::vector<bool> sieb(static_cast<std::size_t>(bis + 1), true);
    sieb[0] = sieb[1] = false;
    for (int i = 2; i * i <= bis; ++i)
        if (sieb[static_cast<std::size_t>(i)])
            for (int j = i * i; j <= bis; j += i)
                sieb[static_cast<std::size_t>(j)] = false;
    std::vector<int> ps;
    for (int i = 2; i <= bis; ++i)
        if (sieb[static_cast<std::size_t>(i)]) ps.push_back(i);
    return ps;
}

// ── main ─────────────────────────────────────────────────────────────────────

int main() {
    // Stapel
    Stapel<int> stapel;
    for (int i : {10, 20, 30}) stapel.ablegen(i);
    while (!stapel.leer())
        if (auto wert = stapel.aufnehmen()) std::cout << "Pop: " << *wert << '\n';

    // RAII
    { Datei f{"daten.txt"}; }  // automatisch geschlossen

    // Smart Pointer & Polymorphismus
    std::vector<std::unique_ptr<Form>> formen;
    formen.push_back(std::make_unique<Kreis>(5.0));
    formen.push_back(std::make_unique<Rechteck>(4.0, 6.0));
    for (const auto& form : formen) form->ausgeben();

    // Gesamtfläche mit accumulate
    double gesamt = std::accumulate(formen.begin(), formen.end(), 0.0,
        [](double sum, const auto& f) { return sum + f->flaeche(); });
    std::cout << "Gesamtfläche: " << gesamt << '\n';

    // Variant
    auto res = dividiere(10.0, 3.0);
    std::visit([](auto&& v){ std::cout << "Ergebnis: " << v << '\n'; }, res);

    // Primzahlen
    auto ps = primzahlen(50);
    std::cout << "Primzahlen bis 50: ";
    for (int p : ps) std::cout << p << ' ';
    std::cout << '\n';

    // Ranges (C++20)
    auto gerade = ps | std::views::filter([](int x){ return x % 2 == 0; });
    std::cout << "Gerade Primzahl: ";
    for (int p : gerade) std::cout << p << ' ';
    std::cout << '\n';

    return 0;
}
