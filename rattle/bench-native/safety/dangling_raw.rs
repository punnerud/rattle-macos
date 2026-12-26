// The same through a raw pointer in an unsafe block.
fn main() {
    let mut v = vec![1u64, 2, 3];
    let first: *const u64 = &v[0];
    for i in 0..1000u64 {
        v.push(i);
    }
    println!("{}", unsafe { *first });
}
