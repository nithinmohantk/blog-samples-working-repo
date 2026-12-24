// A counting allocator behind the newly stable `Allocator` trait, used by Vec and Box.
use std::alloc::{AllocError, Allocator, Layout, System};
use std::cell::Cell;
use std::ptr::NonNull;

#[derive(Default)]
struct Counting {
    allocations: Cell<usize>,
    bytes: Cell<usize>,
    live: Cell<isize>,
}

unsafe impl Allocator for Counting {
    fn allocate(&self, layout: Layout) -> Result<NonNull<[u8]>, AllocError> {
        let block = System.allocate(layout)?;
        self.allocations.set(self.allocations.get() + 1);
        self.bytes.set(self.bytes.get() + layout.size());
        self.live.set(self.live.get() + 1);
        Ok(block)
    }

    unsafe fn deallocate(&self, ptr: NonNull<u8>, layout: Layout) {
        self.live.set(self.live.get() - 1);
        unsafe { System.deallocate(ptr, layout) }
    }
}

fn main() {
    let counter = Counting::default();
    {
        let mut readings: Vec<u64, &Counting> = Vec::with_capacity_in(4, &counter);
        for i in 0..1_000u64 {
            readings.push(i * i);
        }
        let boxed: Box<[u8; 256], &Counting> = Box::new_in([7u8; 256], &counter);
        println!("sum = {}, boxed[0] = {}", readings.iter().sum::<u64>(), boxed[0]);
        println!("while alive: allocations = {}, bytes requested = {}, live blocks = {}",
            counter.allocations.get(), counter.bytes.get(), counter.live.get());
    }
    println!("after drop:  allocations = {}, live blocks = {}", counter.allocations.get(), counter.live.get());
}
