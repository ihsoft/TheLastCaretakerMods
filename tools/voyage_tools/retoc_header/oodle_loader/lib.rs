//! Read-only subset of the repak loader API for the in-process retoc reader.
use libloading::Library;
use std::io::{Error as IoError, ErrorKind, Result};
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

#[derive(Debug, thiserror::Error)]
#[error(transparent)]
pub struct Error(#[from] IoError);

type Decode = unsafe extern "system" fn(
    *const u8, isize, *mut u8, isize, i32, i32, i32, *mut u8, isize,
    *const (), *mut (), *mut u8, isize, i32,
) -> isize;

pub struct Oodle {
    path: PathBuf,
    _library: Library,
    decode: Decode,
}

static ENGINE: OnceLock<Oodle> = OnceLock::new();

/// # Safety
/// The caller must select a trusted engine binary with the Oodle 2 ABI.
pub unsafe fn initialize(path: &Path) -> Result<()> {
    if !path.is_absolute() {
        return Err(IoError::new(ErrorKind::InvalidInput, "Expected absolute engine Oodle path"));
    }
    let path = path.canonicalize()?;
    if ENGINE.get().is_none() {
        let library = unsafe { Library::new(&path) }.map_err(IoError::other)?;
        let decode = unsafe { *library.get::<Decode>(b"OodleLZ_Decompress").map_err(IoError::other)? };
        let _ = ENGINE.set(Oodle { path: path.clone(), _library: library, decode });
    }
    if ENGINE.get().unwrap().path != path {
        return Err(IoError::new(ErrorKind::AlreadyExists, "Another engine decoder is loaded"));
    }
    Ok(())
}

pub fn oodle() -> std::result::Result<&'static Oodle, Error> {
    ENGINE.get().ok_or_else(|| Error(IoError::other("Engine Oodle is not initialized")))
}

// retoc and repak compile their writer paths even for read-only consumers.
pub enum Compressor { Mermaid }
pub enum CompressionLevel { Normal }

impl Oodle {
    pub fn compress(&self, _: &[u8], _: Compressor, _: CompressionLevel) -> std::result::Result<Vec<u8>, Error> {
        Err(Error(IoError::new(ErrorKind::Unsupported, "Use UnrealPak for compression")))
    }

    pub fn decompress(&self, input: &[u8], output: &mut [u8]) -> isize {
        use std::ptr::{null, null_mut};
        // Fuzz-safe, check CRCs, no callbacks or custom memory, both decode phases.
        unsafe {
            (self.decode)(input.as_ptr(), input.len() as isize, output.as_mut_ptr(),
                output.len() as isize, 1, 1, 0, null_mut(), 0, null(), null_mut(), null_mut(), 0, 3)
        }
    }
}
