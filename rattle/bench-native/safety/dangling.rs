// Keep a reference to an element while the vector grows.
fn main() {
    let mut v = vec![1u64, 2, 3];
    let first = &v[0];
    for i in 0..1000u64 {
        v.push(i);
    }
    println!("{first}");
}
