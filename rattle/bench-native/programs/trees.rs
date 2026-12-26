// Binary trees: many small boxed nodes allocated, walked and freed.
struct Node {
    left: Option<Box<Node>>,
    right: Option<Box<Node>>,
}

fn make(depth: u32) -> Node {
    if depth == 0 {
        Node { left: None, right: None }
    } else {
        Node { left: Some(Box::new(make(depth - 1))), right: Some(Box::new(make(depth - 1))) }
    }
}

fn count(n: &Node) -> u64 {
    let mut total = 1;
    if let Some(l) = &n.left {
        total += count(l);
    }
    if let Some(r) = &n.right {
        total += count(r);
    }
    total
}

fn main() {
    let max = 18;
    let long_lived = make(max);
    let mut check = 0u64;
    let mut depth = 4;
    while depth <= max {
        let rounds = 1u64 << (max - depth + 4);
        let mut i = 0;
        while i < rounds {
            check = check.wrapping_add(count(&make(depth)));
            i += 1;
        }
        depth += 2;
    }
    println!("{check} {}", count(&long_lived));
}
