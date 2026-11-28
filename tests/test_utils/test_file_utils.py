import os
import json
import pytest
import urllib.error
from unittest.mock import patch, MagicMock, call
from core.utils.file_utils import (
    read_json,
    write_json,
    extract_archive,
    download_advanced,
    read_log_tail,
    read_new_lines,
    is_path_within,
    safe_join_contained,
    validate_safe_identifier,
    validate_https_url,
)

def test_read_json_file_not_exist(tmp_path):
    """Memastikan read_json mengembalikan tipe default (list/dict) jika file tidak ada."""
    fake_path = os.path.join(tmp_path, "missing.json")
    
    result_list = read_json(fake_path, list)
    assert result_list == []
    
    result_dict = read_json(fake_path, dict)
    assert result_dict == {}

def test_write_and_read_json(tmp_path):
    """Memastikan write_json dan read_json bekerja secara selaras."""
    test_file = os.path.join(tmp_path, "data.json")
    sample_data = [{"id": 1, "name": "VyloServe"}, {"id": 2, "name": "Test"}]
    
    # Menulis Data
    success = write_json(test_file, sample_data)
    assert success is True
    assert os.path.exists(test_file)
    
    # Membaca Data
    read_data = read_json(test_file, list)
    assert len(read_data) == 2
    assert read_data[0]["name"] == "VyloServe"

def test_read_json_invalid_format(tmp_path):
    """Memastikan sistem tidak crash jika file JSON korup/rusak."""
    test_file = os.path.join(tmp_path, "corrupt.json")
    with open(test_file, 'w', encoding='utf-8') as f:
        f.write("{ ini_bukan_json_valid : true ]")

    result = read_json(test_file, list)
    assert result == [] # Harusnya mengembalikan list kosong (fallback)

def test_read_json_returns_default_when_content_type_mismatches(tmp_path):
    """
    Regresi: file berisi JSON VALID tapi bukan tipe yang diminta (mis. string
    top-level padahal caller minta dict) harus jatuh ke default_type(), bukan
    meneruskan tipe asli mentah-mentah. Sebelum perbaikan ini, caller yang
    langsung memanggil .get()/iterasi pada hasil read_json() (tanpa isinstance
    check sendiri) crash dengan "'str' object has no attribute 'get'" saat
    dashboard.json/apache.json berisi nilai bukan-objek. Lihat docs/known_bugs.md.
    """
    string_file = os.path.join(tmp_path, "was_a_string.json")
    with open(string_file, 'w', encoding='utf-8') as f:
        json.dump("this is just a string, not an object", f)
    assert read_json(string_file, dict) == {}

    number_file = os.path.join(tmp_path, "was_a_number.json")
    with open(number_file, 'w', encoding='utf-8') as f:
        json.dump(42, f)
    assert read_json(number_file, dict) == {}

    dict_file = os.path.join(tmp_path, "was_a_dict.json")
    with open(dict_file, 'w', encoding='utf-8') as f:
        json.dump({"a": 1}, f)
    assert read_json(dict_file, list) == []

def test_read_json_empty_file_returns_default(tmp_path):
    """File ada tapi kosong (0 byte) -> harus mengembalikan default, bukan error JSONDecodeError."""
    test_file = os.path.join(tmp_path, "empty.json")
    with open(test_file, 'w', encoding='utf-8') as f:
        f.write("")
    assert read_json(test_file, list) == []
    assert read_json(test_file, dict) == {}

def test_write_json_returns_false_on_failure(tmp_path):
    """Jika penulisan gagal (mis. disk penuh/permission), harus return False, bukan melempar exception."""
    test_file = os.path.join(tmp_path, "data.json")
    with patch('core.utils.file_utils.tempfile.NamedTemporaryFile', side_effect=OSError("disk full")):
        assert write_json(test_file, {"a": 1}) is False

