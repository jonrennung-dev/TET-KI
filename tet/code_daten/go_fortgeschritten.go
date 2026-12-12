package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"math"
	"net/http"
	"sort"
	"strconv"
	"sync"
	"time"
)

// ── Modell ───────────────────────────────────────────────────────────────────

type Aufgabe struct {
	ID        int       `json:"id"`
	Titel     string    `json:"titel"`
	Erledigt  bool      `json:"erledigt"`
	Erstellt  time.Time `json:"erstellt"`
	Priorität int       `json:"prioritaet"`
}

// ── Fehler ───────────────────────────────────────────────────────────────────

var ErrNichtGefunden = errors.New("aufgabe nicht gefunden")
var ErrUngültig = errors.New("ungültige eingabe")

// ── Generics: filtere ────────────────────────────────────────────────────────

func Filtere[T any](liste []T, test func(T) bool) []T {
	ergebnis := make([]T, 0)
	for _, element := range liste {
		if test(element) {
			ergebnis = append(ergebnis, element)
		}
	}
	return ergebnis
}

func Transformiere[T, U any](liste []T, fn func(T) U) []U {
	ergebnis := make([]U, len(liste))
	for i, element := range liste {
		ergebnis[i] = fn(element)
	}
	return ergebnis
}

// ── Speicher ─────────────────────────────────────────────────────────────────

type Speicher struct {
	mu      sync.RWMutex
	daten   map[int]Aufgabe
	naechst int
}

func NeuerSpeicher() *Speicher {
	return &Speicher{daten: make(map[int]Aufgabe), naechst: 1}
}

func (s *Speicher) Hinzufuegen(titel string, priorität int) (Aufgabe, error) {
	if titel == "" {
		return Aufgabe{}, fmt.Errorf("%w: titel darf nicht leer sein", ErrUngültig)
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	a := Aufgabe{
		ID:        s.naechst,
		Titel:     titel,
		Erstellt:  time.Now(),
		Priorität: priorität,
	}
	s.daten[s.naechst] = a
	s.naechst++
	return a, nil
}

func (s *Speicher) Alle() []Aufgabe {
	s.mu.RLock()
	defer s.mu.RUnlock()
	liste := make([]Aufgabe, 0, len(s.daten))
	for _, a := range s.daten {
		liste = append(liste, a)
	}
	sort.Slice(liste, func(i, j int) bool { return liste[i].ID < liste[j].ID })
	return liste
}

func (s *Speicher) Finden(id int) (Aufgabe, error) {
	s.mu.RLock()
	defer s.mu.RUnlock()
	a, ok := s.daten[id]
	if !ok {
		return Aufgabe{}, ErrNichtGefunden
	}
	return a, nil
}

func (s *Speicher) Erledigen(id int) (Aufgabe, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	a, ok := s.daten[id]
	if !ok {
		return Aufgabe{}, ErrNichtGefunden
	}
	a.Erledigt = true
	s.daten[id] = a
	return a, nil
}

// ── HTTP-Handler ──────────────────────────────────────────────────────────────

type Handler struct {
	speicher *Speicher
}

func (h *Handler) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	switch {
	case r.Method == http.MethodGet && r.URL.Path == "/aufgaben":
		h.alleAufgaben(w, r)
	case r.Method == http.MethodPost && r.URL.Path == "/aufgaben":
		h.hinzufuegen(w, r)
	default:
		http.NotFound(w, r)
	}
}

func (h *Handler) alleAufgaben(w http.ResponseWriter, _ *http.Request) {
	json.NewEncoder(w).Encode(h.speicher.Alle())
}

func (h *Handler) hinzufuegen(w http.ResponseWriter, r *http.Request) {
	var eingabe struct {
		Titel     string `json:"titel"`
		Priorität int    `json:"prioritaet"`
	}
	if err := json.NewDecoder(r.Body).Decode(&eingabe); err != nil {
		http.Error(w, err.Error(), http.StatusBadRequest)
		return
	}
	a, err := h.speicher.Hinzufuegen(eingabe.Titel, eingabe.Priorität)
	if err != nil {
		http.Error(w, err.Error(), http.StatusUnprocessableEntity)
		return
	}
	w.WriteHeader(http.StatusCreated)
	json.NewEncoder(w).Encode(a)
}

// ── Goroutine-Pipeline ───────────────────────────────────────────────────────

func zahlenpipeline(ctx context.Context, von, bis int) <-chan int {
	out := make(chan int)
	go func() {
		defer close(out)
		for i := von; i <= bis; i++ {
			select {
			case <-ctx.Done():
				return
			case out <- i:
			}
		}
	}()
	return out
}

func quadrate(ctx context.Context, in <-chan int) <-chan int {
	out := make(chan int)
	go func() {
		defer close(out)
		for v := range in {
			select {
			case <-ctx.Done():
				return
			case out <- v * v:
			}
		}
	}()
	return out
}

// ── Mathematik ───────────────────────────────────────────────────────────────

func primzahlen(bis int) []int {
	sieb := make([]bool, bis+1)
	for i := 2; i <= bis; i++ {
		sieb[i] = true
	}
	for i := 2; i <= int(math.Sqrt(float64(bis))); i++ {
		if sieb[i] {
			for j := i * i; j <= bis; j += i {
				sieb[j] = false
			}
		}
	}
	ergebnis := []int{}
	for i, prim := range sieb {
		if prim {
			ergebnis = append(ergebnis, i)
		}
	}
	return ergebnis
}

// ── main ─────────────────────────────────────────────────────────────────────

func main() {
	speicher := NeuerSpeicher()
	speicher.Hinzufuegen("Dokumentation schreiben", 1)
	speicher.Hinzufuegen("Tests ergänzen", 2)

	// Goroutine-Pipeline demonstrieren
	ctx, abbrechen := context.WithTimeout(context.Background(), 2*time.Second)
	defer abbrechen()
	zahlen := zahlenpipeline(ctx, 1, 10)
	quadrateKanal := quadrate(ctx, zahlen)
	fmt.Print("Quadrate: ")
	for q := range quadrateKanal {
		fmt.Print(strconv.Itoa(q) + " ")
	}
	fmt.Println()

	fmt.Println("Primzahlen bis 50:", primzahlen(50))

	handler := &Handler{speicher: speicher}
	server := &http.Server{
		Addr:         ":8080",
		Handler:      handler,
		ReadTimeout:  5 * time.Second,
		WriteTimeout: 10 * time.Second,
	}
	log.Println("Server läuft auf :8080")
	if err := server.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
		log.Fatal(err)
	}
}
