// Read past the end of a vector; the index depends on the run.
fn main() {
    let v = vec![1u64, 2, 3];
    let i = std::env::args().count() + 4;
    println!("{}", v[i]);
}
