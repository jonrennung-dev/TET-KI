import java.util.Optional;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;

record Aufgabe(String id, String titel, boolean erledigt) {}

final class AufgabeRepository {
    private final ConcurrentHashMap<String, Aufgabe> aufgaben = new ConcurrentHashMap<>();

    CompletableFuture<Aufgabe> speichern(Aufgabe aufgabe) {
        aufgaben.put(aufgabe.id(), aufgabe);
        return CompletableFuture.completedFuture(aufgabe);
    }

    Optional<Aufgabe> finden(String id) {
        return Optional.ofNullable(aufgaben.get(id));
    }

    CompletableFuture<Boolean> loeschen(String id) {
        return CompletableFuture.completedFuture(aufgaben.remove(id) != null);
    }
}
