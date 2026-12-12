use std::collections::HashMap;

#[derive(Debug, Clone)]
struct Artikel {
    id: u32,
    name: String,
    preis: f64,
}

impl Artikel {
    fn neuer(id: u32, name: impl Into<String>, preis: f64) -> Result<Self, String> {
        if preis < 0.0 {
            return Err("Preis darf nicht negativ sein".into());
        }
        Ok(Self { id, name: name.into(), preis })
    }
}

fn gruppiere(artikel: &[Artikel]) -> HashMap<u32, Vec<&Artikel>> {
    artikel.iter().fold(HashMap::new(), |mut gruppen, wert| {
        gruppen.entry(wert.id).or_default().push(wert);
        gruppen
    })
}

fn durchschnitt(artikel: &[Artikel]) -> Option<f64> {
    if artikel.is_empty() {
        None
    } else {
        Some(artikel.iter().map(|wert| wert.preis).sum::<f64>() / artikel.len() as f64)
    }
}

fn main() {
    let artikel = vec![Artikel::neuer(1, "Tastatur", 49.99).unwrap()];
    println!("{artikel:?} Durchschnitt: {:?}", durchschnitt(&artikel));
}
