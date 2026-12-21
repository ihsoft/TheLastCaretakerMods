//! UE 5.8 extraction, split-package headers and standalone IoStore verification.
mod container;
mod extract;
use anyhow::{Result, ensure};
use retoc::crc::generate_name_hash;
use retoc::legacy_asset::{FLegacyPackageHeader, FPackageNameMap};
use retoc::logging::Log;
use retoc::ser::ReadExt;
use retoc::version::EngineVersion;
use serde_json::json;
use std::collections::HashMap;
use std::io::{Cursor, Write};

const ENGINE: EngineVersion = EngineVersion::UE5_8;

fn process(input: &[u8], request: &[u8]) -> Result<Vec<u8>> {
    let mut header = FLegacyPackageHeader::deserialize(
        &mut Cursor::new(input),
        Some(ENGINE.package_file_version()),
    )?;
    let size = header.summary.versioning_info.total_header_size;
    ensure!(size as usize == input.len(), "Expected a split package header");
    ensure!(
        header.cell_exports.is_empty() && header.data_resources.is_empty(),
        "Unexpected cell exports or bulk data in cooked parent"
    );
    let mut names = header.name_map.copy_raw_names();
    if request.is_empty() {
        let exports = header
            .exports
            .iter()
            .map(|e| header.name_map.get(e.object_name))
            .collect::<Result<Vec<_>>>()?;
        return Ok(serde_json::to_vec(&json!({
            "package": header.summary.package_name, "names": names, "exports": exports
        }))?);
    }
    let changes: HashMap<String, String> = serde_json::from_slice(request)?;
    if let Some(new) = changes.get(&header.summary.package_name) {
        header.summary.package_name = new.clone();
    }
    for name in &mut names {
        if let Some(new) = changes.get(name) {
            *name = new.clone();
        }
    }
    header.name_map = FPackageNameMap::create_from_names(names);
    // deserialize returns absolute offsets. serialize adds the new header size.
    for export in &mut header.exports {
        ensure!(export.serial_offset >= i64::from(size), "Export inside header");
        export.serial_offset -= i64::from(size);
    }
    let mut out = Cursor::new(Vec::new());
    header.serialize_with_engine_version(&mut out, None, &Log::no_log(), Some(ENGINE))?;
    if changes.is_empty() {
        return Ok(out.into_inner());
    }
    out.set_position(0);
    let rebuilt = FLegacyPackageHeader::deserialize(&mut out, Some(ENGINE.package_file_version()))?;
    // Renaming may grow or shrink the header, but each export must still address
    // exactly the same region in the opaque .uexp file.
    let new_size = i64::from(rebuilt.summary.versioning_info.total_header_size);
    ensure!(rebuilt.exports.len() == header.exports.len(), "Export count changed");
    for (old, new) in header.exports.iter().zip(&rebuilt.exports) {
        ensure!(
            new.serial_offset == new_size + old.serial_offset && new.serial_size == old.serial_size,
            "Export payload range changed"
        );
    }
    // Legacy extraction zeroes both FName hashes. Retain those zeros except
    // for changed entries, which the maintained editor parents store hashed.
    out.set_position(rebuilt.summary.names.offset as u64);
    for _ in 0..rebuilt.summary.names.count {
        let name: String = out.de()?;
        if changes.values().any(|new| new == &name) {
            let (folded, exact) = generate_name_hash(&name);
            out.write_all(&folded.to_le_bytes())?;
            out.write_all(&exact.to_le_bytes())?;
        } else {
            let _: u32 = out.de()?;
        }
    }
    Ok(out.into_inner())
}

// The caller owns both input slices and copies the result during this call.
// Never transfer allocator ownership or unwind across the Python boundary.
#[unsafe(no_mangle)]
unsafe extern "C" fn voyage_header_v1(
    data: *const u8,
    size: usize,
    request: *const u8,
    length: usize,
    receive: extern "C" fn(*const u8, usize),
) -> bool {
    let outcome = std::panic::catch_unwind(|| unsafe {
        process(
            std::slice::from_raw_parts(data, size),
            std::slice::from_raw_parts(request, length),
        )
    });
    let (ok, bytes) = match outcome {
        Ok(Ok(bytes)) => (true, bytes),
        Ok(Err(err)) => (false, format!("{err:#}").into_bytes()),
        Err(_) => (false, b"retoc panicked reading the package header".to_vec()),
    };
    receive(bytes.as_ptr(), bytes.len());
    ok
}
