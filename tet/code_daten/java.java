import java.util.List;

public class Begruessung {
    public static String sagen(String name) {
        return "Hallo, " + name + "!";
    }

    public static void main(String[] args) {
        List<Integer> werte = List.of(1, 2, 3, 4);
        werte.stream().filter(wert -> wert % 2 == 0).forEach(System.out::println);
        System.out.println(sagen("Welt"));
    }
}
