// Which type does inference pick when nothing constrains it and one branch diverges?
// `?` expands to a match with a `return` arm, so the Ok type of `probe()` is only
// constrained by the fallback rule. No trait is involved, so no lint fires.
fn probe<T>() -> Result<T, String> {
    println!("inferred T = {}", std::any::type_name::<T>());
    Err(String::from("probe never produces a value"))
}

fn run() -> Result<(), String> {
    probe()?;
    Ok(())
}

fn main() {
    let outcome = run();
    println!("run() = {outcome:?}");
}
