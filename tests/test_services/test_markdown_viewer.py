import os
import pytest
from unittest.mock import patch, mock_open, MagicMock
from core.services.markdown_viewer import MarkdownViewerManager
import sys

@pytest.fixture
def manager():
    return MarkdownViewerManager(api_ref=MagicMock())

def test_select_directory_no_window(manager):
    with patch.dict('sys.modules', {'webview': MagicMock(windows=[])}):
        result = manager.select_directory()
        assert result['status'] == 'error'
        assert result['message'] == 'backend.md.no_window'

def test_select_directory_success(manager):
    mock_window = MagicMock()
    mock_window.create_file_dialog.return_value = ["/selected/path"]
    
    # Mocking webview.FOLDER_DIALOG
    mock_webview = MagicMock()
    mock_webview.windows = [mock_window]
    mock_webview.FOLDER_DIALOG = 2

    with patch.dict('sys.modules', {'webview': mock_webview}):
        result = manager.select_directory()
        assert result['status'] == 'success'
        assert result['data'] == "/selected/path"

def test_select_directory_cancelled(manager):
    mock_window = MagicMock()
    mock_window.create_file_dialog.return_value = None
    
    mock_webview = MagicMock()
    mock_webview.windows = [mock_window]
    mock_webview.FOLDER_DIALOG = 2

    with patch.dict('sys.modules', {'webview': mock_webview}):
        result = manager.select_directory()
        assert result['status'] == 'success'
        assert result['data'] is None

def test_get_markdown_tree_folder_not_found(manager):
    with patch('core.services.markdown_viewer.os.path.exists', return_value=False):
        result = manager.get_markdown_tree("/invalid")
        assert result['status'] == 'error'
        assert result['message'] == 'backend.md.folder_not_found'

def test_get_markdown_tree_success(manager):
    # Mock os.path.exists to always be true
    # Mock os.path.isdir to return True for /root and /root/subdir, False for files
    def mock_isdir(path):
        normalized = path.replace('\\', '/')
        return normalized in ['/root', '/root/subdir', '/root/.git']

    def mock_listdir(path):
        normalized = path.replace('\\', '/')
        if normalized == '/root':
            return ['file1.md', 'file2.txt', 'subdir', '.git']
        elif normalized == '/root/subdir':
            return ['subfile.md']
        return []

    with patch('core.services.markdown_viewer.os.path.exists', return_value=True), \
         patch('core.services.markdown_viewer.os.path.isdir', side_effect=mock_isdir), \
         patch('core.services.markdown_viewer.os.listdir', side_effect=mock_listdir):
         
        result = manager.get_markdown_tree("/root")
        assert result['status'] == 'success'
        assert len(result['data']) == 2
        
        # Directories first
        assert result['data'][0]['type'] == 'dir'
        assert result['data'][0]['name'] == 'subdir'
        assert len(result['data'][0]['children']) == 1
        assert result['data'][0]['children'][0]['name'] == 'subfile.md'
        
        # Files second
        assert result['data'][1]['type'] == 'file'
        assert result['data'][1]['name'] == 'file1.md'

def test_read_markdown_file_not_found(manager, tmp_path):
    manager.register_workspace_roots([str(tmp_path)])
    target = str(tmp_path / "invalid.md")
    with patch('core.services.markdown_viewer.os.path.exists', return_value=False):
        result = manager.read_markdown_file(target)
        assert result['status'] == 'error'
        assert result['message'] == 'backend.md.file_not_found'

def test_read_markdown_file_success(manager, tmp_path):
    manager.register_workspace_roots([str(tmp_path)])
    target = str(tmp_path / "valid.md")
    m_open = mock_open(read_data="# Hello World")
    with patch('core.services.markdown_viewer.os.path.exists', return_value=True), \
         patch('core.services.markdown_viewer.os.path.getsize', return_value=13), \
         patch('builtins.open', m_open):
        result = manager.read_markdown_file(target)
        assert result['status'] == 'success'
        assert result['data'] == "# Hello World"
        m_open.assert_called_once_with(target, 'r', encoding='utf-8', errors='replace')

def test_get_local_media_not_found(manager, tmp_path):
    manager.register_workspace_roots([str(tmp_path)])
    target = str(tmp_path / "invalid.png")
    with patch('core.services.markdown_viewer.os.path.exists', return_value=False):
        result = manager.get_local_media_base64(target)
        assert result['status'] == 'error'
        assert result['message'] == 'backend.md.media_not_found'

def test_get_local_media_success(manager, tmp_path):
    manager.register_workspace_roots([str(tmp_path)])
    target = str(tmp_path / "image.png")
    m_open = mock_open(read_data=b"image_data")
    with patch('core.services.markdown_viewer.os.path.exists', return_value=True), \
         patch('core.services.markdown_viewer.os.path.getsize', return_value=10), \
         patch('builtins.open', m_open), \
         patch('core.services.markdown_viewer.mimetypes.guess_type', return_value=("image/png", None)):
        result = manager.get_local_media_base64(target)
        assert result['status'] == 'success'
        assert result['data'] == "data:image/png;base64,aW1hZ2VfZGF0YQ=="
        m_open.assert_called_once_with(target, 'rb')

