fn main() {
    let key = "tenant-a/orders/2026/12/0001.json";
    println!("trim_prefix present: {:?}", key.trim_prefix("tenant-a/"));
    println!("trim_prefix absent:  {:?}", key.trim_prefix("tenant-b/"));
    println!("strip_prefix absent: {:?}", key.strip_prefix("tenant-b/"));
    println!("trim_suffix present: {:?}", key.trim_suffix(".json"));
}
