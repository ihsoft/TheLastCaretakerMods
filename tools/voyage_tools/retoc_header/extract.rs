use anyhow::{Context, Result, ensure};
use retoc::asset_conversion::{FZenPackageContext, build_legacy};
use retoc::logging::{Log, LogBackend, LogLevel};
use retoc::{Config, EIoChunkType, FIoChunkId, FileWriterTrait, UEPath, build_verse_cell_store, iostore};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::io::Cursor;
use std::path::PathBuf;
use std::sync::{Arc, Mutex};

#[derive(Default)]
struct Files(Mutex<BTreeMap<String, Vec<u8>>>);

impl FileWriterTrait for Files {
    fn write_file(&self, path: String, _: bool, data: Vec<u8>) -> Result<()> {
        let mut files = self.0.lock().unwrap();
        ensure!(!files.contains_key(&path), "Duplicate output {path}");
        files.insert(path, data);
        Ok(())
    }
}

#[derive(Default)]
struct Diagnostics(Mutex<Vec<String>>);

impl LogBackend for Diagnostics {
    fn write_message(&self, level: LogLevel, message: &str) {
        self.0.lock().unwrap().push(format!("{level}{message}"));
    }
}

fn extract(input: &[u8]) -> Result<BTreeMap<String, Vec<u8>>> {
    let (containers, decoder, paths): (Vec<PathBuf>, PathBuf, Vec<String>) =
        serde_json::from_slice(input)?;
    ensure!(!containers.is_empty() && !paths.is_empty(), "Empty extraction request");
    unsafe { oodle_loader::initialize(&decoder) }
        .with_context(|| format!("Loading {}", decoder.display()))?;
    let store = iostore::open_containers(&containers, Arc::new(Config::default()))?;
    let wanted: HashSet<_> = paths.iter().map(String::as_str).collect();
    let mut ids = HashMap::new();
    for package in store.packages() {
        let id = package.id();
        let key = FIoChunkId::from_package_id(id, 0, EIoChunkType::ExportBundleData);
        let Some(full) = store.chunk_path(key) else { continue };
        let Some(path) = full.strip_prefix("../../../") else { continue };
        if wanted.contains(path) {
            if let Some(old) = ids.insert(path.to_owned(), id) {
                ensure!(old == id, "Ambiguous package {path}");
            }
        }
    }

    let diagnostics = Arc::new(Diagnostics::default());
    let log = Log::new(LogLevel::Info, diagnostics.clone());
    let mut context = FZenPackageContext::create(
        &*store, Some(super::ENGINE.package_file_version()), &log,
        Some(build_verse_cell_store(&vec![])),
    );
    context.serialization_engine_version = Some(super::ENGINE);
    let files = Files::default();
    for path in &paths {
        let id = *ids.get(path).with_context(|| format!("Missing package {path}"))?;
        build_legacy(&context, id, UEPath::new(path), &files)
            .with_context(|| format!("Converting {path}"))?;
        // retoc can report unresolved imports at Info and still emit a damaged header.
        let messages = diagnostics.0.lock().unwrap();
        ensure!(messages.is_empty(), "Diagnostics for {path}: {}", messages.join("\n"));
        let output = files.0.lock().unwrap();
        for (kind, suffix) in [
            (EIoChunkType::BulkData, "ubulk"),
            (EIoChunkType::OptionalBulkData, "uptnl"),
            (EIoChunkType::MemoryMappedBulkData, "m.ubulk"),
        ] {
            let key = FIoChunkId::from_package_id(id, 0, kind);
            let name = UEPath::new(path).with_extension(suffix).to_string();
            ensure!(store.has_chunk_id(key) == output.contains_key(&name), "Bulk mismatch {name}");
        }
    }
    let mut scripts = Cursor::new(Vec::new());
    store.load_script_objects()?.serialize_new(&mut scripts)?;
    files.write_file("scriptobjects.bin".into(), false, scripts.into_inner())?;
    Ok(files.0.into_inner().unwrap())
}

// No callbacks before the whole batch succeeds. Empty name means an error.
type Receive = extern "C" fn(*const u8, usize, *const u8, usize) -> bool;

#[unsafe(no_mangle)]
unsafe extern "C" fn voyage_extract_v1(data: *const u8, size: usize, receive: Receive) -> bool {
    let result = std::panic::catch_unwind(|| extract(unsafe { std::slice::from_raw_parts(data, size) }));
    let error = match result {
        Ok(Ok(files)) => {
            return files.iter().all(|(name, bytes)| {
                receive(name.as_ptr(), name.len(), bytes.as_ptr(), bytes.len())
            });
        }
        Ok(Err(error)) => format!("{error:#}"),
        Err(_) => "retoc panicked during extraction".to_owned(),
    };
    receive(std::ptr::null(), 0, error.as_ptr(), error.len());
    false
}
