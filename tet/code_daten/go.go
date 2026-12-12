package main

import "fmt"

func begruessung(name string) string {
	return "Hallo, " + name + "!"
}

func geradeZahlen(werte []int) []int {
	var ergebnis []int
	for _, wert := range werte {
		if wert%2 == 0 { ergebnis = append(ergebnis, wert) }
	}
	return ergebnis
}

func main() { fmt.Println(begruessung("Welt")) }
