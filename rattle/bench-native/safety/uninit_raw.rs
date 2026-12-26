// Read uninitialised heap memory in an unsafe block.
use std::alloc::{alloc, Layout};

fn main() {
    let layout = Layout::array::<u64>(16).unwrap();
    let p = unsafe { alloc(layout) } as *const u64;
    println!("{}", unsafe { *p.add(7) });
}
