// The same through a raw pointer in unsafe code.
use std::thread;

#[derive(Clone, Copy)]
struct Shared(*mut u64);
unsafe impl Send for Shared {}

fn add(p: Shared) {
    for _ in 0..1_000_000 {
        // black_box keeps the compiler from turning the loop into one addition.
        unsafe { *std::hint::black_box(p.0) += 1 };
    }
}

fn main() {
    let mut count = 0u64;
    let p = Shared(&mut count);
    thread::scope(|s| {
        s.spawn(move || add(p));
        s.spawn(move || add(p));
    });
    println!("{count}");
}
