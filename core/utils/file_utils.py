import os
import re
import sys
import json
import time
import stat
import shutil
import subprocess
import tempfile
import zipfile
import zlib
import tarfile
import urllib.request
import urllib.error
import urllib.parse
import concurrent.futures
import threading
from typing import Any, Callable, Dict, List, Optional, Tuple, Union
from core.utils.cancellation import OperationCancelledError
USER_AGENT_MOZILLA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
MSG_EXTRACTION_CANCELLED = "Operasi ekstraksi dibatalkan pengguna."
MSG_DOWNLOAD_CANCELLED = "Operasi unduhan dibatalkan pengguna."
_JSON_PATH_LOCKS = tuple(threading.Lock() for _ in range(64))


def _get_json_path_lock(file_path: str) -> threading.Lock:
    norm = os.path.normcase(os.path.abspath(file_path))
    return _JSON_PATH_LOCKS[zlib.crc32(norm.encode('utf-8', errors='replace')) % len(_JSON_PATH_LOCKS)]


def _read_json_once(file_path: str, default_type: type) -> Any:
    with open(file_path, 'r', encoding='utf-8-sig') as f:
        content = f.read().strip()
    if not content:
        return default_type()
    data = json.loads(content)
    return data if isinstance(data, default_type) else default_type()


def read_json(file_path: str, default_type: type = list) -> Any:
    """
    Membaca file JSON secara aman. Jika gagal, file tidak ada, atau isi file
    valid JSON tapi BUKAN bertipe `default_type` (mis. file berisi string/angka
    padahal caller mengharapkan dict/list), mengembalikan tipe default kosong.
    Ini mencegah caller yang memanggil `.get()`/iterasi langsung pada hasilnya
    (tanpa `isinstance` check sendiri) crash dengan AttributeError/TypeError
    saat file rusak atau berformat lama. Lihat docs/known_bugs.md.

    Args:
        file_path (str): Lokasi path absolut file JSON.
        default_type (type): Tipe data kembalian bawaan sekaligus tipe yang
            DIJAMIN dikembalikan (list atau dict).

    Returns:
        Any: Data JSON yang diparsing, selalu bertipe `default_type`.
    """
    if not file_path or not os.path.exists(file_path):
        return default_type()
    with _get_json_path_lock(file_path):
        for attempt in range(5):
            try:
                return _read_json_once(file_path, default_type)
            except PermissionError:
                if attempt >= 4:
                    return default_type()
                time.sleep(0.002 * (attempt + 1))
            except Exception:
                return default_type()
    return default_type()

def _replace_file_atomic(src_path: str, dst_path: str, max_attempts: int = 8) -> None:
    """Mengganti file tujuan secara atomik dengan retry singkat untuk sharing lock Windows."""
    for attempt in range(max_attempts):
        try:
            os.replace(src_path, dst_path)
            return
        except PermissionError:
            if attempt >= max_attempts - 1:
                raise
            time.sleep(0.002 * (attempt + 1))

def write_json(file_path: str, data: Any) -> bool:
    """
    Menyimpan data (list/dict) ke dalam format file JSON secara atomik.
    Serialisasi dilakukan terlebih dahulu sebelum menulis ke temp file di direktori
    yang sama, di-flush & fsync, lalu ditukar via os.replace agar pembaca konkuren
    tidak pernah melihat file kosong atau terpotong separuh.

    Args:
        file_path (str): Lokasi path absolut file JSON.
        data (Any): List/Dict yang akan disimpan.

    Returns:
        bool: True jika berhasil, False jika terjadi error.
    """
    tmp_path: Optional[str] = None
    try:
        payload = json.dumps(data, indent=4)
        abs_path = os.path.abspath(file_path)
        parent_dir = os.path.dirname(abs_path)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode='w',
            encoding='utf-8',
            dir=parent_dir,
            prefix='.tmp_',
            suffix='.json',
            delete=False,
        ) as tmp_file:
            tmp_path = tmp_file.name
            tmp_file.write(payload)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        with _get_json_path_lock(abs_path):
            _replace_file_atomic(tmp_path, abs_path)
        return True
    except Exception:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        return False

