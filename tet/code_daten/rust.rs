fn begruessung(name: &str) -> String {
    format!("Hallo, {}!", name)
}

fn gerade_zahlen(werte: &[i32]) -> Vec<i32> {
    werte.iter().copied().filter(|wert| wert % 2 == 0).collect()
}

fn main() {
    let werte = vec![1, 2, 3, 4];
    println!("{}", begruessung("Welt"));
    println!("{:?}", gerade_zahlen(&werte));
}
