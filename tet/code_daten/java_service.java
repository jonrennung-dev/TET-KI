import java.util.List;
import java.util.Map;
import java.util.function.Function;
import java.util.stream.Collectors;

public final class JavaService {
    public record Produkt(String name, double preis, String kategorie) {}

    public static Map<String, List<Produkt>> gruppiere(List<Produkt> produkte) {
        return produkte.stream().collect(Collectors.groupingBy(Produkt::kategorie));
    }

    public static List<Produkt> teureProdukte(List<Produkt> produkte, double grenze) {
        return produkte.stream()
                .filter(produkt -> produkt.preis() >= grenze)
                .sorted((links, rechts) -> Double.compare(rechts.preis(), links.preis()))
                .toList();
    }

    public static <T, R> List<R> abbilden(List<T> werte, Function<T, R> funktion) {
        return werte.stream().map(funktion).toList();
    }

    private JavaService() {}
}