def fetch_github_releases(
    repo_slug: str,
    headers: Optional[dict] = None,
    timeout: int = 10
) -> Tuple[Optional[List[dict]], Optional[Exception]]:
    """
    Mengambil daftar rilis dari GitHub Releases API secara aman dan seragam.
    
    Args:
        repo_slug (str): Slug repositori (contoh: 'openziti/zrok' atau 'authntcG/vyloserve').
        headers (dict, optional): Custom headers tambahan jika ada.
        timeout (int): Timeout request dalam detik.
        
    Returns:
        Tuple[Optional[List[dict]], Optional[Exception]]:
            (list_releases, None) jika berhasil, atau (None, error) jika gagal (misal 403 rate limit).
    """
    req_headers = {'User-Agent': 'VyloServe'}
    if headers:
        req_headers.update(headers)
    clean_repo = repo_slug.strip().strip('/')
    url = f"https://api.github.com/repos/{clean_repo}/releases"
    req = urllib.request.Request(url, headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            data = json.loads(response.read().decode('utf-8'))
            if isinstance(data, list):
                return data, None
            return [], None
    except Exception as e:
        return None, e

def _extract_ini_value(raw_val: str, comment_chars: Tuple[str, ...]) -> str:
    val = raw_val
    for c in comment_chars:
        if c in val:
            val = val.split(c, 1)[0].strip()
    return val.strip("'\"")

def _parse_ini_line(line_str: str, key_map: Dict[str, str], comment_chars: Tuple[str, ...]) -> Optional[Tuple[str, str]]:
    if not line_str or any(line_str.startswith(c) for c in comment_chars):
        return None
    for k_file, k_dict in key_map.items():
        if line_str.startswith(k_file) and '=' in line_str:
            raw_val = line_str.split('=', 1)[1].strip()
            clean_val = _extract_ini_value(raw_val, comment_chars)
            return k_dict, clean_val
    return None

def parse_ini_key_values(
    file_path: str,
    key_map: Dict[str, str],
    comment_chars: Tuple[str, ...] = ('#', ';')
) -> Dict[str, str]:
    """
    Membaca dan mem-parsing nilai key=value dari file konfigurasi teks (MySQL / PostgreSQL / PHP INI).
    
    Args:
        file_path (str): Path ke file konfigurasi.
        key_map (dict): Mapping {kunci_di_file: kunci_hasil_dict}.
        comment_chars (tuple): Karakter penanda baris komentar.
        
    Returns:
        Dict[str, str]: Dictionary berisi nilai konfigurasi yang berhasil diekstrak.
    """
    if not os.path.exists(file_path):
        return {}
    results = {}
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                item = _parse_ini_line(line.strip(), key_map, comment_chars)
                if item:
                    results[item[0]] = item[1]
    except Exception:
        pass
    return results

def read_log_tail(file_path: str, max_lines: int = 300, chunk_size: int = 8192, max_retries: int = 3) -> str:
    """
    Membaca N baris terakhir sebuah file log tanpa memuat seluruh isi file ke memori --
    aman dipakai untuk file yang bisa tumbuh tanpa batas (mis. Apache `error_log`,
    `access_log`, native error log MySQL) yang tidak punya rotasi otomatis di aplikasi ini.
    Melakukan retry singkat kalau file sedang dikunci proses lain di Windows
    (PermissionError/OSError) alih-alih gagal diam-diam. Lihat docs/known_bugs.md #12
    untuk kasus lampau di mana error penguncian file Windows tertelan diam-diam.
    """
    if not os.path.exists(file_path):
        return ""

    last_error: Optional[Exception] = None
    for _ in range(max_retries):
        try:
            with open(file_path, 'rb') as f:
                f.seek(0, os.SEEK_END)
                remaining = f.tell()
                block = b''
                newline_count = 0

                while remaining > 0 and newline_count <= max_lines:
                    read_size = min(chunk_size, remaining)
                    remaining -= read_size
                    f.seek(remaining)
                    block = f.read(read_size) + block
                    newline_count = block.count(b'\n')

            text = block.decode('utf-8', errors='replace')
            return '\n'.join(text.splitlines()[-max_lines:])
        except OSError as e:
            last_error = e
            time.sleep(0.2)

    raise last_error

def read_new_lines(file_path: str, offset: int) -> Tuple[List[str], int]:
    """
    Membaca baris-baris BARU yang ditambahkan ke sebuah file sejak `offset` byte
    terakhir (gaya `tail -f`) -- dipakai untuk menyalurkan isi file log Apache/
    Database (error_log/access_log/db_startup.log/*.err) ke System Logs secara
    berkala lewat emit_log() (lihat ApacheManager/DatabaseManager.tail_new_logs()
    dan docs/backend_services.md §11.2).

    Kalau file lebih kecil dari `offset` sebelumnya (mis. db_startup.log ditulis
    ulang mode 'w' setiap start baru), offset direset ke 0 supaya tidak salah baca.
    Kalau file sedang terkunci proses lain, mengembalikan offset yang SAMA (bukan
    melempar error) -- pemanggil dipanggil berkala jadi otomatis dicoba lagi di
    polling berikutnya, tidak perlu retry sendiri di sini.

    Simplifikasi yang disengaja: baris dianggap "baru" berdasarkan pemisah baris
    di dalam potongan byte yang terbaca, tanpa buffering baris yang terpotong di
    tengah penulisan -- risiko ini diterima karena penulisan log per baris di
    Apache/MySQL pada praktiknya selalu ter-flush utuh, dan fitur ini murni untuk
    tampilan (bukan jalur data kritikal).
    """
    if not os.path.exists(file_path):
        return [], 0
    try:
        size = os.path.getsize(file_path)
        if size < offset:
            offset = 0
        if size <= offset:
            return [], offset
        with open(file_path, 'rb') as f:
            f.seek(offset)
            chunk = f.read()
    except OSError:
        return [], offset

    text = chunk.decode('utf-8', errors='replace')
    lines = [line for line in text.splitlines() if line.strip()]
    return lines, offset + len(chunk)

def _is_safe_extract_path(base_dir: str, member_name: str) -> bool:
    """
    Validasi bahwa path hasil ekstraksi sebuah member arsip tidak keluar dari
    direktori tujuan (mencegah 'zip slip' path traversal, mis. member bernama
    '../../evil.exe' atau path absolut). Lihat docs/known_bugs.md #4.
    """
    target_path = os.path.realpath(os.path.join(base_dir, member_name))
    base_dir_real = os.path.realpath(base_dir)
    return target_path == base_dir_real or target_path.startswith(base_dir_real + os.sep)

def _extract_zip(file_path: str, extract_to: str, progress_cb: Optional[Callable[[int, str], None]], cancel_check: Optional[Callable[[], bool]] = None):
    with zipfile.ZipFile(file_path, 'r') as zip_ref:
        members = zip_ref.infolist()

        for member in members:
            if not _is_safe_extract_path(extract_to, member.filename):
                raise RuntimeError(f"Arsip mengandung path tidak aman (path traversal): {member.filename}")

        total_files = len(members)
        last_percent = -1

        for index, member in enumerate(members):
            if cancel_check and cancel_check():
                raise OperationCancelledError(MSG_EXTRACTION_CANCELLED)
            zip_ref.extract(member, extract_to)

            if progress_cb and (index % 50 == 0 or index == total_files - 1):
                extract_percent = 65 + int((index / total_files) * 15)
                if extract_percent != last_percent:
                    progress_cb(extract_percent, "backend.common.extracting_files", {"index": index, "total": total_files})
                    last_percent = extract_percent

def _ensure_executable_permissions(target_dir: str):
    """
    Memastikan berkas di folder bin/ atau berkas executable mendapatkan izin 0o755
    pada platform Linux / macOS.
    """
    if sys.platform == 'win32' or not os.path.exists(target_dir):
        return
    for root, _, files in os.walk(target_dir):
        is_bin_folder = os.path.basename(root) == 'bin' or 'bin' in root.split(os.sep)
        for f in files:
            file_path = os.path.join(root, f)
            try:
                if is_bin_folder or '.' not in f or f.endswith(('.sh', '.bin', '.so')):
                    current_mode = os.stat(file_path).st_mode
                    os.chmod(file_path, current_mode | 0o755)  # NOSONAR python:S2612
            except Exception:
                pass

def _extract_tar_gz(file_path: str, extract_to: str, progress_cb: Optional[Callable[[int, str], None]], cancel_check: Optional[Callable[[], bool]] = None):
    tar_mode = 'r:gz' if file_path.endswith(('.tar.gz', '.tgz')) else 'r:*'
    with tarfile.open(file_path, tar_mode) as tar_ref:
        members = tar_ref.getmembers()

        for member in members:
            if not _is_safe_extract_path(extract_to, member.name):
                raise RuntimeError(f"Arsip mengandung path tidak aman (path traversal): {member.name}")

        if cancel_check:
            for member in members:
                if cancel_check():
                    raise OperationCancelledError(MSG_EXTRACTION_CANCELLED)
                tar_ref.extract(member, path=extract_to)
        else:
            tar_ref.extractall(extract_to, members=members)

        if progress_cb: progress_cb(80, "backend.common.extract_complete")

def _dispatch_extraction(file_path: str, extract_to: str, progress_cb, cancel_check):
    lower_path = file_path.lower()

    if lower_path.endswith('.zip'):
        try:
            _extract_zip(file_path, extract_to, progress_cb, cancel_check=cancel_check)
            return
        except zipfile.BadZipFile:
            if os.path.exists(file_path) and tarfile.is_tarfile(file_path):
                _extract_tar_gz(file_path, extract_to, progress_cb, cancel_check=cancel_check)
                return
            raise

    if lower_path.endswith(('.tar.gz', '.tgz', '.tar.xz', '.tar.bz2', '.tar')):
        _extract_tar_gz(file_path, extract_to, progress_cb, cancel_check=cancel_check)
        return

    if os.path.exists(file_path):
        if zipfile.is_zipfile(file_path):
            _extract_zip(file_path, extract_to, progress_cb, cancel_check=cancel_check)
        elif tarfile.is_tarfile(file_path):
            _extract_tar_gz(file_path, extract_to, progress_cb, cancel_check=cancel_check)

def extract_archive(file_path: str, extract_to: str, 
                    progress_cb: Optional[Callable[[int, str], None]] = None,
                    cancel_check: Optional[Callable[[], bool]] = None) -> bool:
    """
    Mengekstrak file Arsip (.zip, .tar.gz, .tgz, .tar.xz) secara universal dengan aman.
    Mendukung pelaporan progress persentase jika callback disertakan dan pembatalan operasi.
    
    Args:
        file_path (str): Path file arsip mentah.
        extract_to (str): Path direktori tujuan ekstraksi.
        progress_cb (Callable, optional): Fungsi callback untuk update UI (percent, text).
        cancel_check (Callable, optional): Callback pemeriksa sinyal pembatalan.
        
    Returns:
        bool: True jika ekstraksi sukses.
    """
    if cancel_check and cancel_check():
        raise OperationCancelledError(MSG_EXTRACTION_CANCELLED)

    try:
        _dispatch_extraction(file_path, extract_to, progress_cb, cancel_check)
        _ensure_executable_permissions(extract_to)
        return True
    except OperationCancelledError:
        raise
    except Exception as e:
        raise RuntimeError(f"Gagal mengekstrak arsip: {str(e)}")

def _download_chunk_worker(
    url: str,
    dest_path: str,
    start: int,
    end: int,
    total_size: int,
    lock: threading.Lock,
    shared_state: Dict[str, int],
    progress_cb: Optional[Callable[[int, str, Optional[dict]], None]],
    cancel_check: Optional[Callable[[], bool]] = None
):
    if cancel_check and cancel_check():
        raise OperationCancelledError(MSG_DOWNLOAD_CANCELLED)

    req_chunk = urllib.request.Request(url, headers={
        'User-Agent': USER_AGENT_MOZILLA,
        'Range': f'bytes={start}-{end}'
    })
    with urllib.request.urlopen(req_chunk, timeout=30) as res, open(dest_path, 'r+b') as f:
        f.seek(start)
        while True:
            if cancel_check and cancel_check():
                raise OperationCancelledError(MSG_DOWNLOAD_CANCELLED)
            chunk = res.read(32768)
            if not chunk:
                break
            f.write(chunk)
            with lock:
                shared_state["downloaded_bytes"] += len(chunk)
                dl_percent = int((shared_state["downloaded_bytes"] * 100) / total_size)
                overall_percent = 10 + int(dl_percent * 0.5)
                if progress_cb and overall_percent != shared_state["last_percent"] and overall_percent <= 60:
                    progress_cb(overall_percent, "backend.runtimes.downloading_multipart", {"percent": dl_percent})
                    shared_state["last_percent"] = overall_percent

def _download_multi_part(url, dest_path, total_size, progress_cb, log_cb, cancel_check: Optional[Callable[[], bool]] = None):
    if log_cb: log_cb("backend.runtimes.download_multipart_support", "success")
    num_connections = 8
    part_size = total_size // num_connections
    
    with open(dest_path, "wb") as f:
        f.seek(total_size - 1)
        f.write(b'\0')
        
    shared_state = {"downloaded_bytes": 0, "last_percent": -1}
    lock = threading.Lock()

    with concurrent.futures.ThreadPoolExecutor(max_workers=num_connections) as executor:
        futures = []
        for i in range(num_connections):
            start = i * part_size
            end = start + part_size - 1 if i < num_connections - 1 else total_size - 1
            futures.append(executor.submit(
                _download_chunk_worker, url, dest_path, start, end, total_size, lock, shared_state, progress_cb, cancel_check
            ))
        for future in concurrent.futures.as_completed(futures):
            future.result()

def _report_single_stream_progress(
    read_size: int,
    total_size: int,
    block_size: int,
    last_percent: int,
    progress_cb: Optional[Callable[[int, str, Optional[dict]], None]]
) -> int:
    if total_size > 0:
        dl_percent = int((read_size * 100) / total_size)
        overall_percent = 10 + int(dl_percent * 0.5)
        if progress_cb and overall_percent != last_percent and overall_percent <= 60:
            progress_cb(overall_percent, "backend.runtimes.downloading", {"percent": dl_percent})
            return overall_percent
    elif progress_cb and read_size % (1024 * 1024) < block_size:
        mb_downloaded = read_size / (1024 * 1024)
        progress_cb(35, "backend.runtimes.downloading_anonymous", {"mb": f"{mb_downloaded:.1f}"})
    return last_percent

def _download_single_stream(url, dest_path, total_size, progress_cb, log_cb, cancel_check: Optional[Callable[[], bool]] = None):
    if log_cb: log_cb("backend.runtimes.download_single_stream", "warn")
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT_MOZILLA})
    with urllib.request.urlopen(req, timeout=15) as response, open(dest_path, 'wb') as out_file:
        block_size = 32768
        read_size = 0
        last_percent = -1
        
        while True:
            if cancel_check and cancel_check():
                raise OperationCancelledError(MSG_DOWNLOAD_CANCELLED)
            buffer = response.read(block_size)
            if not buffer: break
            out_file.write(buffer)
            read_size += len(buffer)
            last_percent = _report_single_stream_progress(read_size, total_size, block_size, last_percent, progress_cb)

