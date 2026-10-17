"""Bounded, non-extracting reads of untrusted XLSX XML with no DTD/entities."""
from __future__ import annotations

import zipfile
from xml.etree import ElementTree as ET

from .errors import ParseError

MAX_XML_BYTES = 16 * 1024 * 1024
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 512
MAX_XML_NODES = 500_000
MAX_XML_DEPTH = 64


class _SafeTree(ET.TreeBuilder):
    def __init__(self):
        super().__init__()
        self.nodes = 0
        self.depth = 0

    def doctype(self, _name, _pubid, _system):
        raise ParseError("下載的 Excel XML 不允許 DTD 或實體宣告。")

    def start(self, tag, attrs):
        self.nodes += 1
        self.depth += 1
        if self.nodes > MAX_XML_NODES or self.depth > MAX_XML_DEPTH:
            raise ParseError("下載的 Excel XML 結構超過安全上限。")
        return super().start(tag, attrs)

    def end(self, tag):
        self.depth -= 1
        return super().end(tag)


def read_xml(archive: zipfile.ZipFile, name: str):
    infos = archive.infolist()
    if (len(infos) > MAX_ARCHIVE_MEMBERS
            or len({item.filename for item in infos}) != len(infos)
            or sum(item.file_size for item in infos) > MAX_ARCHIVE_BYTES
            or any(item.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
                   for item in infos)):
        raise ParseError("下載的 Excel 壓縮檔超過安全上限或包含重複項目。")
    item = archive.getinfo(name)
    if (item.file_size > MAX_XML_BYTES or item.flag_bits & 1
            or (item.file_size > 1024 * 1024
                and item.file_size > max(1, item.compress_size) * 250)):
        raise ParseError("下載的 Excel XML 大小或壓縮比例超過安全上限。")
    try:
        with archive.open(item) as member:
            raw = member.read(MAX_XML_BYTES + 1)
        if len(raw) > MAX_XML_BYTES:
            raise ParseError("下載的 Excel XML 超過安全上限。")
        return ET.fromstring(raw, parser=ET.XMLParser(target=_SafeTree()))
    except (ET.ParseError, zipfile.BadZipFile, RuntimeError, ValueError, OSError):
        raise ParseError("下載的 Excel XML 結構無效。") from None

def open_xlsx(payload: bytes):
    """Bound central-directory allocation before ZipFile constructs ZipInfo objects."""
    import io
    import struct

    # XLSX does not require ZIP64, multiple disks or self-extracting executables.
    marker = payload.rfind(b"PK\x05\x06", max(0, len(payload) - 65557))
    if marker < 0 or len(payload) - marker < 22:
        raise zipfile.BadZipFile("下載的 Excel 壓縮檔結尾無效。")
    _sig, disk, central_disk, disk_count, count, size, offset, comment = struct.unpack_from(
        "<4s4H2LH", payload, marker)
    if (payload[max(0, marker - 20):marker - 16] == b"PK\x06\x07"
            or disk or central_disk or disk_count != count or count > MAX_ARCHIVE_MEMBERS
            or count == 65535 or size > 128 * 1024 or offset + size > marker
            or marker + 22 + comment != len(payload)):
        raise ParseError("下載的 Excel 壓縮檔目錄超過安全上限。")
    return zipfile.ZipFile(io.BytesIO(payload))