def test_read_log_tail_missing_file_returns_empty_string(tmp_path):
    """File log yang belum pernah ditulis (mis. service belum pernah start) harus mengembalikan string kosong, bukan error."""
    missing = os.path.join(tmp_path, "does_not_exist.log")
    assert read_log_tail(missing) == ""

def test_read_log_tail_returns_whole_content_when_smaller_than_limit(tmp_path):
    """File kecil (lebih sedikit baris dari batas) harus dikembalikan utuh."""
    log_file = os.path.join(tmp_path, "small.log")
    with open(log_file, 'w', encoding='utf-8') as f:
        f.write("line1\nline2\nline3")

    assert read_log_tail(log_file, max_lines=300) == "line1\nline2\nline3"

def test_read_log_tail_returns_only_last_n_lines_of_large_file(tmp_path):
    """
    File besar (lebih banyak baris dari batas) harus mengembalikan HANYA N baris
    terakhir, tanpa memuat seluruh isi file ke memori -- ini fungsi inti yang membuat
    fitur ini aman dipakai untuk log yang tidak dibatasi ukurannya (mis. Apache error_log).
    """
    log_file = os.path.join(tmp_path, "large.log")
    with open(log_file, 'w', encoding='utf-8') as f:
        f.write('\n'.join(f"line-{i}" for i in range(1000)))

    result = read_log_tail(log_file, max_lines=5, chunk_size=64)
    lines = result.splitlines()
    assert lines == [f"line-{i}" for i in range(995, 1000)]

def test_read_log_tail_retries_on_windows_permission_error_then_succeeds(tmp_path):
    """
    Simulasi file terkunci sesaat oleh proses lain di Windows (mis. Apache/MySQL sedang
    menulis) -- harus retry, bukan langsung gagal/silently swallow. Lihat docs/known_bugs.md #12.
    """
    log_file = os.path.join(tmp_path, "locked.log")
    with open(log_file, 'w', encoding='utf-8') as f:
        f.write("recovered content")

    real_open = open
    call_count = {"n": 0}

    def flaky_open(path, mode='r', *args, **kwargs):
        if path == log_file and 'b' in mode:
            call_count["n"] += 1
            if call_count["n"] == 1:
                raise PermissionError("used by another process")
        return real_open(path, mode, *args, **kwargs)

    with patch('builtins.open', side_effect=flaky_open), patch('core.utils.file_utils.time.sleep'):
        result = read_log_tail(log_file)

    assert result == "recovered content"
    assert call_count["n"] == 2

def test_read_log_tail_raises_after_exhausting_retries(tmp_path):
    """Kalau file tetap terkunci setelah semua retry, error harus diteruskan (bukan ditelan diam-diam)."""
    log_file = os.path.join(tmp_path, "always_locked.log")
    with open(log_file, 'w', encoding='utf-8') as f:
        f.write("content")

    with patch('builtins.open', side_effect=PermissionError("used by another process")), \
         patch('core.utils.file_utils.time.sleep'):
        with pytest.raises(PermissionError):
            read_log_tail(log_file, max_retries=2)

def test_read_new_lines_missing_file_returns_empty(tmp_path):
    missing = os.path.join(tmp_path, "missing.log")
    lines, offset = read_new_lines(missing, 0)
    assert lines == []
    assert offset == 0

def test_read_new_lines_returns_new_content_and_advances_offset(tmp_path):
    log_file = os.path.join(tmp_path, "app.log")
    with open(log_file, 'w', encoding='utf-8') as f:
        f.write("line1\nline2\n")
    offset_after_first = os.path.getsize(log_file)

    with open(log_file, 'a', encoding='utf-8') as f:
        f.write("line3\nline4\n")

    lines, new_offset = read_new_lines(log_file, offset_after_first)

    assert lines == ["line3", "line4"]
    assert new_offset == os.path.getsize(log_file)

def test_read_new_lines_no_new_content_returns_empty_and_unchanged_offset(tmp_path):
    log_file = os.path.join(tmp_path, "app.log")
    with open(log_file, 'w', encoding='utf-8') as f:
        f.write("line1\n")
    offset = os.path.getsize(log_file)

    lines, new_offset = read_new_lines(log_file, offset)

    assert lines == []
    assert new_offset == offset

