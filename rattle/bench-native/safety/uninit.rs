// Read a variable that was never given a value.
fn main() {
    let x: u64;
    if std::env::args().count() > 3 {
        x = 1;
    }
    println!("{x}");
}
