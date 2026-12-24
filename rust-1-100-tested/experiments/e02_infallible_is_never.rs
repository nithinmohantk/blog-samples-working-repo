// `std::convert::Infallible` and `!`: can a function that asks for one accept the other?
use std::convert::Infallible;

fn take_never<T>(res: Result<T, !>) -> T {
    let Ok(value) = res;
    value
}

fn take_infallible<T>(res: Result<T, Infallible>) -> T {
    match res {
        Ok(value) => value,
    }
}

fn main() {
    // u8::try_from(u8) has Error = Infallible in the standard library.
    let a: u8 = take_never(u8::try_from(7u8));
    let b: u8 = take_infallible(Ok::<u8, !>(9));
    println!("a = {a}, b = {b}");
    println!("type_name::<Infallible>() = {}", std::any::type_name::<Infallible>());
    println!("same TypeId = {}", std::any::TypeId::of::<Infallible>() == std::any::TypeId::of::<!>());
}