def test_read_new_lines_resets_offset_when_file_shrinks(tmp_path):
    """
    File yang ditulis ulang mode 'w' setiap start baru (mis. db_startup.log)
    harus dibaca ulang dari awal, bukan salah baca / offset-nya melewati akhir file.
    """
    log_file = os.path.join(tmp_path, "db_startup.log")
    with open(log_file, 'w', encoding='utf-8') as f:
        f.write("a much longer previous startup log line than the next one\n")
    stale_offset = os.path.getsize(log_file)

    with open(log_file, 'w', encoding='utf-8') as f:
        f.write("short\n")

    lines, new_offset = read_new_lines(log_file, stale_offset)

    assert lines == ["short"]
    assert new_offset == os.path.getsize(log_file)

def test_read_new_lines_skips_blank_lines(tmp_path):
    log_file = os.path.join(tmp_path, "app.log")
    with open(log_file, 'w', encoding='utf-8') as f:
        f.write("real line\n\n   \nanother line\n")

    lines, _ = read_new_lines(log_file, 0)

    assert lines == ["real line", "another line"]

def test_read_new_lines_returns_same_offset_when_file_is_locked(tmp_path):
    """
    Kalau file sedang dikunci proses lain (mis. Apache/MySQL sedang menulis) saat
    dibaca, harus mengembalikan offset yang SAMA (dicoba lagi di polling
    berikutnya oleh pemanggil), bukan melempar exception.
    """
    log_file = os.path.join(tmp_path, "locked.log")
    with open(log_file, 'w', encoding='utf-8') as f:
        f.write("content\n")

    with patch('builtins.open', side_effect=PermissionError("used by another process")):
        lines, offset = read_new_lines(log_file, 0)

    assert lines == []
    assert offset == 0

@patch('core.utils.file_utils.zipfile.ZipFile')
def test_extract_archive_zip(mock_zipfile):
    """Test extracting a zip archive."""
    mock_zip_instance = MagicMock()
    mock_zipfile.return_value.__enter__.return_value = mock_zip_instance

    member1 = MagicMock(filename='file1.txt')
    member2 = MagicMock(filename='file2.txt')
    mock_zip_instance.infolist.return_value = [member1, member2]

    progress_mock = MagicMock()

    success = extract_archive('test.zip', '/dest', progress_mock)

    assert success is True
    assert mock_zip_instance.extract.call_count == 2
    mock_zip_instance.extract.assert_any_call(member1, '/dest')
    mock_zip_instance.extract.assert_any_call(member2, '/dest')
    progress_mock.assert_called()

@patch('core.utils.file_utils.zipfile.ZipFile')
def test_extract_archive_zip_blocks_path_traversal(mock_zipfile):
    """Security path: member arsip dengan path traversal (zip slip) harus ditolak, bukan diekstrak diam-diam."""
    mock_zip_instance = MagicMock()
    mock_zipfile.return_value.__enter__.return_value = mock_zip_instance

    malicious_member = MagicMock(filename='../../evil.exe')
    mock_zip_instance.infolist.return_value = [malicious_member]

    with pytest.raises(RuntimeError):
        extract_archive('test.zip', '/dest')

    mock_zip_instance.extract.assert_not_called()

@patch('core.utils.file_utils.tarfile.open')
def test_extract_archive_tar_gz(mock_tarfile):
    """Test extracting a tar.gz archive."""
    mock_tar_instance = MagicMock()
    mock_tarfile.return_value.__enter__.return_value = mock_tar_instance
    mock_tar_instance.getmembers.return_value = []

    progress_mock = MagicMock()
    success = extract_archive('test.tar.gz', '/dest', progress_mock)

    assert success is True
    mock_tar_instance.extractall.assert_called_once_with('/dest', members=[])
    progress_mock.assert_called_once_with(80, "backend.common.extract_complete")

