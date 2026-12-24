// "More code may be reported as unreachable": bind the fallback-typed value and keep going.
fn probe<T>() -> Result<T, String> {
    Err(String::from("no value"))
}

fn step() -> Result<u32, String> {
    let _value = probe()?;
    let total = 40 + 2;
    Ok(total)
}

fn main() {
    println!("step() = {:?}", step());
}
