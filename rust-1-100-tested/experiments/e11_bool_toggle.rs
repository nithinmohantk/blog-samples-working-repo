fn main() {
    let mut maintenance = false;
    maintenance.toggle();
    println!("after one toggle: {maintenance}");
    maintenance.toggle();
    println!("after two toggles: {maintenance}");
}
