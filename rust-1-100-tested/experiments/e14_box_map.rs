fn main() {
    let boxed: Box<u32> = Box::new(41);
    let address_before = &*boxed as *const u32 as usize;
    let mapped: Box<u32> = Box::map(boxed, |n| n + 1);
    let address_after = &*mapped as *const u32 as usize;
    println!("value = {mapped}, allocation reused = {}", address_before == address_after);
}
