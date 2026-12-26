// sortv SEED SIZE KIND MODE: the library's stable sort. KIND is random, sorted, few or struct.
fn next(state: &mut u64) -> u64 {
    *state = state.wrapping_add(0x9e3779b97f4a7c15);
    let mut z = *state;
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
    z ^ (z >> 31)
}

#[derive(Clone, Copy)]
struct Item {
    key: u64,
    at: u64,
    weight: u64,
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let mut state: u64 = args[1].parse().unwrap();
    let size: u64 = args[2].parse().unwrap();
    let kind = args[3].clone();
    let run = args[4] != "gen";
    // Small inputs are sorted many times over, each time from a fresh copy of the same data.
    let rounds = if size >= 1000000 { 1 } else { 2000000 / size };

    let mut input: Vec<u64> = Vec::new();
    let mut last = 0u64;
    for _ in 0..size {
        if kind == "sorted" {
            last += next(&mut state) % 1000;
            input.push(last);
        } else if kind == "few" || kind == "struct" {
            input.push(next(&mut state) % 16 * 1000003);
        } else {
            input.push(next(&mut state));
        }
    }
    if !run {
        println!("gen {}", input[input.len() - 1]);
        return;
    }

    let mut check = 0u64;
    for _ in 0..rounds {
        if kind == "struct" {
            let mut v: Vec<Item> = Vec::new();
            for i in 0..input.len() {
                v.push(Item { key: input[i], at: i as u64, weight: input[i] ^ i as u64 });
            }
            v.sort_by_key(|item| item.key);
            for i in 0..v.len() {
                check = check.wrapping_mul(31).wrapping_add(v[i].at ^ v[i].weight);
            }
        } else {
            let mut v: Vec<u64> = Vec::new();
            for i in 0..input.len() {
                v.push(input[i]);
            }
            v.sort();
            for i in 0..v.len() {
                check = check.wrapping_mul(31).wrapping_add(v[i]);
            }
        }
    }
    println!("{check}");
}