def download_advanced(url: str, dest_path: str, 
                      log_cb: Optional[Callable[[str, str], None]] = None, 
                      progress_cb: Optional[Callable[[int, str], None]] = None,
                      cancel_check: Optional[Callable[[], bool]] = None) -> bool:
    if cancel_check and cancel_check():
        raise OperationCancelledError(MSG_DOWNLOAD_CANCELLED)

    if log_cb: log_cb("backend.runtimes.checking_capabilities", "info")
    req = urllib.request.Request(url, method='HEAD', headers={'User-Agent': USER_AGENT_MOZILLA})
    
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            total_size = int(response.info().get('Content-Length', 0))
            accept_ranges = response.info().get('Accept-Ranges', 'none')
    except urllib.error.HTTPError as http_err:
        if http_err.code == 404: raise RuntimeError("File instalasi (404 Not Found) di server asal.")
        raise RuntimeError(f"Server mengembalikan kode error: {http_err.code}")
    except Exception:
        total_size = 0
        accept_ranges = 'none'

    if total_size > 0 and accept_ranges.lower() == 'bytes':
        _download_multi_part(url, dest_path, total_size, progress_cb, log_cb, cancel_check=cancel_check)
    else:
        _download_single_stream(url, dest_path, total_size, progress_cb, log_cb, cancel_check=cancel_check)
        
    return True

