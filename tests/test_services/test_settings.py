import os
import pytest
from unittest.mock import patch, MagicMock

from core.services.settings import SettingsManager

@pytest.fixture
def settings_manager(mock_api, tmp_path):
    """Fixture to create a SettingsManager instance with a temporary root directory."""
    with patch('core.services.settings.get_project_root', return_value=str(tmp_path)):
        manager = SettingsManager(mock_api)
        # Ensure the data directory exists since file_utils might expect it
        os.makedirs(manager.data_dir, exist_ok=True)
        return manager

def test_get_settings_default(settings_manager):
    """Test get_settings when the settings file does not exist."""
    res = settings_manager.get_settings()
    assert res['status'] == 'success'
    assert res['data']['language'] == 'en'
    assert res['data']['default_apache_install_location'] == ''
    assert res['data']['system_log_levels'] is None
    assert res['data']['system_log_sources'] is None
    assert res['data']['enable_desktop_notifications'] is True
    assert res['data']['window_maximized'] is False

def test_save_settings_preserves_an_explicitly_empty_list_distinct_from_never_customized(settings_manager):
    """
    Regresi: 'system_log_levels'/'system_log_sources' TIDAK BOLEH pakai array kosong ([])
    sebagai default -- array kosong harus tetap berarti "user sengaja uncheck semua", bukan
    disamakan dengan "belum pernah diatur" (None). Kalau tertukar, uncheck-semua-lalu-Save
    akan terlihat seperti gagal tersimpan saat modal dibuka lagi. Lihat docs/known_bugs.md.
    """
    res_save = settings_manager.save_settings({"system_log_levels": [], "system_log_sources": []})
    assert res_save['status'] == 'success'

    res_get = settings_manager.get_settings()
    assert res_get['data']['system_log_levels'] == []
    assert res_get['data']['system_log_sources'] == []

def test_save_and_get_settings(settings_manager):
    """Test saving settings and then retrieving the merged settings."""
    # Simpan custom language
    res_save = settings_manager.save_settings({"language": "id", "theme": "dark"})
    assert res_save['status'] == 'success'
    
    # Ambil kembali
    res_get = settings_manager.get_settings()
    assert res_get['status'] == 'success'
    assert res_get['data']['language'] == 'id'
    assert res_get['data']['theme'] == 'dark'

@patch('core.services.settings.write_json')
def test_save_settings_error(mock_write_json, settings_manager, mock_api):
    """Test save_settings when write_json fails."""
    mock_write_json.return_value = False
    
    res = settings_manager.save_settings({"language": "fr"})
    assert res['status'] == 'error'
    assert res['message'] == 'backend.error.unexpected'
    assert "diblokir oleh OS" in res['args']['e']
    
    # Verify that the API emitted an error log
    mock_api.emit_log.assert_called_once()
    assert mock_api.emit_log.call_args[0][0] == 'backend.error.unexpected'
    assert "diblokir oleh OS" in mock_api.emit_log.call_args[0][2]['e']

@patch('core.services.settings.read_json')
def test_get_settings_exception(mock_read_json, settings_manager, mock_api):
    """Test get_settings when an unexpected exception occurs."""
    mock_read_json.side_effect = Exception("Disk failure")
    
    res = settings_manager.get_settings()
    assert res['status'] == 'error'
    assert res['message'] == 'backend.error.unexpected'
    assert res['args']['e'] == 'Disk failure'
    
    mock_api.emit_log.assert_called_once()
    assert mock_api.emit_log.call_args[0][0] == 'backend.error.unexpected'
    assert mock_api.emit_log.call_args[0][2]['e'] == 'Disk failure'


@patch('core.services.settings.read_json')
def test_get_settings_includes_default_ai_doc_model_and_migrates_deprecated_gemini(mock_read_json, settings_manager):
    mock_read_json.return_value = {
        "ai_provider": "gemini",
        "ai_model": "gemini-2.5-flash",
        "ai_doc_model": "gemini-2.0-flash"
    }
    res = settings_manager.get_settings()
    assert res['status'] == 'success'
    assert res['data']['ai_model'] == 'gemini-3.5-flash-lite'
    assert res['data']['ai_doc_model'] == 'gemini-3.5-flash-lite'

    mock_read_json.return_value = {}
    res_default = settings_manager.get_settings()
    assert res_default['status'] == 'success'
    assert res_default['data']['ai_doc_model'] == ''


@patch('core.services.settings.write_json', return_value=True)
@patch('core.services.settings.read_json')
def test_save_settings_persists_ai_doc_model_and_resets_on_provider_change(mock_read_json, mock_write_json, settings_manager):
    mock_read_json.return_value = {
        "ai_provider": "ollama",
        "ai_model": "llama3:latest",
        "ai_doc_model": "qwen2.5:14b"
    }
    # Same provider -> persists explicit ai_doc_model
    res_same = settings_manager.save_settings({"ai_doc_model": "mistral:latest"})
    assert res_same['status'] == 'success'
    written_same = mock_write_json.call_args[0][1]
    assert written_same['ai_doc_model'] == 'mistral:latest'

    # Provider changed without explicit ai_doc_model -> auto-resets ai_doc_model to ""
    res_changed = settings_manager.save_settings({"ai_provider": "gemini", "ai_model": "gemini-3.5-flash-lite"})
    assert res_changed['status'] == 'success'
    written_changed = mock_write_json.call_args[0][1]
    assert written_changed['ai_provider'] == 'gemini'
    assert written_changed['ai_doc_model'] == ''


@patch('core.services.settings.read_json')
def test_get_settings_includes_default_sidebar_density(mock_read_json, settings_manager):
    mock_read_json.return_value = {}
    res_default = settings_manager.get_settings()
    assert res_default['status'] == 'success'
    assert res_default['data']['sidebar_density'] == 'normal'

    mock_read_json.return_value = {"sidebar_density": "invalid"}
    res_invalid = settings_manager.get_settings()
    assert res_invalid['status'] == 'success'
    assert res_invalid['data']['sidebar_density'] == 'normal'

    for corrupt in (123, None, True, ["compact"]):
        mock_read_json.return_value = {"sidebar_density": corrupt}
        res_corrupt = settings_manager.get_settings()
        assert res_corrupt['status'] == 'success'
        assert res_corrupt['data']['sidebar_density'] == 'normal'


@patch('core.services.settings.write_json', return_value=True)
@patch('core.services.settings.read_json', return_value={})
def test_save_settings_normalizes_sidebar_density(mock_read_json, mock_write_json, settings_manager):
    res_compact = settings_manager.save_settings({"sidebar_density": "compact"})
    assert res_compact['status'] == 'success'
    assert mock_write_json.call_args[0][1]['sidebar_density'] == 'compact'

    for invalid in ("invalid", "huge", 123, None, True):
        res_invalid = settings_manager.save_settings({"sidebar_density": invalid})
        assert res_invalid['status'] == 'success'
        assert mock_write_json.call_args[0][1]['sidebar_density'] == 'normal'