@patch('core.utils.file_utils.tarfile.open')
def test_extract_archive_tar_gz_blocks_path_traversal(mock_tarfile):
    """Security path: member tar.gz dengan path traversal (zip slip) harus ditolak."""
    mock_tar_instance = MagicMock()
    mock_tarfile.return_value.__enter__.return_value = mock_tar_instance

    malicious_member = MagicMock(name='../../evil.sh')
    malicious_member.name = '../../evil.sh'
    mock_tar_instance.getmembers.return_value = [malicious_member]

    with pytest.raises(RuntimeError):
        extract_archive('test.tar.gz', '/dest')

    mock_tar_instance.extractall.assert_not_called()

def test_extract_archive_invalid_extension():
    """Test that extract_archive ignores unknown extensions and returns True."""
    success = extract_archive('test.rar', '/dest')
    assert success is True

@patch('core.utils.file_utils.zipfile.ZipFile')
def test_extract_archive_cancelled_raises_operation_cancelled(mock_zipfile):
    """Test extract_archive aborts and raises OperationCancelledError when cancel_check returns True."""
    from core.utils.cancellation import OperationCancelledError
    mock_zip_instance = MagicMock()
    mock_zipfile.return_value.__enter__.return_value = mock_zip_instance
    mock_zip_instance.infolist.return_value = [MagicMock(filename='file1.txt')]

    with pytest.raises(OperationCancelledError):
        extract_archive('test.zip', '/dest', cancel_check=lambda: True)

def test_download_advanced_cancelled_raises_operation_cancelled(tmp_path):
    """Test download_advanced aborts and raises OperationCancelledError when cancel_check returns True."""
    from core.utils.cancellation import OperationCancelledError
    dest = str(tmp_path / 'out.zip')
    with pytest.raises(OperationCancelledError):
        download_advanced('http://example.com/file.zip', dest, cancel_check=lambda: True)

@patch('core.utils.file_utils.urllib.request.urlopen')
def test_download_advanced_single_stream(mock_urlopen, tmp_path):
    """Test download_advanced falling back to single stream."""
    mock_response = MagicMock()
    mock_response.info.return_value.get.side_effect = lambda key, default=None: '100' if key == 'Content-Length' else 'none'
    mock_urlopen.return_value.__enter__.return_value = mock_response
    
    dest_path = os.path.join(tmp_path, "downloaded.bin")
    mock_response.read.side_effect = [b'data1', b'data2', b'']
    
    progress_mock = MagicMock()
    log_mock = MagicMock()
    
    success = download_advanced('http://example.com/file.zip', dest_path, log_mock, progress_mock)
    
    assert success is True
    assert os.path.exists(dest_path)
    with open(dest_path, 'rb') as f:
        assert f.read() == b'data1data2'
        
    log_mock.assert_any_call("backend.runtimes.checking_capabilities", "info")
    log_mock.assert_any_call("backend.runtimes.download_single_stream", "warn")

@patch('core.utils.file_utils.urllib.request.urlopen')
def test_download_advanced_multi_part(mock_urlopen, tmp_path):
    """Test download_advanced using multi-part download."""
    mock_response = MagicMock()
    mock_response.info.return_value.get.side_effect = lambda key, default=None: '100' if key == 'Content-Length' else 'bytes'
    mock_response.read.side_effect = [b'chunk', b''] * 8
    mock_urlopen.return_value.__enter__.return_value = mock_response
    
    dest_path = os.path.join(tmp_path, "downloaded.bin")
    
    progress_mock = MagicMock()
    log_mock = MagicMock()
    
    success = download_advanced('http://example.com/file.zip', dest_path, log_mock, progress_mock)
    
    assert success is True
    assert os.path.exists(dest_path)
    assert os.path.getsize(dest_path) == 100
    log_mock.assert_any_call("backend.runtimes.download_multipart_support", "success")