def test_select_directory_exception(manager):
    with patch('builtins.__import__', side_effect=Exception("Test Error")):
        result = manager.select_directory()
        assert result['status'] == 'error'
        assert result['message'] == 'backend.error.unexpected'

def test_get_markdown_tree_exception(manager):
    with patch('core.services.markdown_viewer.os.path.exists', side_effect=Exception("Test Error")):
        result = manager.get_markdown_tree("/root")
        assert result['status'] == 'error'
        assert result['message'] == 'backend.error.unexpected'

def test_build_tree_permission_error(manager):
    with patch('core.services.markdown_viewer.os.path.isdir', return_value=True), \
         patch('core.services.markdown_viewer.os.listdir', side_effect=PermissionError("Denied")):
        result = manager._build_tree("/root")
        assert result is None

def test_build_tree_empty_dir(manager):
    with patch('core.services.markdown_viewer.os.path.isdir', return_value=True), \
         patch('core.services.markdown_viewer.os.listdir', return_value=[]):
        result = manager._build_tree("/root")
        assert result is None

def test_get_markdown_tree_empty(manager):
    with patch('core.services.markdown_viewer.os.path.exists', return_value=True), \
         patch('core.services.markdown_viewer.os.path.isdir', return_value=True), \
         patch('core.services.markdown_viewer.MarkdownViewerManager._build_tree', return_value=None):
        result = manager.get_markdown_tree("/root")
        assert result['status'] == 'success'
        assert result['data'] == []

def test_read_markdown_file_exception(manager, tmp_path):
    manager.register_workspace_roots([str(tmp_path)])
    with patch('core.services.markdown_viewer.os.path.exists', side_effect=Exception("Test Error")):
        result = manager.read_markdown_file(str(tmp_path / "file.md"))
        assert result['status'] == 'error'
        assert result['message'] == 'backend.error.unexpected'

def test_get_local_media_base64_exception(manager, tmp_path):
    manager.register_workspace_roots([str(tmp_path)])
    with patch('core.services.markdown_viewer.os.path.exists', side_effect=Exception("Test Error")):
        result = manager.get_local_media_base64(str(tmp_path / "file.png"))
        assert result['status'] == 'error'
        assert result['message'] == 'backend.error.unexpected'

def test_get_local_media_base64_unknown_mime(manager, tmp_path):
    manager.register_workspace_roots([str(tmp_path)])
    target = str(tmp_path / "file.webp")
    m_open = mock_open(read_data=b"image_data")
    with patch('core.services.markdown_viewer.os.path.exists', return_value=True), \
         patch('core.services.markdown_viewer.os.path.getsize', return_value=10), \
         patch('builtins.open', m_open), \
         patch('core.services.markdown_viewer.mimetypes.guess_type', return_value=(None, None)):
        result = manager.get_local_media_base64(target)
        assert result['status'] == 'success'
        assert result['data'] == "data:application/octet-stream;base64,aW1hZ2VfZGF0YQ=="

def test_read_markdown_file_path_traversal_blocked(manager, tmp_path):
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    secret_file = tmp_path / "secret.md"
    secret_file.write_text("classified", encoding="utf-8")

    manager.current_root = str(docs_dir.resolve())
    result = manager.read_markdown_file(str(secret_file.resolve()))
    assert result['status'] == 'error'
    assert result['message'] == 'backend.error.path_traversal'

def test_get_local_media_path_traversal_blocked(manager, tmp_path):
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    secret_img = tmp_path / "secret.png"
    secret_img.write_bytes(b"image")

    manager.current_root = str(docs_dir.resolve())
    result = manager.get_local_media_base64(str(secret_img.resolve()))
    assert result['status'] == 'error'
    assert result['message'] == 'backend.error.path_traversal'

def test_register_workspace_roots_invalid(manager):
    result = manager.register_workspace_roots("not_a_list")
    assert result['status'] == 'error'
    assert result['message'] == 'backend.error.invalid_input'

def test_register_workspace_roots_success(manager, tmp_path):
    d1 = tmp_path / "docs"
    d1.mkdir()
    d2 = tmp_path / "spec"
    d2.mkdir()
    result = manager.register_workspace_roots([str(d1), str(d2), "nonexistent_dir"])
    assert result['status'] == 'success'
    assert len(result['data']) == 2
    assert str(d1.resolve()) in result['data']
    assert str(d2.resolve()) in result['data']

def test_get_multi_markdown_tree_invalid(manager):
    result = manager.get_multi_markdown_tree("invalid")
    assert result['status'] == 'error'
    assert result['message'] == 'backend.error.invalid_input'

