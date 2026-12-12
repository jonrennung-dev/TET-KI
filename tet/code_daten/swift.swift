import Foundation

struct Benutzer {
    let name: String
    var aktiv: Bool
}

func begruessung(_ name: String) -> String {
    return "Hallo, \(name)!"
}

let werte = [1, 2, 3, 4]
let gerade = werte.filter { $0 % 2 == 0 }
print(begruessung("Welt"))
