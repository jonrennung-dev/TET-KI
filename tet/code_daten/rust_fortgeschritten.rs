use std::collections::HashMap;
use std::fmt;
use std::sync::{Arc, Mutex};

// ── Fehler-Typ ───────────────────────────────────────────────────────────────

#[derive(Debug)]
pub enum Fehler {
    NichtGefunden(u32),
    UngültigerWert(String),
}

impl fmt::Display for Fehler {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Fehler::NichtGefunden(id) => write!(f, "Aufgabe {} nicht gefunden", id),
            Fehler::UngültigerWert(m) => write!(f, "Ungültiger Wert: {}", m),
        }
    }
}

impl std::error::Error for Fehler {}

// ── Modell ───────────────────────────────────────────────────────────────────

#[derive(Debug, Clone)]
pub struct Aufgabe {
    pub id: u32,
    pub titel: String,
    pub erledigt: bool,
    pub priorität: u8,
}

impl Aufgabe {
    pub fn neu(id: u32, titel: impl Into<String>, priorität: u8) -> Result<Self, Fehler> {
        let titel = titel.into();
        if titel.trim().is_empty() {
            return Err(Fehler::UngültigerWert("Titel darf nicht leer sein".into()));
        }
        Ok(Self { id, titel, erledigt: false, priorität })
    }

    pub fn erledigen(&mut self) {
        self.erledigt = true;
    }
}

impl fmt::Display for Aufgabe {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        let status = if self.erledigt { "✓" } else { "○" };
        write!(f, "[{}] #{} – {} (P{})", status, self.id, self.titel, self.priorität)
    }
}

// ── Speicher ─────────────────────────────────────────────────────────────────

#[derive(Default)]
pub struct Speicher {
    daten: HashMap<u32, Aufgabe>,
    naechste_id: u32,
}

impl Speicher {
    pub fn new() -> Self {
        Self { naechste_id: 1, ..Default::default() }
    }

    pub fn hinzufuegen(&mut self, titel: &str, priorität: u8) -> Result<&Aufgabe, Fehler> {
        let id = self.naechste_id;
        let aufgabe = Aufgabe::neu(id, titel, priorität)?;
        self.daten.insert(id, aufgabe);
        self.naechste_id += 1;
        Ok(self.daten.get(&id).unwrap())
    }

    pub fn finden(&self, id: u32) -> Result<&Aufgabe, Fehler> {
        self.daten.get(&id).ok_or(Fehler::NichtGefunden(id))
    }

    pub fn erledigen(&mut self, id: u32) -> Result<&Aufgabe, Fehler> {
        let aufgabe = self.daten.get_mut(&id).ok_or(Fehler::NichtGefunden(id))?;
        aufgabe.erledigen();
        Ok(self.daten.get(&id).unwrap())
    }

    pub fn alle_sortiert(&self) -> Vec<&Aufgabe> {
        let mut liste: Vec<&Aufgabe> = self.daten.values().collect();
        liste.sort_by(|a, b| b.priorität.cmp(&a.priorität).then(a.id.cmp(&b.id)));
        liste
    }

    pub fn offene(&self) -> Vec<&Aufgabe> {
        self.alle_sortiert().into_iter().filter(|a| !a.erledigt).collect()
    }
}

// ── Traits & Generics ────────────────────────────────────────────────────────

pub trait Zusammenfassung {
    fn zusammenfassen(&self) -> String;
    fn vorschau(&self) -> String {
        format!("{}...", &self.zusammenfassen()[..self.zusammenfassen().len().min(50)])
    }
}

impl Zusammenfassung for Aufgabe {
    fn zusammenfassen(&self) -> String {
        format!("{} (Priorität {})", self.titel, self.priorität)
    }
}

pub fn filtere<T, F>(liste: &[T], bedingung: F) -> Vec<&T>
where
    F: Fn(&T) -> bool,
{
    liste.iter().filter(|x| bedingung(x)).collect()
}

// ── Thread-sichere Nutzung ───────────────────────────────────────────────────

pub type GemeinsamerSpeicher = Arc<Mutex<Speicher>>;

pub fn erstelle_gemeinsamen_speicher() -> GemeinsamerSpeicher {
    Arc::new(Mutex::new(Speicher::new()))
}

// ── Iterator-Erweiterung ─────────────────────────────────────────────────────

fn primzahlen_bis(grenze: u32) -> Vec<u32> {
    let mut sieb = vec![true; (grenze + 1) as usize];
    sieb[0] = false;
    if grenze > 0 { sieb[1] = false; }
    let mut i = 2u32;
    while i * i <= grenze {
        if sieb[i as usize] {
            let mut j = i * i;
            while j <= grenze {
                sieb[j as usize] = false;
                j += i;
            }
        }
        i += 1;
    }
    sieb.iter().enumerate()
        .filter_map(|(idx, &prim)| if prim { Some(idx as u32) } else { None })
        .collect()
}

// ── main ─────────────────────────────────────────────────────────────────────

fn main() {
    let mut speicher = Speicher::new();

    speicher.hinzufuegen("Dokumentation schreiben", 3).unwrap();
    speicher.hinzufuegen("Tests ergänzen", 2).unwrap();
    speicher.hinzufuegen("Code reviewen", 1).unwrap();
    speicher.erledigen(1).unwrap();

    println!("=== Alle Aufgaben ===");
    for aufgabe in speicher.alle_sortiert() {
        println!("  {} | Vorschau: {}", aufgabe, aufgabe.vorschau());
    }

    println!("\n=== Offene Aufgaben ===");
    for aufgabe in speicher.offene() {
        println!("  {}", aufgabe);
    }

    let primzahlen = primzahlen_bis(50);
    println!("\nPrimzahlen bis 50: {:?}", primzahlen);

    // Thread-sicherer Zugriff demonstrieren
    let gemeinsam = erstelle_gemeinsamen_speicher();
    let klon = Arc::clone(&gemeinsam);
    let handle = std::thread::spawn(move || {
        let mut s = klon.lock().unwrap();
        s.hinzufuegen("Hintergrundaufgabe", 1).unwrap();
    });
    handle.join().unwrap();
    println!("\nNach Thread: {} Aufgaben", gemeinsam.lock().unwrap().daten.len());
}