def _on_rm_error(func: Callable, path: str, _exc_info: Any) -> None:
    """
    Error handler untuk shutil.rmtree.
    Menghapus atribut read-only dan memberikan write permission pada file/folder
    sebelum mencoba menghapus kembali (menangani Windows WinError 5 dan Linux EACCES).
    """
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
        func(path)
    except Exception:
        pass

def safe_rmtree(target_path: str, force: bool = True) -> bool:
    """
    Menghapus direktori secara rekursif dan aman lintas platform.
    Menangani atribut read-only (Windows/POSIX), serta melakukan fallback eskalasi
    terkendali (pkexec di Linux) jika penghapusan terhalang kepemilikan asing (root/www-data).
    
    Args:
        target_path: Path absolut direktori yang akan dihapus.
        force: Jika True, mencoba eskalasi via pkexec di Linux jika normal removal gagal.
        
    Returns:
        bool: True jika target_path berhasil dihapus (atau memang tidak ada), False jika gagal.
    """
    if not target_path or not os.path.exists(target_path):
        return True
    
    try:
        shutil.rmtree(target_path, onerror=_on_rm_error)
    except Exception:
        pass

    if not os.path.exists(target_path):
        return True

    # Jika masih ada sisa file/direktori dan berjalan di Linux dengan flag force=True
    if sys.platform != 'win32' and force:
        pkexec = shutil.which("pkexec")
        if pkexec:
            try:
                res = subprocess.run([pkexec, "rm", "-rf", target_path], capture_output=True)
                if res.returncode == 0 and not os.path.exists(target_path):
                    return True
            except Exception:
                pass

    return not os.path.exists(target_path)

