// Sieve of Eratosthenes: integer loops over a bounds-checked array.
fn sieve(limit: usize) -> (u64, u64) {
    let mut composite = vec![false; limit];
    let mut count = 0u64;
    let mut sum = 0u64;
    let mut i = 2;
    while i < limit {
        if !composite[i] {
            count += 1;
            sum += i as u64;
            let mut j = i * i;
            while j < limit {
                composite[j] = true;
                j += i;
            }
        }
        i += 1;
    }
    (count, sum)
}

fn main() {
    let mut check = 0u64;
    let mut round = 0;
    while round < 8 {
        let (count, sum) = sieve(4_000_000 + round);
        check = check.wrapping_mul(31).wrapping_add(count).wrapping_mul(31).wrapping_add(sum);
        round += 1;
    }
    println!("{check}");
}
