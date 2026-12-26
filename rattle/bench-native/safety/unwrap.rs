// Unwrap an empty Option.
fn main() {
    let v = vec![1u64, 2, 3];
    let n = std::env::args().count() as u64 + 9;
    let found = v.iter().copied().find(|&x| x == n);
    println!("{}", found.unwrap());
}