def _is_foreign_stat(st, target_uid: int, target_gid: int) -> bool:
    return st.st_uid != target_uid or st.st_gid != target_gid

def _check_walk_foreign_ownership(path: str, target_uid: int, target_gid: int) -> bool:
    for root, dirs, files in os.walk(path):
        st_root = os.stat(root)
        if _is_foreign_stat(st_root, target_uid, target_gid):
            return True
        for item in files + dirs:
            p = os.path.join(root, item)
            try:
                st = os.lstat(p)
                if _is_foreign_stat(st, target_uid, target_gid):
                    return True
            except OSError:
                pass
    return False

def _check_foreign_ownership(path: str, recursive: bool, target_uid: int, target_gid: int) -> bool:
    try:
        if not (os.path.isdir(path) and recursive):
            st = os.stat(path)
            return _is_foreign_stat(st, target_uid, target_gid)
        return _check_walk_foreign_ownership(path, target_uid, target_gid)
    except Exception:
        return True

def _chown_with_pkexec(path: str, recursive: bool, target_uid: int, target_gid: int) -> bool:
    pkexec = shutil.which("pkexec")
    if not pkexec:
        return False
    try:
        chown_cmd = (
            [pkexec, "chown", "-R", f"{target_uid}:{target_gid}", path]
            if recursive and os.path.isdir(path)
            else [pkexec, "chown", f"{target_uid}:{target_gid}", path]
        )
        res = subprocess.run(chown_cmd, capture_output=True)
        return res.returncode == 0
    except Exception:
        return False

