// A linear-probing hash table written in the program, so that all languages hash alike.
const SIZE: usize = 1 << 22;
const MULT: u64 = 0x9e3779b97f4a7c15;

fn slot(key: u64) -> usize {
    (key.wrapping_mul(MULT) >> 42) as usize
}

fn insert(keys: &mut [u64], values: &mut [u64], key: u64, value: u64) {
    let mut s = slot(key);
    while keys[s] != 0 && keys[s] != key {
        s = (s + 1) & (SIZE - 1);
    }
    keys[s] = key;
    values[s] = value;
}

fn lookup(keys: &[u64], values: &[u64], key: u64) -> u64 {
    let mut s = slot(key);
    while keys[s] != 0 {
        if keys[s] == key {
            return values[s];
        }
        s = (s + 1) & (SIZE - 1);
    }
    1
}

fn main() {
    let n = 2_000_000u64;
    let mut keys = vec![0u64; SIZE];
    let mut values = vec![0u64; SIZE];
    let mut check = 0u64;
    let mut round = 0;
    while round < 3 {
        let mut i = 1;
        while i <= n {
            insert(&mut keys, &mut values, i * 3, i + round);
            i += 1;
        }
        let mut q = 1;
        while q <= 2 * n {
            check = check.wrapping_add(lookup(&keys, &values, q * 3));
            q += 1;
        }
        round += 1;
    }
    println!("{check}");
}
