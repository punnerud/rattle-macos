// Matrix product of f64 matrices in flat vectors (i, k, j order).
fn matmul(a: &[f64], b: &[f64], c: &mut [f64], n: usize) {
    for i in 0..n {
        for k in 0..n {
            let x = a[i * n + k];
            for j in 0..n {
                c[i * n + j] += x * b[k * n + j];
            }
        }
    }
}

fn main() {
    let n = 640;
    let mut a = vec![0.0f64; n * n];
    let mut b = vec![0.0f64; n * n];
    let mut c = vec![0.0f64; n * n];
    for i in 0..n {
        for j in 0..n {
            a[i * n + j] = ((i * 7 + j) % 10) as f64;
            b[i * n + j] = ((i + j * 3) % 11) as f64;
        }
    }
    matmul(&a, &b, &mut c, n);
    let mut check = 0u64;
    for i in 0..n * n {
        check = check.wrapping_mul(31).wrapping_add(c[i] as u64);
    }
    println!("{check}");
}
