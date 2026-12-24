"""Reads the original CDC survey file (BRFSS 2023).

The file is a SAS transport file with 350 columns. Only the needed columns
are read, straight from the zip, so it is never unpacked to disk (1.2 GB).
"""

import zipfile

import numpy as np
import pandas as pd

from . import common


DATA_FILE = common.DATA_DIR / "cdc_brfss_2023/LLCP2023XPT.zip"
DATA_SHA256 = (
    "d1ab80e4806a1d07bd3e40ec78c971ad9ff920f3ea5f6049780aeaa41ff31f43"
)
ROWS_AT_A_TIME = 20_000


def to_numbers(raw: np.ndarray) -> np.ndarray:
    """Convert SAS (IBM mainframe) numbers; missing values become NaN."""
    padded = np.zeros((len(raw), 8), np.uint8)
    padded[:, :raw.shape[1]] = raw
    whole = padded.copy().view(">u8")[:, 0].astype(np.uint64)
    fraction = (whole & np.uint64(0x00FFFFFFFFFFFFFF)).astype(float)
    exponent = (padded[:, 0] & 0x7F).astype(int) - 64
    values = fraction / 2.0 ** 56 * 16.0 ** exponent
    values[padded[:, 0] >= 0x80] *= -1
    # A missing value is a letter, "." or "_" followed by zeros.
    values[(fraction == 0) & (padded[:, 0] != 0)] = np.nan
    return values


def read_columns(wanted: list[str]) -> pd.DataFrame:
    common.check_file(DATA_FILE, DATA_SHA256)
    with zipfile.ZipFile(DATA_FILE) as archive:
        with archive.open(archive.namelist()[0]) as file:
            header = file.read(8 * 80)
            if b"NAMESTR HEADER RECORD" not in header[-80:]:
                raise SystemExit("STOPPED: unexpected file layout.")
            count = int(header[-80:][54:58])
            size = -(-count * 140 // 80) * 80       # filled up to 80 bytes
            table, places, row_size = file.read(size), {}, 0
            for i in range(count):
                item = table[i * 140:(i + 1) * 140]
                name = item[8:16].decode().strip()
                length = int.from_bytes(item[4:6], "big")
                start = int.from_bytes(item[84:88], "big")
                places[name] = (start, length)
                row_size = max(row_size, start + length)
            if b"OBS     HEADER RECORD" not in file.read(80):
                raise SystemExit("STOPPED: unexpected file layout.")

            parts, left = [], b""
            while block := file.read(row_size * ROWS_AT_A_TIME - len(left)):
                block = left + block
                rows = len(block) // row_size
                left = block[rows * row_size:]
                data = np.frombuffer(block, np.uint8, rows * row_size)
                data = data.reshape(rows, row_size)
                parts.append(np.column_stack([
                    to_numbers(data[:, places[n][0]:sum(places[n])])
                    for n in wanted]))
    return pd.DataFrame(np.concatenate(parts), columns=wanted)
