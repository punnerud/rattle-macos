// Fill a vector with pseudo-random numbers and sort it with the library sort.
fn main() {
    let n = 5_000_000;
    let mut x = 0x2545f4914f6cdd1du64;
    let mut v: Vec<u64> = Vec::with_capacity(n);
    for _ in 0..n {
        x ^= x << 13;
        x ^= x >> 7;
        x ^= x << 17;
        v.push(x);
    }
    v.sort();
    let mut check = 0u64;
    for i in 0..n {
        check = check.wrapping_mul(31).wrapping_add(v[i]);
    }
    println!("{check}");
}
