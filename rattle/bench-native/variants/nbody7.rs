// nbody7 SEED BODIES STEPS MODE: nbody with another shape: the count of bodies is read at run time, and the
// fields are in another order.
fn next(state: &mut u64) -> u64 {
    *state = state.wrapping_add(0x9e3779b97f4a7c15);
    let mut z = *state;
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
    z ^ (z >> 31)
}

/// A number from -1 up to 1.
fn unit(state: &mut u64) -> f64 {
    (next(state) >> 11) as f64 / 4503599627370496.0 - 1.0
}

#[derive(Clone, Copy)]
struct Body {
    mass: f64,
    vx: f64,
    vy: f64,
    vz: f64,
    x: f64,
    y: f64,
    z: f64,
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let mut state: u64 = args[1].parse().unwrap();
    let count: u64 = args[2].parse().unwrap();
    let steps: u64 = args[3].parse().unwrap();
    let run = args[4] != "gen";

    let mut b: Vec<Body> = Vec::new();
    for i in 0..count {
        let mass = if i == 0 { 39.47841760435743 } else { (unit(&mut state) + 1.5) * 0.01 };
        let x = unit(&mut state) * 10.0;
        let y = unit(&mut state) * 10.0;
        let z = unit(&mut state) * 10.0;
        let vx = unit(&mut state);
        let vy = unit(&mut state);
        let vz = unit(&mut state);
        b.push(Body { mass, vx, vy, vz, x, y, z });
    }
    if !run {
        println!("gen {}", b.len());
        return;
    }
    let dt = 0.001;
    for _ in 0..steps {
        for i in 0..b.len() {
            for j in (i + 1)..b.len() {
                let dx = b[i].x - b[j].x;
                let dy = b[i].y - b[j].y;
                let dz = b[i].z - b[j].z;
                let d2 = dx * dx + dy * dy + dz * dz + 0.01;
                let mag = dt / (d2 * d2.sqrt());
                let mi = b[i].mass;
                let mj = b[j].mass;
                b[i].vx -= dx * mj * mag;
                b[i].vy -= dy * mj * mag;
                b[i].vz -= dz * mj * mag;
                b[j].vx += dx * mi * mag;
                b[j].vy += dy * mi * mag;
                b[j].vz += dz * mi * mag;
            }
        }
        for i in 0..b.len() {
            b[i].x += dt * b[i].vx;
            b[i].y += dt * b[i].vy;
            b[i].z += dt * b[i].vz;
        }
    }
    let mut sum = 0.0;
    for i in 0..b.len() {
        sum += b[i].x + 3.0 * b[i].y + 7.0 * b[i].z + b[i].vx;
    }
    println!("{}", (sum * 1000000.0) as i64);
}
