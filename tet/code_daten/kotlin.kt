data class Benutzer(val name: String, val aktiv: Boolean)

fun begruessung(name: String): String = "Hallo, $name!"

fun main() {
    val werte = listOf(1, 2, 3, 4)
    val gerade = werte.filter { it % 2 == 0 }
    println(begruessung("Welt"))
    println(gerade)
}
