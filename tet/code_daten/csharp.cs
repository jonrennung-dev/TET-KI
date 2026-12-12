using System;
using System.Linq;

public record Benutzer(string Name, bool Aktiv);

public static class Programm {
    public static string Begruessung(string name) => $"Hallo, {name}!";

    public static void Main() {
        var werte = new[] { 1, 2, 3, 4 };
        var gerade = werte.Where(wert => wert % 2 == 0).ToArray();
        Console.WriteLine(Begruessung("Welt"));
    }
}
