// Parse generated JSON text with a recursive-descent parser over bytes.
fn push_number(out: &mut Vec<u8>, mut n: u64) {
    let mut digits = [0u8; 20];
    let mut len = 0;
    loop {
        digits[len] = b'0' + (n % 10) as u8;
        n /= 10;
        len += 1;
        if n == 0 {
            break;
        }
    }
    while len > 0 {
        len -= 1;
        out.push(digits[len]);
    }
}

fn push_text(out: &mut Vec<u8>, text: &[u8]) {
    for i in 0..text.len() {
        out.push(text[i]);
    }
}

fn generate(records: u64) -> Vec<u8> {
    let mut out = Vec::new();
    out.push(b'[');
    for i in 0..records {
        if i > 0 {
            out.push(b',');
        }
        push_text(&mut out, b"{\"id\":");
        push_number(&mut out, i);
        push_text(&mut out, b",\"name\":\"item ");
        push_number(&mut out, i * 7919 % 100003);
        push_text(&mut out, b"\",\"tags\":[1,22,333],\"ok\":true,\"next\":null}\n");
    }
    out.push(b']');
    out
}

struct Totals {
    numbers: u64,
    sum: u64,
    strings: u64,
    bytes: u64,
    values: u64,
}

fn space(s: &[u8], mut at: usize) -> usize {
    while at < s.len() && (s[at] == b' ' || s[at] == b'\n' || s[at] == b'\t' || s[at] == b'\r') {
        at += 1;
    }
    at
}

fn string(s: &[u8], mut at: usize, t: &mut Totals) -> usize {
    at += 1;
    while s[at] != b'"' {
        if s[at] == b'\\' {
            at += 1;
        }
        t.bytes += 1;
        at += 1;
    }
    t.strings += 1;
    at + 1
}

fn value(s: &[u8], at: usize, t: &mut Totals) -> usize {
    let mut at = space(s, at);
    t.values += 1;
    let c = s[at];
    if c == b'{' {
        at = space(s, at + 1);
        while s[at] != b'}' {
            at = string(s, space(s, at), t);
            at = space(s, at);
            at = value(s, at + 1, t);
            at = space(s, at);
            if s[at] == b',' {
                at += 1;
            }
        }
        at + 1
    } else if c == b'[' {
        at = space(s, at + 1);
        while s[at] != b']' {
            at = value(s, at, t);
            at = space(s, at);
            if s[at] == b',' {
                at += 1;
            }
        }
        at + 1
    } else if c == b'"' {
        string(s, at, t)
    } else if c >= b'0' && c <= b'9' {
        let mut n = 0u64;
        while at < s.len() && s[at] >= b'0' && s[at] <= b'9' {
            n = n * 10 + (s[at] - b'0') as u64;
            at += 1;
        }
        t.numbers += 1;
        t.sum = t.sum.wrapping_add(n);
        at
    } else {
        while at < s.len() && s[at] >= b'a' && s[at] <= b'z' {
            at += 1;
        }
        at
    }
}

fn main() {
    let text = generate(100_000);
    let mut check = 0u64;
    for _ in 0..10 {
        let mut t = Totals { numbers: 0, sum: 0, strings: 0, bytes: 0, values: 0 };
        let end = value(&text, 0, &mut t);
        check = check
            .wrapping_mul(31)
            .wrapping_add(t.numbers + t.sum + t.strings + t.bytes + t.values + end as u64);
    }
    println!("{} {check}", text.len());
}
