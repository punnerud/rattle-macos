// hmap SEED SIZE HIT MODE: a hash map under a random load. MODE `gen` only makes the input.
use std::collections::HashMap;

fn next(state: &mut u64) -> u64 {
    *state = state.wrapping_add(0x9e3779b97f4a7c15);
    let mut z = *state;
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
    z ^ (z >> 31)
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let mut state: u64 = args[1].parse().unwrap();
    let size: u64 = args[2].parse().unwrap();
    let hit: u64 = args[3].parse().unwrap();
    let run = args[4] != "gen";

    let mut keys: Vec<u64> = Vec::new();
    for _ in 0..size {
        keys.push(next(&mut state));
    }
    let lookups = if 2 * size > 2000000 { 2 * size } else { 2000000 };
    let mut asked: Vec<u64> = Vec::new();
    for _ in 0..lookups {
        if next(&mut state) % 100 < hit {
            asked.push(keys[(next(&mut state) % size) as usize]);
        } else {
            asked.push(next(&mut state));
        }
    }
    // The mix takes its keys from a pool of the first keys and as many others, so the map stays near its size.
    let mut pool: Vec<u64> = Vec::new();
    for i in 0..size {
        pool.push(keys[i as usize]);
    }
    for _ in 0..size {
        pool.push(next(&mut state));
    }
    let mixes = if size > 1000000 { size } else { 1000000 };
    let mut ops: Vec<u64> = Vec::new();
    let mut with: Vec<u64> = Vec::new();
    for _ in 0..mixes {
        ops.push(next(&mut state) % 3);
        with.push(pool[(next(&mut state) % (2 * size)) as usize]);
    }
    if !run {
        println!("gen {}", asked[asked.len() - 1] ^ with[with.len() - 1] ^ ops[ops.len() - 1]);
        return;
    }

    let mut map: HashMap<u64, u64> = HashMap::new();
    for i in 0..keys.len() {
        map.insert(keys[i], i as u64);
    }
    let mut check = 0u64;
    for i in 0..asked.len() {
        match map.get(&asked[i]) {
            Some(v) => check = check.wrapping_add(*v),
            None => check = check.wrapping_add(1),
        }
    }
    for i in 0..ops.len() {
        if ops[i] == 0 {
            map.insert(with[i], i as u64);
        } else if ops[i] == 1 {
            match map.remove(&with[i]) {
                Some(v) => check = check.wrapping_add(v),
                None => check = check.wrapping_add(3),
            }
        } else {
            match map.get(&with[i]) {
                Some(v) => check = check.wrapping_add(*v),
                None => check = check.wrapping_add(5),
            }
        }
    }
    // The maps walk their entries in different orders, so the sum doesn't depend on the order.
    let mut sum = 0u64;
    for _ in 0..4 {
        for (k, v) in map.iter() {
            sum = sum.wrapping_add(k.wrapping_mul(31) ^ *v);
        }
    }
    println!("{} {check} {sum}", map.len());
}
