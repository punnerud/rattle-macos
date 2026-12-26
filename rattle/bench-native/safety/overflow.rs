// Add past the largest u64.
fn main() {
    let a = u64::MAX;
    let b = std::env::args().count() as u64;
    println!("{}", a + b);
}