def test_get_multi_markdown_tree_success(manager, tmp_path):
    d1 = tmp_path / "docs"
    d1.mkdir()
    (d1 / "guide.md").write_text("# Guide", encoding="utf-8")
    d2 = tmp_path / "spec"
    d2.mkdir()
    (d2 / "api.md").write_text("# API", encoding="utf-8")

    result = manager.get_multi_markdown_tree([str(d1), str(d2)])
    assert result['status'] == 'success'
    assert len(result['data']) == 2
    assert result['data'][0]['name'] == 'docs'
    assert result['data'][1]['name'] == 'spec'
    assert len(result['data'][0]['children']) == 1
    assert len(result['data'][1]['children']) == 1

def test_read_markdown_file_multi_root_security(manager, tmp_path):
    d1 = tmp_path / "docs"
    d1.mkdir()
    f1 = d1 / "doc1.md"
    f1.write_text("# Doc 1", encoding="utf-8")

    d2 = tmp_path / "spec"
    d2.mkdir()
    f2 = d2 / "spec1.md"
    f2.write_text("# Spec 1", encoding="utf-8")

    secret = tmp_path / "secret.md"
    secret.write_text("# Secret", encoding="utf-8")

    manager.register_workspace_roots([str(d1), str(d2)])

    # Both roots are allowed
    r1 = manager.read_markdown_file(str(f1))
    assert r1['status'] == 'success'
    assert r1['data'] == '# Doc 1'

    r2 = manager.read_markdown_file(str(f2))
    assert r2['status'] == 'success'
    assert r2['data'] == '# Spec 1'

    # Outside both roots is blocked
    r_secret = manager.read_markdown_file(str(secret))
    assert r_secret['status'] == 'error'
    assert r_secret['message'] == 'backend.error.path_traversal'


def test_read_markdown_file_fails_closed_when_roots_empty(manager, tmp_path):
    doc = tmp_path / "doc.md"
    doc.write_text("# Hello", encoding="utf-8")
    img = tmp_path / "pic.png"
    img.write_bytes(b"png")

    assert manager._is_safe_path(str(doc)) is False

    res_doc = manager.read_markdown_file(str(doc))
    assert res_doc['status'] == 'error'
    assert res_doc['message'] == 'backend.error.path_traversal'

    res_img = manager.get_local_media_base64(str(img))
    assert res_img['status'] == 'error'
    assert res_img['message'] == 'backend.error.path_traversal'


def test_read_markdown_file_rejects_non_markdown_and_oversized_file(manager, tmp_path):
    manager.register_workspace_roots([str(tmp_path)])

    bad_file = tmp_path / "script.py"
    bad_file.write_text("print('hi')", encoding="utf-8")
    res_bad = manager.read_markdown_file(str(bad_file))
    assert res_bad['status'] == 'error'
    assert res_bad['message'] == 'backend.error.invalid_input'

    upper_md = tmp_path / "README.MD"
    upper_md.write_text("# Upper", encoding="utf-8")
    res_upper = manager.read_markdown_file(str(upper_md))
    assert res_upper['status'] == 'success'
    assert res_upper['data'] == '# Upper'

    txt_file = tmp_path / "notes.txt"
    txt_file.write_text("plain text", encoding="utf-8")
    res_txt = manager.read_markdown_file(str(txt_file))
    assert res_txt['status'] == 'success'
    assert res_txt['data'] == 'plain text'

    big_file = tmp_path / "huge.markdown"
    big_file.write_text("# Big", encoding="utf-8")
    with patch('core.services.markdown_viewer.os.path.getsize', return_value=20 * 1024 * 1024 + 1):
        res_big = manager.read_markdown_file(str(big_file))
        assert res_big['status'] == 'error'
        assert res_big['message'] == 'backend.error.invalid_input'

    with patch('core.services.markdown_viewer.os.path.getsize', return_value=20 * 1024 * 1024):
        res_limit = manager.read_markdown_file(str(big_file))
        assert res_limit['status'] == 'success'
        assert res_limit['data'] == '# Big'


def test_get_local_media_base64_rejects_non_image_extension(manager, tmp_path):
    manager.register_workspace_roots([str(tmp_path)])

    bad_media = tmp_path / "secret.txt"
    bad_media.write_text("secret", encoding="utf-8")
    res_bad = manager.get_local_media_base64(str(bad_media))
    assert res_bad['status'] == 'error'
    assert res_bad['message'] == 'backend.error.invalid_input'

    valid_img = tmp_path / "photo.PNG"
    valid_img.write_bytes(b"img")
    res_ok = manager.get_local_media_base64(str(valid_img))
    assert res_ok['status'] == 'success'
    assert res_ok['data'].startswith("data:")

    with patch('core.services.markdown_viewer.os.path.getsize', return_value=20 * 1024 * 1024 + 1):
        res_big = manager.get_local_media_base64(str(valid_img))
        assert res_big['status'] == 'error'
        assert res_big['message'] == 'backend.error.invalid_input'



