// A producer thread and a consumer share a bounded queue (mutex and two condition variables).
use std::collections::VecDeque;
use std::sync::{Arc, Condvar, Mutex};
use std::thread;

const ITEMS: u64 = 1_000_000;
const LIMIT: usize = 1024;

struct Queue {
    items: Mutex<VecDeque<u64>>,
    not_empty: Condvar,
    not_full: Condvar,
}

fn main() {
    let queue = Arc::new(Queue {
        items: Mutex::new(VecDeque::with_capacity(LIMIT)),
        not_empty: Condvar::new(),
        not_full: Condvar::new(),
    });
    let theirs = queue.clone();
    let producer = thread::spawn(move || {
        for i in 0..ITEMS {
            let mut items = theirs.items.lock().unwrap();
            while items.len() == LIMIT {
                items = theirs.not_full.wait(items).unwrap();
            }
            items.push_back(i);
            drop(items);
            theirs.not_empty.notify_one();
        }
    });
    let mut check = 0u64;
    for _ in 0..ITEMS {
        let mut items = queue.items.lock().unwrap();
        while items.is_empty() {
            items = queue.not_empty.wait(items).unwrap();
        }
        let x = items.pop_front().unwrap();
        drop(items);
        queue.not_full.notify_one();
        check = check.wrapping_mul(31).wrapping_add(x);
    }
    producer.join().unwrap();
    println!("{check}");
}
