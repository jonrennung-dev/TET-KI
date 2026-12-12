// Fortgeschrittenes Java: Generics, Streams, Optional, Records, CompletableFuture

import java.util.*;
import java.util.concurrent.*;
import java.util.function.*;
import java.util.stream.*;

// ── Record ───────────────────────────────────────────────────────────────────

public record Aufgabe(int id, String titel, boolean erledigt, int priorität) {
    public Aufgabe {
        Objects.requireNonNull(titel, "Titel darf nicht null sein");
        if (titel.isBlank()) throw new IllegalArgumentException("Titel darf nicht leer sein");
    }
    public Aufgabe erledigen() { return new Aufgabe(id, titel, true, priorität); }

    @Override public String toString() {
        return String.format("[%s] #%d – %s (P%d)", erledigt ? "✓" : "○", id, titel, priorität);
    }
}

// ── Generischer Repository ────────────────────────────────────────────────────

class Repository<T, ID> {
    private final Map<ID, T> daten = new LinkedHashMap<>();
    private final Function<T, ID> idExtraktor;

    Repository(Function<T, ID> idExtraktor) { this.idExtraktor = idExtraktor; }

    T speichern(T element) { daten.put(idExtraktor.apply(element), element); return element; }
    Optional<T> finden(ID id) { return Optional.ofNullable(daten.get(id)); }
    List<T> alle() { return List.copyOf(daten.values()); }
    boolean entfernen(ID id) { return daten.remove(id) != null; }
}

// ── AufgabenDienst ────────────────────────────────────────────────────────────

class AufgabenDienst {
    private final Repository<Aufgabe, Integer> repo = new Repository<>(Aufgabe::id);
    private final AtomicInteger zaehler = new AtomicInteger(1);

    Aufgabe hinzufuegen(String titel, int priorität) {
        return repo.speichern(new Aufgabe(zaehler.getAndIncrement(), titel, false, priorität));
    }

    Optional<Aufgabe> erledigen(int id) {
        return repo.finden(id).map(a -> repo.speichern(a.erledigen()));
    }

    // Streams & Collectors
    List<Aufgabe> offene() {
        return repo.alle().stream()
            .filter(a -> !a.erledigt())
            .sorted(Comparator.comparingInt(Aufgabe::priorität).reversed())
            .toList();
    }

    Map<Integer, List<Aufgabe>> nachPriorität() {
        return repo.alle().stream()
            .collect(Collectors.groupingBy(Aufgabe::priorität));
    }

    DoubleSummaryStatistics prioritätStatistik() {
        return repo.alle().stream()
            .mapToDouble(Aufgabe::priorität)
            .summaryStatistics();
    }

    // CompletableFuture
    CompletableFuture<List<Aufgabe>> ladeAlleAsync() {
        return CompletableFuture.supplyAsync(() -> {
            try { Thread.sleep(10); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
            return repo.alle();
        });
    }
}

// ── Mathematik – Sieb des Eratosthenes ───────────────────────────────────────

class Mathematik {
    static List<Integer> primzahlen(int bis) {
        boolean[] sieb = new boolean[bis + 1];
        Arrays.fill(sieb, true);
        sieb[0] = sieb[1] = false;
        for (int i = 2; (long)i * i <= bis; i++)
            if (sieb[i]) for (int j = i * i; j <= bis; j += i) sieb[j] = false;
        return IntStream.rangeClosed(2, bis).filter(i -> sieb[i]).boxed().toList();
    }

    static <T extends Comparable<T>> Optional<T> maximum(List<T> liste) {
        return liste.stream().max(Comparator.naturalOrder());
    }
}

// ── Hauptprogramm ─────────────────────────────────────────────────────────────

public class Main {
    public static void main(String[] args) throws Exception {
        var dienst = new AufgabenDienst();
        dienst.hinzufuegen("Dokumentation schreiben", 3);
        dienst.hinzufuegen("Tests ergänzen", 2);
        dienst.hinzufuegen("Code reviewen", 1);
        dienst.erledigen(1);

        System.out.println("=== Alle Aufgaben ===");
        dienst.offene().forEach(System.out::println);

        System.out.println("\n=== Nach Priorität ===");
        dienst.nachPriorität().forEach((p, liste) ->
            System.out.println("Priorität " + p + ": " + liste.size()));

        var stats = dienst.prioritätStatistik();
        System.out.printf("Priorität Ø %.1f, Min %d, Max %d%n",
            stats.getAverage(), (int)stats.getMin(), (int)stats.getMax());

        System.out.println("\nPrimzahlen bis 50: " + Mathematik.primzahlen(50));

        // Async laden
        dienst.ladeAlleAsync()
            .thenAccept(alle -> System.out.println("Async: " + alle.size() + " Aufgaben"))
            .get();
    }
}
