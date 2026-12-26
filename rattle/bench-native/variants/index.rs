// index SEED SIZE KIND MODE: indices that only the running program knows. KIND is gather, chase or hist.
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
    let kind = args[3].clone();
    let run = args[4] != "gen";
    let steps: u64 = 1 << 23;

    let n = size as usize;
    let mut data: Vec<u64> = Vec::new();
    let mut index: Vec<u64> = Vec::new();
    if kind == "chase" {
        // Sattolo's shuffle: one cycle through every place.
        for i in 0..size {
            data.push(i);
        }
        let mut i = n - 1;
        while i > 0 {
            let j = (next(&mut state) % i as u64) as usize;
            data.swap(i, j);
            i -= 1;
        }
    } else {
        for _ in 0..size {
            data.push(next(&mut state) >> 8);
        }
        for _ in 0..steps {
            index.push(next(&mut state) % size);
        }
    }
    if !run {
        println!("gen {}", data[n - 1]);
        return;
    }

    let mut check = 0u64;
    if kind == "chase" {
        let mut at = 0usize;
        for _ in 0..steps {
            at = data[at] as usize;
            check = check.wrapping_mul(31).wrapping_add(at as u64);
        }
    } else if kind == "gather" {
        for round in 0..2u64 {
            for i in 0..index.len() {
                check = check.wrapping_add(data[index[i] as usize]);
            }
            for i in 0..index.len() {
                data[index[i] as usize] = i as u64 + round;
            }
        }
    } else {
        let mut count: Vec<u64> = Vec::new();
        for _ in 0..size {
            count.push(0);
        }
        for _ in 0..2 {
            for i in 0..index.len() {
                let bucket = (data[index[i] as usize] % size) as usize;
                count[bucket] += 1;
            }
        }
        for i in 0..count.len() {
            check = check.wrapping_mul(31).wrapping_add(count[i]);
        }
    }
    println!("{check}");
}
