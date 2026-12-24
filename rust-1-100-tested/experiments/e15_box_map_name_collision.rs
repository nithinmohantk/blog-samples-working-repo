// `Box::map` is new. Before it existed, the same path resolved to `Iterator::map`
// through `impl Iterator for Box<I>`. What happens to code that wrote it that way?
fn main() {
    let numbers: Box<dyn Iterator<Item = u32>> = Box::new(1..=3);
    let doubled: Vec<u32> = Box::map(numbers, |n| n * 2).collect();
    println!("{doubled:?}");
}
