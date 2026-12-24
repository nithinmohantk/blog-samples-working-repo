#![allow(dependency_on_unit_never_type_fallback)]
// The pattern that the fallback change breaks: the result of a generic call is
// discarded with `?`, and a trait implementation is selected through the fallback type.
trait Decode: Sized {
    fn decode(input: &str) -> Result<Self, String>;
}

impl Decode for () {
    fn decode(input: &str) -> Result<Self, String> {
        if input.trim().is_empty() { Ok(()) } else { Err(format!("expected empty body, got {input:?}")) }
    }
}

impl Decode for u32 {
    fn decode(input: &str) -> Result<Self, String> {
        input.trim().parse().map_err(|e| format!("{e}"))
    }
}

fn read<T: Decode>(input: &str) -> Result<T, String> {
    T::decode(input)
}

fn handle(body: &str) -> Result<(), String> {
    // Intent: "validate that the body is empty and ignore the value".
    read(body)?;
    Ok(())
}

fn main() {
    println!("empty body -> {:?}", handle(""));
    println!("body '42'  -> {:?}", handle("42"));
}
