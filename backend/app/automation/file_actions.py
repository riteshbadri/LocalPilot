"""Explicit file actions that preserve the Windows Recycle Bin boundary."""

from send2trash import send2trash
import os
import re
import shutil
import struct
import ctypes
from difflib import SequenceMatcher
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from app.automation.file_system import get_known_folder
from app.models.tool import FolderName

from app.execution.path_security import ensure_approved_file_path


def delete_to_recycle_bin(file_path: str) -> dict:
    """Move an approved file to the Recycle Bin; never unlink it directly."""
    approved_path = ensure_approved_file_path(file_path)
    send2trash(approved_path)
    return {
        "path": approved_path,
        "moved_to_recycle_bin": True,
        "permanent_delete": False,
    }


def open_file(file_path: str) -> dict:
    """Open one approved user file with its Windows default application."""
    approved_path = ensure_approved_file_path(file_path)
    if os.name != "nt":
        raise OSError("Opening user files is available on Windows only.")
    os.startfile(approved_path)
    return {"path": approved_path, "name": approved_path.rsplit("\\", 1)[-1], "opened": True}


def create_file(filename: str, location: str = "desktop") -> dict:
    """Create a new blank text, CSV, Excel, or Word file without overwriting."""
    selected_location = FolderName(location).value
    if Path(filename).name != filename or filename in {".", ".."}:
        raise ValueError("Provide a file name, not a path.")
    suffix = Path(filename).suffix.casefold()
    if suffix not in {".txt", ".md", ".csv", ".xlsx", ".docx"}:
        raise ValueError("Supported blank file types are text, Markdown, CSV, Excel, and Word documents.")
    directory = get_known_folder(selected_location)
    target = directory / filename
    if target.exists():
        stem = target.stem
        extension = target.suffix
        number = 2
        while target.exists():
            target = directory / f"{stem} ({number}){extension}"
            number += 1
    if suffix in {".txt", ".md", ".csv"}:
        target.write_text("", encoding="utf-8")
    elif suffix == ".xlsx":
        _write_blank_xlsx(target)
    else:
        _write_blank_docx(target)
    return {"path": str(target), "name": target.name, "created": True, "opened": False}


def _write_blank_xlsx(path: Path) -> None:
    with ZipFile(path, "w", ZIP_DEFLATED) as workbook:
        workbook.writestr("[Content_Types].xml", '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>''')
        workbook.writestr("_rels/.rels", '''<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>''')
        workbook.writestr("xl/workbook.xml", '''<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>''')
        workbook.writestr("xl/_rels/workbook.xml.rels", '''<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>''')
        workbook.writestr("xl/worksheets/sheet1.xml", '''<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData/></worksheet>''')


def _write_blank_docx(path: Path) -> None:
    with ZipFile(path, "w", ZIP_DEFLATED) as document:
        document.writestr("[Content_Types].xml", '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>''')
        document.writestr("_rels/.rels", '''<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>''')
        document.writestr("word/document.xml", '''<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p/><w:sectPr/></w:body></w:document>''')


def restore_from_recycle_bin(filename: str | None = None, restore_all: bool = False) -> dict:
    """Restore matching files from Recycle Bin only to existing approved user folders."""
    if os.name != "nt":
        raise OSError("Recycle Bin restoration is available on Windows only.")
    if (filename is None) == (not restore_all):
        raise ValueError("Provide one file name or request all eligible files.")

    from app.automation.file_system import SEARCH_LOCATIONS

    drives = ctypes.windll.kernel32.GetLogicalDrives()
    recycle_roots = [
        Path(f"{chr(ord('A') + index)}:\\$Recycle.Bin")
        for index in range(26) if drives & (1 << index)
    ]
    approved_roots = []
    for location in SEARCH_LOCATIONS:
        try:
            approved_roots.append(get_known_folder(location).resolve(strict=True))
        except OSError:
            continue

    matches = []
    for recycle_root in recycle_roots:
        if not recycle_root.is_dir():
            continue
        for metadata_path in recycle_root.glob("*/$I*"):
            try:
                metadata = metadata_path.read_bytes()
                if len(metadata) < 24:
                    continue
                version = struct.unpack_from("<Q", metadata, 0)[0]
                if version >= 2 and len(metadata) >= 28:
                    char_count = struct.unpack_from("<I", metadata, 24)[0]
                    original_path = metadata[28:28 + char_count * 2].decode("utf-16-le", errors="strict").rstrip("\x00")
                else:
                    original_path = metadata[24:].decode("utf-16-le", errors="strict").split("\x00", 1)[0]
                original = Path(original_path)
                parent = original.parent.resolve(strict=True)
                if not any(parent == root or root in parent.parents for root in approved_roots):
                    continue
                recycled_path = metadata_path.with_name("$R" + metadata_path.name[2:])
                if not recycled_path.is_file() or original.exists():
                    continue
                if filename:
                    sought = re.sub(r"[^a-z0-9]", "", Path(filename.strip()).stem.casefold())
                    candidate = re.sub(r"[^a-z0-9]", "", original.stem.casefold())
                    if sought != candidate and SequenceMatcher(None, sought, candidate, autojunk=False).ratio() < 0.72:
                        continue
                matches.append((original, recycled_path))
            except (OSError, UnicodeError, ValueError, struct.error):
                continue

    if filename and not matches:
        raise FileNotFoundError("No eligible Recycle Bin item matched that file name.")
    if filename and len(matches) > 1:
        found = ", ".join(str(original) for original, _ in matches[:5])
        raise ValueError(f"Several Recycle Bin items have that name: {found}")
    selected = matches if restore_all else matches[:1]
    restored = []
    for original, recycled in selected:
        try:
            shutil.move(str(recycled), str(original))
            restored.append({"name": original.name, "path": str(original)})
        except OSError:
            continue
    return {"restored_count": len(restored), "restored": restored}
