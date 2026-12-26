// matmulrt SEED SIZE TIMES MODE: a matrix product whose size is read at run time.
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
    let n: usize = args[2].parse().unwrap();
    let times: u64 = args[3].parse().unwrap();
    let run = args[4] != "gen";

    let mut a: Vec<f64> = Vec::new();
    let mut b: Vec<f64> = Vec::new();
    let mut c: Vec<f64> = Vec::new();
    for _ in 0..n * n {
        a.push((next(&mut state) % 1000) as f64);
        b.push((next(&mut state) % 1000) as f64);
        c.push(0.0);
    }
    if !run {
        println!("gen {}", a.len());
        return;
    }
    for _ in 0..times {
        for i in 0..n {
            for k in 0..n {
                let x = a[i * n + k];
                for j in 0..n {
                    c[i * n + j] += x * b[k * n + j];
                }
            }
        }
    }
    let mut check = 0u64;
    for i in 0..c.len() {
        check = check.wrapping_mul(31).wrapping_add(c[i] as u64);
    }
    println!("{check}");
}
