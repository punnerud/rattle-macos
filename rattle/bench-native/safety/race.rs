// Two threads add to one counter without synchronisation.
use std::thread;

fn main() {
    let mut count = 0u64;
    thread::scope(|s| {
        s.spawn(|| {
            for _ in 0..1_000_000 {
                count += 1;
            }
        });
        s.spawn(|| {
            for _ in 0..1_000_000 {
                count += 1;
            }
        });
    });
    println!("{count}");
}
