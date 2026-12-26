// Divide by a zero that depends on the run.
fn main() {
    let d = std::env::args().count() as u64 - 1;
    println!("{}", 100 / d);
}
