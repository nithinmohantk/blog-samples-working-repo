// conjure_zst: making a value of a zero-sized token type whose constructor is private.
mod gate {
    pub struct Unlocked { _private: () }

    static mut HELD: bool = false;

    /// The only safe way to get a token.
    pub fn acquire() -> Option<Unlocked> {
        // Single-threaded demo; a real gate would use an atomic.
        unsafe {
            if HELD { None } else { HELD = true; Some(Unlocked { _private: () }) }
        }
    }

    pub fn guarded_write(_proof: &Unlocked, value: u32) -> u32 { value }
}

fn main() {
    let token = gate::acquire().expect("first acquire succeeds");
    println!("with a real token:     {}", gate::guarded_write(&token, 1));
    println!("second acquire is None: {}", gate::acquire().is_none());

    // SAFETY: none. This is the misuse the function makes possible and its docs warn about:
    // the type is zero-sized, so a value can be produced without going through `acquire`.
    let forged: gate::Unlocked = unsafe { std::mem::conjure_zst() };
    println!("with a conjured token: {}", gate::guarded_write(&forged, 2));
    println!("size_of::<Unlocked>() = {}", std::mem::size_of::<gate::Unlocked>());
}
