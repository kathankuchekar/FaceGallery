use crate::catalogue::Operation;
use serde::Deserialize;
use std::{os::windows::ffi::OsStrExt, path::PathBuf, ptr::null};
use windows_sys::Win32::{
    Foundation::{GlobalFree, HGLOBAL, HWND},
    System::{
        Com::{COINIT_APARTMENTTHREADED, CoInitializeEx, CoUninitialize},
        DataExchange::*,
        Memory::*,
    },
    UI::{
        Shell::{ILCreateFromPathW, ILFree, SHOpenFolderAndSelectItems, ShellExecuteW},
        WindowsAndMessaging::SW_SHOWNORMAL,
    },
};

#[derive(Deserialize)]
struct Original {
    path: PathBuf,
    root: PathBuf,
    recursive: bool,
}

fn validate(file: &Original) -> Result<Vec<u16>, String> {
    let missing = "Original unavailable. Reconnect the drive or rescan the folder.";
    let path = file.path.canonicalize().map_err(|_| missing)?;
    let root = file.root.canonicalize().map_err(|_| missing)?;
    let extension = path
        .extension()
        .and_then(|s| s.to_str())
        .unwrap_or("")
        .to_ascii_lowercase();
    if !path.is_file()
        || !path.starts_with(&root)
        || (!file.recursive && path.parent() != Some(&root))
        || !matches!(extension.as_str(), "jpeg" | "jpg" | "png" | "webp")
    {
        return Err(missing.into());
    }
    Ok(file.path.as_os_str().encode_wide().chain([0]).collect())
}

pub fn perform(
    window: &tauri::WebviewWindow,
    value: serde_json::Value,
    operation: Operation,
) -> Result<(), String> {
    let file: Original = serde_json::from_value(value).map_err(|_| "Invalid photo record")?;
    let path = validate(&file)?;
    let owner = window.hwnd().map_err(|_| "Window unavailable")?.0;
    if matches!(operation, Operation::Copy) {
        return copy_file(owner, &path);
    }
    // Shell extensions run in a COM apartment on this worker thread.
    unsafe {
        if CoInitializeEx(null(), COINIT_APARTMENTTHREADED as u32) < 0 {
            return Err("Cannot initialize Windows Shell".into());
        }
        let result = if matches!(operation, Operation::Open) {
            if ShellExecuteW(owner, null(), path.as_ptr(), null(), null(), SW_SHOWNORMAL) as isize
                <= 32
            {
                Err("Cannot open photo. Check the default image application.".into())
            } else {
                Ok(())
            }
        } else {
            let item = ILCreateFromPathW(path.as_ptr());
            if item.is_null() {
                Err("Photo unavailable".into())
            } else {
                let status = SHOpenFolderAndSelectItems(item, 0, null(), 0);
                ILFree(item);
                if status < 0 {
                    Err("Explorer could not select this file".into())
                } else {
                    Ok(())
                }
            }
        };
        CoUninitialize();
        result
    }
}

fn drop_list(path: &[u16]) -> Vec<u8> {
    // DROPFILES: offset, POINT, fNC, fWide, followed by two terminating UTF-16 nulls.
    let mut bytes: Vec<u8> = [20u32, 0, 0, 0, 1]
        .into_iter()
        .flat_map(u32::to_le_bytes)
        .collect();
    bytes.extend(path.iter().copied().chain([0]).flat_map(u16::to_le_bytes));
    bytes
}

struct Block(HGLOBAL);

impl Block {
    fn new(bytes: &[u8]) -> Result<Self, String> {
        unsafe {
            let block = Self(GlobalAlloc(GMEM_MOVEABLE, bytes.len()));
            if block.0.is_null() {
                return Err("Clipboard allocation failed".into());
            }
            let dest = GlobalLock(block.0);
            if dest.is_null() {
                return Err("Clipboard memory unavailable".into());
            }
            std::ptr::copy_nonoverlapping(bytes.as_ptr(), dest.cast(), bytes.len());
            GlobalUnlock(block.0);
            Ok(block)
        }
    }

    fn publish(self, format: u32) -> Result<(), String> {
        if unsafe { SetClipboardData(format, self.0) }.is_null() {
            return Err("Unable to copy the file. Try again.".into());
        }
        std::mem::forget(self); // Windows now owns this allocation.
        Ok(())
    }
}

impl Drop for Block {
    fn drop(&mut self) {
        unsafe {
            GlobalFree(self.0);
        }
    }
}

fn copy_file(owner: HWND, path: &[u16]) -> Result<(), String> {
    let files = Block::new(&drop_list(path))?;
    let effect = Block::new(&1u32.to_le_bytes())?; // DROPEFFECT_COPY
    unsafe {
        let format = RegisterClipboardFormatW(windows_sys::w!("Preferred DropEffect"));
        if format == 0 || OpenClipboard(owner) == 0 {
            return Err("Clipboard busy. Try again.".into());
        }
        let result = if EmptyClipboard() == 0 {
            Err("Clipboard unavailable".into())
        } else {
            effect.publish(format).and_then(|_| files.publish(15))
        }; // CF_HDROP
        CloseClipboard();
        result
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn explorer_file_list_is_unicode_and_double_terminated() {
        let path: Vec<_> = "D:\\Photos\\Été.jpg".encode_utf16().chain([0]).collect();
        let bytes = drop_list(&path);
        assert_eq!(&bytes[..4], &20u32.to_le_bytes());
        assert_eq!(&bytes[16..20], &1u32.to_le_bytes());
        let units: Vec<_> = bytes[20..]
            .chunks_exact(2)
            .map(|v| u16::from_le_bytes([v[0], v[1]]))
            .collect();
        assert_eq!(&units[..path.len()], path.as_slice());
        assert_eq!(units.last(), Some(&0));
    }
}
