use anyhow::{Context, Result, ensure};
use retoc::{Config, EIoChunkType, iostore};
use std::collections::HashSet;
use std::path::PathBuf;
use std::sync::Arc;

fn verify(input: &[u8]) -> Result<Vec<u8>> {
    let (container, decoder, compare): (PathBuf, PathBuf, Option<PathBuf>) =
        serde_json::from_slice(input)?;
    // The Python binding supplies the configured engine path independently of the container.
    unsafe { oodle_loader::initialize(&decoder) }
        .with_context(|| format!("Loading {}", decoder.display()))?;
    let store = iostore::open(&container, Arc::new(Config::default()))?;
    let reference = compare
        .map(|path| iostore::open(path, Arc::new(Config::default())))
        .transpose()?;
    let mut seen = HashSet::new();
    let mut packages = Vec::new();
    for chunk in store.chunks_all() {
        let id = chunk.id();
        ensure!(seen.insert(id), "Duplicate chunk {id:?}");
        let bytes = chunk.read().with_context(|| format!("Reading {id:?}"))?;
        ensure!(bytes.len() as u64 == chunk.size(), "Length mismatch for {id:?}");
        // UE stores the first 20 BLAKE3 bytes for these IoStore chunks.
        ensure!(
            chunk.hash().0[..20] == blake3::hash(&bytes).as_bytes()[..20],
            "Hash mismatch for {id:?}"
        );
        if let Some(other) = &reference {
            let expected = other.read(id).with_context(|| format!("Reading reference {id:?}"))?;
            ensure!(bytes == expected, "Decoded bytes differ for {id:?}");
        }
        if id.get_chunk_type() == EIoChunkType::ExportBundleData {
            let path = chunk.path().context("Unmapped package")?.replace('\\', "/");
            packages.push(path.strip_prefix("../../../").unwrap_or(&path).to_owned());
        }
    }
    if let Some(other) = reference {
        ensure!(other.chunks_all().count() == seen.len(), "Different chunk counts");
    }
    Ok(serde_json::to_vec(&packages)?)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn voyage_verify_v1(
    data: *const u8, size: usize, receive: extern "C" fn(*const u8, usize),
) -> bool {
    let outcome = std::panic::catch_unwind(|| verify(unsafe { std::slice::from_raw_parts(data, size) }));
    let (ok, bytes) = match outcome {
        Ok(Ok(bytes)) => (true, bytes),
        Ok(Err(err)) => (false, format!("{err:#}").into_bytes()),
        Err(_) => (false, b"retoc panicked reading the container".to_vec()),
    };
    receive(bytes.as_ptr(), bytes.len());
    ok
}
