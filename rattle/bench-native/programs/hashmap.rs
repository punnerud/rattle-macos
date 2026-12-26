// Insert into and look up in the standard hash map, with its default hasher.
use std::collections::HashMap;

fn main() {
    let n = 2_000_000u64;
    let mut map: HashMap<u64, u64> = HashMap::new();
    let mut i = 0;
    while i < n {
        map.insert(i.wrapping_mul(0x9e3779b97f4a7c15), i);
        i += 1;
    }
    let mut check = 0u64;
    let mut q = 0;
    while q < 2 * n {
        match map.get(&q.wrapping_mul(0x9e3779b97f4a7c15)) {
            Some(v) => check = check.wrapping_add(*v),
            None => check = check.wrapping_add(1),
        }
        q += 1;
    }
    println!("{} {check}", map.len());
}