def _try_chmod(path: str, mode: int) -> None:
    try:
        os.chmod(path, mode)  # NOSONAR python:S2612
    except OSError:
        pass

def _apply_recursive_chmod(path: str) -> None:
    for root, _, files in os.walk(path):
        _try_chmod(root, 0o775)
        for f in files:
            _try_chmod(os.path.join(root, f), 0o664)

def _apply_chmod_permissions(path: str, recursive: bool) -> bool:
    try:
        if os.path.isdir(path) and recursive:
            _apply_recursive_chmod(path)
        elif os.path.isdir(path):
            os.chmod(path, 0o775)  # NOSONAR python:S2612
        else:
            os.chmod(path, 0o664)  # NOSONAR python:S2612
        return True
    except Exception:
        return False

def fix_file_permissions(path: str, recursive: bool = True) -> bool:
    """
    Menormalkan kepemilikan dan hak akses file/direktori agar 100% dimiliki oleh
    user yang sedang aktif di Linux. Di Windows, fungsi ini mengembalikan True (no-op).
    
    Args:
        path: Path ke file atau direktori.
        recursive: Apakah penyesuaian hak akses dilakukan secara rekursif jika berupa direktori.
        
    Returns:
        bool: True jika berhasil atau di Windows, False jika gagal.
    """
    if sys.platform == 'win32' or not os.path.exists(path):
        return True

    try:
        target_uid = os.getuid()
        target_gid = os.getgid()
    except AttributeError:
        return True

    if _check_foreign_ownership(path, recursive, target_uid, target_gid):
        if not _chown_with_pkexec(path, recursive, target_uid, target_gid):
            return False

    return _apply_chmod_permissions(path, recursive)


