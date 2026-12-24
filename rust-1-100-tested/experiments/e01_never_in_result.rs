// The never type named in a signature. A Result whose error is `!` can be
// destructured with an irrefutable `let`, because the Err arm cannot exist.
fn unwrap_infallible<T>(res: Result<T, !>) -> T {
    let Ok(value) = res;
    value
}

fn checksum(bytes: &[u8]) -> Result<u32, !> {
    Ok(bytes.iter().fold(0u32, |acc, b| acc.wrapping_mul(31).wrapping_add(u32::from(*b))))
}

fn main() {
    let sum = unwrap_infallible(checksum(b"prescription-0001"));
    println!("checksum = {sum}");
    println!("size_of::<Result<u32, !>>() = {}", std::mem::size_of::<Result<u32, !>>());
    println!("size_of::<u32>()            = {}", std::mem::size_of::<u32>());
}
