// DropGuard as a rollback: entries appended to a ledger are removed again unless the
// whole batch succeeds. `dismiss` is the commit.
use std::mem::DropGuard;

fn post_batch(ledger: &mut Vec<u32>, amounts: &[&str]) -> Result<usize, std::num::ParseIntError> {
    let before = ledger.len();
    let mut guard = DropGuard::new(ledger, |ledger| ledger.truncate(before));
    for text in amounts {
        guard.push(text.parse()?);
    }
    let ledger = DropGuard::dismiss(guard);
    Ok(ledger.len() - before)
}

fn main() {
    let mut ledger = vec![100, 250];
    println!("good batch -> {:?}, ledger = {:?}", post_batch(&mut ledger, &["10", "20", "30"]), ledger);
    println!("bad batch  -> {:?}, ledger = {:?}", post_batch(&mut ledger, &["40", "fifty", "60"]).map_err(|e| e.to_string()), ledger);
}