def is_path_within(target_path: str, base_dir: str) -> bool:
    """
    Memvalidasi bahwa `target_path` berada di dalam `base_dir` setelah resolusi path.
    Menolak input non-string, kosong/whitespace, null byte, dan path beda drive.
    """
    if (
        not isinstance(target_path, str)
        or not isinstance(base_dir, str)
        or not target_path.strip()
        or not base_dir.strip()
        or "\x00" in target_path
        or "\x00" in base_dir
    ):
        return False

    try:
        real_base = os.path.realpath(base_dir)
        real_target = os.path.realpath(target_path)
        common = os.path.commonpath([real_base, real_target])
        return os.path.normcase(common) == os.path.normcase(real_base)
    except (ValueError, TypeError, OSError):
        return False


def _is_safe_join_part(part: Any) -> bool:
    if not isinstance(part, str) or not part.strip() or "\x00" in part:
        return False
    if os.path.isabs(part) or part.startswith(("/", "\\")):
        return False
    if os.path.splitdrive(part)[0]:
        return False
    segments = part.replace("\\", "/").split("/")
    return ".." not in segments


def safe_join_contained(base_dir: str, *parts: str) -> Optional[str]:
    """
    Menggabungkan `base_dir` dan `parts` secara aman serta menjamin hasilnya tetap
    berada di dalam `base_dir`. Mengembalikan `None` bila ada indikasi traversal atau input tidak valid.
    """
    if not isinstance(base_dir, str) or not base_dir.strip() or "\x00" in base_dir or not parts:
        return None
    if not all(_is_safe_join_part(part) for part in parts):
        return None

    try:
        candidate = os.path.realpath(os.path.join(base_dir, *parts))
    except (ValueError, TypeError, OSError):
        return None

    if not is_path_within(candidate, base_dir):
        return None
    return candidate


def validate_safe_identifier(value: str, pattern: str = r"^[a-zA-Z0-9._-]+$") -> bool:
    """
    Memvalidasi identifier (versi, nama engine, ID proyek) agar bebas karakter traversal
    dan hanya memuat karakter yang diizinkan oleh `pattern`.
    """
    if not isinstance(value, str) or not value:
        return False
    if value == "." or ".." in value or "/" in value or "\\" in value:
        return False
    if "\n" in value or "\r" in value or "\x00" in value:
        return False
    try:
        return re.fullmatch(pattern, value) is not None
    except re.error:
        return False


def validate_https_url(url: str, allowed_hosts: Optional[set[str]] = None) -> bool:
    """
    Memvalidasi bahwa URL menggunakan skema HTTPS dan (opsional) host-nya termasuk
    dalam `allowed_hosts` (pencocokan host case-insensitive).
    """
    if not isinstance(url, str) or not url.strip():
        return False
    if url != url.strip() or any(ord(ch) < 32 for ch in url):
        return False

    try:
        parsed = urllib.parse.urlparse(url)
    except ValueError:
        return False

    if parsed.scheme != "https" or not parsed.netloc or not parsed.hostname:
        return False

    if allowed_hosts is None:
        return True
    if not isinstance(allowed_hosts, (set, frozenset, list, tuple)):
        return False

    normalized_allowed = {host.lower() for host in allowed_hosts if isinstance(host, str)}
    return parsed.hostname.lower() in normalized_allowed
