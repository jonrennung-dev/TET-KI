// Fortgeschrittenes C#: Generics, LINQ, async/await, Records, Pattern Matching

using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;

// ── Records ───────────────────────────────────────────────────────────────────

public record Aufgabe(int Id, string Titel, bool Erledigt = false, int Priorität = 1)
{
    public Aufgabe Erledigen() => this with { Erledigt = true };
    public override string ToString() =>
        $"[{(Erledigt ? "✓" : "○")}] #{Id} – {Titel} (P{Priorität})";
}

// ── Generischer Repository ────────────────────────────────────────────────────

public interface IRepository<T, TId>
{
    T Hinzufuegen(T element);
    T? Finden(TId id);
    IEnumerable<T> Alle();
    bool Entfernen(TId id);
}

public class AufgabenRepository : IRepository<Aufgabe, int>
{
    private readonly Dictionary<int, Aufgabe> _daten = new();
    private int _naechsteId = 1;

    public Aufgabe Hinzufuegen(Aufgabe vorlage)
    {
        if (string.IsNullOrWhiteSpace(vorlage.Titel))
            throw new ArgumentException("Titel darf nicht leer sein.");
        var aufgabe = vorlage with { Id = _naechsteId++ };
        _daten[aufgabe.Id] = aufgabe;
        return aufgabe;
    }

    public Aufgabe? Finden(int id) => _daten.GetValueOrDefault(id);

    public IEnumerable<Aufgabe> Alle() =>
        _daten.Values.OrderByDescending(a => a.Priorität).ThenBy(a => a.Id);

    public bool Entfernen(int id) => _daten.Remove(id);

    public Aufgabe? Erledigen(int id)
    {
        if (!_daten.TryGetValue(id, out var aufgabe)) return null;
        var erledigt = aufgabe.Erledigen();
        _daten[id] = erledigt;
        return erledigt;
    }
}

// ── LINQ & Pattern Matching ───────────────────────────────────────────────────

public static class AufgabenErweiterungen
{
    public static IEnumerable<Aufgabe> NachPriorität(this IEnumerable<Aufgabe> liste, int min) =>
        liste.Where(a => a.Priorität >= min);

    public static string ZusammenFassen(this Aufgabe aufgabe) => aufgabe switch
    {
        { Erledigt: true }              => $"Erledigt: {aufgabe.Titel}",
        { Priorität: >= 3 }             => $"DRINGEND: {aufgabe.Titel}",
        { Priorität: 2 }                => $"Wichtig: {aufgabe.Titel}",
        _                               => $"Offen: {aufgabe.Titel}",
    };
}

// ── Async/Await ───────────────────────────────────────────────────────────────

public class AufgabenDienst
{
    private readonly AufgabenRepository _repo;

    public AufgabenDienst(AufgabenRepository repo) => _repo = repo;

    public async Task<IEnumerable<Aufgabe>> LadeAlleAsync(CancellationToken ct = default)
    {
        await Task.Delay(10, ct); // simulierter Netzwerk-/DB-Aufruf
        return _repo.Alle();
    }

    public async Task<string> AlsJsonAsync(CancellationToken ct = default)
    {
        var alle = await LadeAlleAsync(ct);
        return JsonSerializer.Serialize(alle,
            new JsonSerializerOptions { WriteIndented = true });
    }
}

// ── Statistik via LINQ ────────────────────────────────────────────────────────

public static class Statistik
{
    public static void Ausgeben(IEnumerable<Aufgabe> aufgaben)
    {
        var liste = aufgaben.ToList();
        int gesamt   = liste.Count;
        int erledigt = liste.Count(a => a.Erledigt);
        double quote = gesamt > 0 ? (double)erledigt / gesamt * 100 : 0;
        var gruppiert = liste.GroupBy(a => a.Priorität)
                             .OrderByDescending(g => g.Key);

        Console.WriteLine($"Gesamt: {gesamt} | Erledigt: {erledigt} | Quote: {quote:F1}%");
        foreach (var gruppe in gruppiert)
            Console.WriteLine($"  Priorität {gruppe.Key}: {gruppe.Count()} Aufgabe(n)");
    }
}

// ── main ─────────────────────────────────────────────────────────────────────

class Programm
{
    static async Task Main()
    {
        var repo    = new AufgabenRepository();
        var dienst  = new AufgabenDienst(repo);

        repo.Hinzufuegen(new Aufgabe(0, "Dokumentation", Priorität: 3));
        repo.Hinzufuegen(new Aufgabe(0, "Tests schreiben", Priorität: 2));
        repo.Hinzufuegen(new Aufgabe(0, "Refactoring",    Priorität: 1));
        repo.Erledigen(1);

        foreach (var a in repo.Alle())
            Console.WriteLine($"{a}  → {a.ZusammenFassen()}");

        Console.WriteLine();
        Statistik.Ausgeben(repo.Alle());

        Console.WriteLine();
        Console.WriteLine(await dienst.AlsJsonAsync());
    }
}