@patch('core.utils.file_utils.urllib.request.urlopen')
def test_download_advanced_404(mock_urlopen):
    """Test download_advanced raising runtime error on 404."""
    mock_urlopen.side_effect = urllib.error.HTTPError('url', 404, 'Not Found', {}, None)

    with pytest.raises(RuntimeError, match="404 Not Found"):
        download_advanced('http://example.com/file.zip', '/dest')

@patch('core.utils.file_utils.urllib.request.urlopen')
def test_download_advanced_non_404_http_error(mock_urlopen):
    """Error HTTP selain 404 (mis. 500) harus tetap dilempar sebagai RuntimeError dengan kode aslinya."""
    mock_urlopen.side_effect = urllib.error.HTTPError('url', 500, 'Server Error', {}, None)

    with pytest.raises(RuntimeError, match="kode error: 500"):
        download_advanced('http://example.com/file.zip', '/dest')

@patch('core.utils.file_utils.urllib.request.urlopen')
def test_download_advanced_head_check_failure_falls_back_to_unknown_size(mock_urlopen, tmp_path):
    """
    Jika HEAD request gagal dengan error umum (bukan HTTPError, mis. server tidak
    mendukung HEAD), total_size dianggap 0 dan tetap lanjut download via single-stream
    tanpa progress berbasis persentase (karena ukuran file tidak diketahui).
    """
    mock_get_response = MagicMock()
    mock_get_response.read.side_effect = [b'x' * (1024 * 1024), b'']  # persis 1 MB lalu selesai

    def urlopen_side_effect(req, timeout=None):
        if req.get_method() == 'HEAD':
            raise OSError("HEAD not supported by server")
        cm = MagicMock()
        cm.__enter__.return_value = mock_get_response
        return cm

    mock_urlopen.side_effect = urlopen_side_effect

    dest_path = os.path.join(tmp_path, "downloaded.bin")
    progress_mock = MagicMock()

    success = download_advanced('http://example.com/file.zip', dest_path, progress_cb=progress_mock)

    assert success is True
    progress_mock.assert_any_call(35, "backend.runtimes.downloading_anonymous", {"mb": "1.0"})


# ==========================================
# TESTS FOR GITHUB RELEASES & INI PARSER HELPERS
# ==========================================

def test_fetch_github_releases_success():
    from core.utils.file_utils import fetch_github_releases
    mock_resp = MagicMock()
    mock_resp.read.return_value = json.dumps([{"tag_name": "v1.0.0", "name": "Release 1.0"}]).encode('utf-8')
    cm = MagicMock()
    cm.__enter__.return_value = mock_resp

    with patch('core.utils.file_utils.urllib.request.urlopen', return_value=cm):
        releases, err = fetch_github_releases("openziti/zrok")
        assert err is None
        assert isinstance(releases, list)
        assert len(releases) == 1
        assert releases[0]["tag_name"] == "v1.0.0"


def test_fetch_github_releases_rate_limit_403():
    from core.utils.file_utils import fetch_github_releases
    http_err = urllib.error.HTTPError("https://api.github.com/...", 403, "Rate limit exceeded", {}, None)

    with patch('core.utils.file_utils.urllib.request.urlopen', side_effect=http_err):
        releases, err = fetch_github_releases("cloudflare/cloudflared")
        assert releases is None
        assert isinstance(err, urllib.error.HTTPError)
        assert err.code == 403


def test_fetch_github_releases_network_error():
    from core.utils.file_utils import fetch_github_releases
    with patch('core.utils.file_utils.urllib.request.urlopen', side_effect=OSError("Network unreachable")):
        releases, err = fetch_github_releases("authntcG/vyloserve")
        assert releases is None
        assert isinstance(err, OSError)


