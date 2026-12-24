fn main() {
    let squares: Vec<u64> = Vec::from_fn(8, |i| (i as u64) * (i as u64));
    println!("{squares:?}");
}
