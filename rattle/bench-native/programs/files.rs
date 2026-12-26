// Write a file in blocks, read it back, checksum it, and remove it.
use std::fs::{self, File};
use std::io::{Read, Write};

fn main() -> std::io::Result<()> {
    let path = "bench-file.tmp";
    let mut block = vec![0u8; 65536];
    let mut check = 0u64;
    for round in 0..4u64 {
        {
            let mut out = File::create(path)?;
            for b in 0..1024u64 {
                for i in 0..block.len() {
                    block[i] = (i as u64 + b + round) as u8;
                }
                out.write_all(&block)?;
            }
        }
        let mut input = File::open(path)?;
        loop {
            let n = input.read(&mut block)?;
            if n == 0 {
                break;
            }
            for i in 0..n {
                check = check.wrapping_mul(31).wrapping_add(block[i] as u64);
            }
        }
    }
    fs::remove_file(path)?;
    println!("{check}");
    Ok(())
}