def test_parse_ini_key_values_extracts_mapped_keys(tmp_path):
    from core.utils.file_utils import parse_ini_key_values
    conf_file = os.path.join(tmp_path, "my.cnf")
    with open(conf_file, 'w', encoding='utf-8') as f:
        f.write(
            "# MySQL Configuration\n"
            "bind-address = 127.0.0.1 # local bind\n"
            "; another comment\n"
            "max_connections = 150\n"
            "character-set-server = 'utf8mb4'\n"
            "unrelated_key = ignored\n"
        )

    key_map = {
        'bind-address': 'bind_address',
        'max_connections': 'max_connections',
        'character-set-server': 'charset'
    }

    parsed = parse_ini_key_values(conf_file, key_map)
    assert parsed["bind_address"] == "127.0.0.1"
    assert parsed["max_connections"] == "150"
    assert parsed["charset"] == "utf8mb4"
    assert "unrelated_key" not in parsed


def test_parse_ini_key_values_missing_file():
    from core.utils.file_utils import parse_ini_key_values
    assert parse_ini_key_values("non_existent_file.ini", {"key": "val"}) == {}


def test_safe_rmtree_happy_path(tmp_path):
    from core.utils.file_utils import safe_rmtree
    target = tmp_path / "subfolder"
    target.mkdir()
    (target / "file.txt").write_text("hello")
    assert target.exists()

    success = safe_rmtree(str(target))
    assert success is True
    assert not target.exists()


def test_safe_rmtree_non_existent():
    from core.utils.file_utils import safe_rmtree
    assert safe_rmtree("/path/that/definitely/does/not/exist_12345") is True
    assert safe_rmtree("") is True


def test_safe_rmtree_read_only_files(tmp_path):
    import stat
    from core.utils.file_utils import safe_rmtree
    target = tmp_path / "readonly_dir"
    target.mkdir()
    ro_file = target / "locked.txt"
    ro_file.write_text("protected")
    # Make file read-only
    os.chmod(str(ro_file), stat.S_IREAD)

    success = safe_rmtree(str(target))
    assert success is True
    assert not target.exists()


def test_safe_rmtree_linux_pkexec_fallback(tmp_path):
    from core.utils.file_utils import safe_rmtree
    target = tmp_path / "stubborn_dir"
    target.mkdir()

    with patch('sys.platform', 'linux'):
        with patch('shutil.rmtree') as mock_rm:
            # Simulate shutil.rmtree failing to remove directory
            mock_rm.side_effect = PermissionError("Access denied")
            with patch('shutil.which', return_value='/usr/bin/pkexec'):
                with patch('subprocess.run') as mock_sub:
                    mock_sub.return_value = MagicMock(return_code=0)
                    with patch('os.path.exists', side_effect=[True, True, False]):
                        res = safe_rmtree(str(target), force=True)
                        assert res is True
                        mock_sub.assert_called_once()
                        assert mock_sub.call_args[0][0][:3] == ['/usr/bin/pkexec', 'rm', '-rf']


def test_fix_file_permissions_windows():
    from core.utils.file_utils import fix_file_permissions
    with patch('sys.platform', 'win32'):
        assert fix_file_permissions('/any/path') is True


def test_fix_file_permissions_linux_native(tmp_path):
    import stat
    from core.utils.file_utils import fix_file_permissions
    proj_dir = tmp_path / "test_project"
    proj_dir.mkdir()
    sub_file = proj_dir / "index.php"
    sub_file.write_text("<?php echo 1;")

    with patch('sys.platform', 'linux'):
        with patch('os.getuid', return_value=1000, create=True):
            with patch('os.getgid', return_value=1000, create=True):
                # When stats match, no pkexec needed
                mock_stat = MagicMock(st_uid=1000, st_gid=1000, st_mode=stat.S_IFDIR | 0o755)
                with patch('os.stat', return_value=mock_stat):
                    with patch('os.lstat', return_value=mock_stat):
                        res = fix_file_permissions(str(proj_dir), recursive=True)
                        assert res is True


