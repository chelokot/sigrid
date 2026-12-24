use sigrid::verdict::Signs;

fn main() -> anyhow::Result<()> {
    std::env::args().skip(1).try_for_each(|folder| Ok(println!("{folder}\n{}", Signs::load(folder.as_ref())?.report())))
}