def test_fix_file_permissions_linux_foreign_ownership_calls_pkexec(tmp_path):
    import stat
    from core.utils.file_utils import fix_file_permissions
    proj_dir = tmp_path / "foreign_project"
    proj_dir.mkdir()

    with patch('sys.platform', 'linux'):
        with patch('os.getuid', return_value=1000, create=True):
            with patch('os.getgid', return_value=1000, create=True):
                mock_stat = MagicMock(st_uid=33, st_gid=33, st_mode=stat.S_IFDIR | 0o755)  # www-data
                with patch('os.stat', return_value=mock_stat):
                    with patch('shutil.which', return_value='/usr/bin/pkexec'):
                        with patch('subprocess.run') as mock_sub:
                            mock_sub.return_value = MagicMock(returncode=0)
                            res = fix_file_permissions(str(proj_dir), recursive=True)
                            assert res is True
                            mock_sub.assert_called_once()
                            assert mock_sub.call_args[0][0][:4] == ['/usr/bin/pkexec', 'chown', '-R', '1000:1000']


# ==========================================
# TESTS FOR PATH CONTAINMENT & INPUT VALIDATION HELPERS
# ==========================================

def test_is_path_within_rejects_sibling_prefix_and_cross_drive(tmp_path):
    base = tmp_path / "data"
    sibling = tmp_path / "data_evil" / "secret.json"
    base.mkdir()
    sibling.parent.mkdir()
    assert is_path_within(str(base / "projects.json"), str(base)) is True
    assert is_path_within(str(base), str(base)) is True
    assert is_path_within(str(sibling), str(base)) is False
    assert is_path_within("Z:\\other\\file.txt", str(base)) is False


def test_is_path_within_rejects_empty_non_string_and_null_byte(tmp_path):
    base = str(tmp_path)
    assert is_path_within("", base) is False
    assert is_path_within(base, "") is False
    assert is_path_within("   ", base) is False
    assert is_path_within(None, base) is False  # type: ignore[arg-type]
    assert is_path_within(base, None) is False  # type: ignore[arg-type]
    assert is_path_within(os.path.join(base, "bad\x00file"), base) is False


def test_safe_join_contained_rejects_empty_and_traversal(tmp_path):
    assert safe_join_contained(str(tmp_path), "") is None
    assert safe_join_contained(str(tmp_path), "   ") is None
    assert safe_join_contained(str(tmp_path)) is None
    assert safe_join_contained("", "8.3.1") is None
    assert safe_join_contained(str(tmp_path), "../outside") is None
    assert safe_join_contained(str(tmp_path), "sub", "..", "..", "outside") is None
    assert safe_join_contained(str(tmp_path), "..\\outside") is None
    assert safe_join_contained(str(tmp_path), "/etc/passwd") is None
    assert safe_join_contained(str(tmp_path), "C:\\Windows\\System32") is None
    assert safe_join_contained(str(tmp_path), "bad\x00part") is None
    assert safe_join_contained(str(tmp_path), "8.3.1") == os.path.realpath(str(tmp_path / "8.3.1"))
    assert safe_join_contained(str(tmp_path), "sub", "file.txt") == os.path.realpath(str(tmp_path / "sub" / "file.txt"))


def test_validate_safe_identifier_and_https_url():
    assert validate_safe_identifier("8.3.1-nts") is True
    assert validate_safe_identifier("php_8.2") is True
    assert validate_safe_identifier("") is False
    assert validate_safe_identifier(".") is False
    assert validate_safe_identifier("..") is False
    assert validate_safe_identifier("../apache") is False
    assert validate_safe_identifier("a\\b") is False
    assert validate_safe_identifier("a/b") is False
    assert validate_safe_identifier("a..b") is False
    assert validate_safe_identifier("valid\n") is False
    assert validate_safe_identifier(123) is False  # type: ignore[arg-type]

    assert validate_https_url("https://github.com/org/repo/releases/download/v1/app.exe", {"github.com"}) is True
    assert validate_https_url("https://GitHub.com/org/repo", {"github.com"}) is True
    assert validate_https_url("https://example.com/file.zip") is True
    assert validate_https_url("https://evil.com/app.exe", {"github.com"}) is False
    assert validate_https_url("https://github.com/app.exe", set()) is False
    assert validate_https_url("http://github.com/app.exe", {"github.com"}) is False
    assert validate_https_url("file:///etc/passwd", {"github.com"}) is False
    assert validate_https_url("", {"github.com"}) is False
    assert validate_https_url(" https://github.com/app.exe", {"github.com"}) is False
    assert validate_https_url(None) is False  # type: ignore[arg-type]


def test_write_json_atomic_uses_same_dir_temp_file_and_os_replace(tmp_path):
    """write_json harus menulis ke temp file di direktori yang sama, fsync, lalu os.replace secara atomik."""
    import tempfile as real_tempfile

    target = str(tmp_path / "nested" / "config.json")
    expected_dir = os.path.dirname(os.path.abspath(target))

    with patch("core.utils.file_utils.tempfile.NamedTemporaryFile", wraps=real_tempfile.NamedTemporaryFile) as mock_tmp, \
         patch("core.utils.file_utils.os.fsync", wraps=os.fsync) as mock_fsync, \
         patch("core.utils.file_utils.os.replace", wraps=os.replace) as mock_replace:
        ok = write_json(target, {"port": 8080})

    assert ok is True
    assert read_json(target, dict) == {"port": 8080}
    mock_tmp.assert_called_once()
    tmp_kwargs = mock_tmp.call_args.kwargs
    assert tmp_kwargs["dir"] == expected_dir
    assert tmp_kwargs["delete"] is False
    mock_fsync.assert_called_once()
    mock_replace.assert_called_once()
    src_tmp, dst_target = mock_replace.call_args[0]
    assert os.path.dirname(src_tmp) == expected_dir
    assert dst_target == os.path.abspath(target)
    assert not os.path.exists(src_tmp)


def test_write_json_atomic_preserves_target_on_serialization_and_replace_error(tmp_path):
    """Jika serialisasi atau os.replace gagal, file target tidak boleh terpotong/hilang dan temp file harus dibersihkan."""
    target = str(tmp_path / "state.json")
    assert write_json(target, {"stable": True}) is True

    # Non-serializable payload must never truncate target or leave temp files
    assert write_json(target, {"bad": object()}) is False
    assert read_json(target, dict) == {"stable": True}
    assert os.listdir(tmp_path) == ["state.json"]

    # os.replace error must preserve target and clean up temp file
    with patch("core.utils.file_utils.os.replace", side_effect=OSError("replace failed")):
        assert write_json(target, {"stable": False}) is False
    assert read_json(target, dict) == {"stable": True}
    assert os.listdir(tmp_path) == ["state.json"]


def test_write_json_atomic_concurrent_read_write_never_returns_empty(tmp_path):
    """Concurrent write_json + read_json di bawah beban multi-thread tidak boleh membaca JSON kosong/parsial."""
    import threading

    target = str(tmp_path / "concurrent.json")
    initial = [{"id": 0, "payload": "x" * 4096}]
    assert write_json(target, initial) is True

    stop_event = threading.Event()
    read_anomalies = []
    write_failures = []
    read_count = 0

    def writer():
        for i in range(1, 80):
            ok = write_json(target, [{"id": i, "payload": "x" * 4096}])
            if not ok:
                write_failures.append(i)
        stop_event.set()

    def reader():
        nonlocal read_count
        while not stop_event.is_set():
            data = read_json(target, list)
            read_count += 1
            if not data or not isinstance(data[0], dict) or "id" not in data[0]:
                read_anomalies.append(data)

    readers = [threading.Thread(target=reader) for _ in range(2)]
    writer_thread = threading.Thread(target=writer)
    for r in readers:
        r.start()
    writer_thread.start()
    writer_thread.join(timeout=10)
    stop_event.set()
    for r in readers:
        r.join(timeout=5)

    assert not write_failures, f"Concurrent write_json failures: {write_failures}"
    assert read_count > 0
    assert not read_anomalies, f"Observed empty/partial JSON reads: {read_anomalies[:5]}"

