# Panduan Pengembangan untuk AI (AI Development Guide)

> Dokumen ini adalah referensi **khusus untuk Asisten AI** yang mengerjakan VyloServe.
> Tujuannya: Mempersingkat waktu orientasi, mempercepat debugging, dan memastikan implementasi fitur baru konsisten dengan pola yang sudah ada.

---

## 1. Peta Lengkap API Backend ↔ Frontend

### Cara Membaca Tabel Ini
- **Endpoint (JS)**: Nama fungsi yang dipanggil dari React via `window.pywebview.api.<nama>()`
- **Handler Python**: Fungsi di `core/api.py` yang menerimanya
- **Delegasi ke**: Manager spesifik yang menjalankan logika sesungguhnya

### Apache Endpoints
| Endpoint (JS) | Handler Python | Delegasi ke |
|--------------|----------------|-------------|
| `get_available_apache()` | `get_available_apache()` | `apache.get_available_versions()` |
| `install_apache(version, url, port)` | `install_apache()` | `apache.install_version()` |
| `get_apache_status()` | `get_apache_status()` | `apache.get_status()` |
| `start_apache_server()` | `start_apache_server()` | `apache.start_server()` |
| `stop_apache_server()` | `stop_apache_server()` | `apache.stop_server()` |
| `uninstall_apache()` | `uninstall_apache()` | `apache.uninstall()` |
| `get_apache_installed_versions()` | `get_apache_installed_versions()` | `apache.get_installed_versions()` |
| `set_apache_active_version(ver)` | `set_apache_active_version()` | `apache.set_active_version()` |
| `open_apache_file(type)` | `open_apache_file()` | `apache.open_apache_file()` |
| `open_apache_directory()` | `open_apache_directory()` | `apache.open_directory()` |
| `open_apache_config()` | `open_apache_config()` | `apache.open_config()` |
| `get_apache_log_content(log_type)` | `get_apache_log_content()` | `apache.get_log_content()` — baca tail `error_log`/`access_log`, lihat `docs/backend_services.md` §11.1 |

### PHP Endpoints
| Endpoint (JS) | Handler Python | Delegasi ke |
|--------------|----------------|-------------|
| `get_php_versions()` | `get_php_versions()` | `php.get_versions()` |
| `install_php(ver, filename, port)` | `install_php()` | `php.install_version()` |
| `update_php(old_ver, new_ver, filename)` | `update_php()` | `php.update_version()` — frontend (`php/Main.tsx`) mengecek update tersedia otomatis di background (`fetchAvailableVersions()`, dibandingkan via `compareVersions()` dari `utils/version.ts`) dan menampilkan badge "Update" di judul kartu + tombol "Update to {versi}" di menu "...". Ini pola REFERENSI untuk badge+dropdown update — `database/Main.tsx` mengikutinya persis (lihat docs/known_bugs.md #51) |
| `get_installed_php()` | `get_installed_php()` | `php.get_installed_instances()` |
| `get_php_config(ver)` | `get_php_config()` | `php.get_config()` |
| `save_php_config(ver, cfg, ext)` | `save_php_config()` | `php.save_config()` |
| `start_php(ver)` | `start_php()` | `php.start_php()` |
| `stop_php(ver)` | `stop_php()` | `php.stop_php()` |
| `uninstall_php(ver)` | `uninstall_php()` | `php.uninstall_version()` |
| `open_php_ini(ver)` | `open_php_ini()` | `php.open_path(is_file=True)` |
| `open_php_dir(ver)` | `open_php_dir()` | `php.open_path(is_file=False)` |

### Database Endpoints
| Endpoint (JS) | Handler Python | Delegasi ke |
|--------------|----------------|-------------|
| `get_installed_databases()` | `get_installed_databases()` | `database.get_installed()` |
| `get_available_databases(engine)` | `get_available_databases()` | `database.get_available_versions()` |
| `install_database(engine,ver,url,port,pass)` | `install_database()` | `database.install_database()` |
| `update_database(db_id,new_version,url,backup_data?)` | `update_database()` | `database.update_database()` — download versi baru, backup data opsional, auto-rollback kalau gagal. Frontend (`database/Main.tsx`) mengikuti pola badge+dropdown `php/Main.tsx` persis (`checkForUpdates()`, sekali per engine unik, dibandingkan via `compareVersions()`), ditambah satu konfirmasi ekstra untuk pilihan backup sebelum update — satu-satunya beda dari PHP karena ini kemampuan nyata yang tidak dimiliki `update_php()` |
| `uninstall_database(id, del_data)` | `uninstall_database()` | `database.uninstall_database()` |
| `start_database(id)` | `start_database()` | `database.start_database()` |
| `stop_database(id)` | `stop_database()` | `database.stop_database()` |
| `get_db_config(id)` | `get_db_config()` | `database.get_db_config()` |
| `save_db_config(id, cfg)` | `save_db_config()` | `database.save_db_config()` |
| `change_db_credentials(id,user,old,new)` | `change_db_credentials()` | `database.change_db_credentials()` |
| `check_port_in_use(port)` | `check_port_in_use()` | `database.is_port_in_use()` |
| `open_db_config_file(db_id)` | `open_db_config_file()` | `database.open_path(is_file=True)` |
| `open_db_dir(db_id)` | `open_db_dir()` | `database.open_path(is_file=False)` |
| `get_database_log_content(db_id, log_type='startup')` | `get_database_log_content()` | `database.get_log_content()` — baca tail `db_startup.log`/`*.err`, lihat `docs/backend_services.md` §11.1 |
| `list_database_schemas(db_id)` | `list_database_schemas()` | `database.list_schemas()` — daftar database/schema MySQL & Postgres |
| `create_database_schema(db_id, schema_name)` | `create_database_schema()` | `database.create_schema()` — eksekusi SQL DDL pembuatan skema |
| `drop_database_schema(db_id, schema_name)` | `drop_database_schema()` | `database.drop_schema()` — eksekusi SQL DDL penghapusan skema |
| `export_database_schema(db_id, schema, path)` | `export_database_schema()` | `database.export_schema()` — dump SQL schema |
| `import_database_schema(db_id, schema, path)` | `import_database_schema()` | `database.import_schema()` — import SQL schema |

### Runtimes Endpoints
| Endpoint (JS) | Handler Python | Delegasi ke |
|--------------|----------------|-------------|
| `get_node_status()` | `get_node_status()` | `runtimes_manager.get_node_status()` |
| `install_node(ver, corepack, set_active)` | `install_node()` | `runtimes_manager.install_node()` |
| `uninstall_node()` | `uninstall_node()` | `runtimes_manager.uninstall_node()` |
| `get_available_node_versions()` | `get_available_node_versions()` | `runtimes_manager.get_available_node_versions()` |
| `get_python_status()` | `get_python_status()` | `runtimes_manager.get_python_status()` |
| `install_python(minor, pip, set_active)` | `install_python()` | `runtimes_manager.install_python()` |
| `uninstall_python()` | `uninstall_python()` | `runtimes_manager.uninstall_python()` |
| `get_java_status()` | `get_java_status()` | `runtimes_manager.get_java_status()` |
| `install_java(ver, set_active)` | `install_java()` | `runtimes_manager.install_java()` |
| `uninstall_java()` | `uninstall_java()` | `runtimes_manager.uninstall_java()` |
| `get_go_status()` | `get_go_status()` | `runtimes_manager.get_go_status()` |
| `install_go(ver, set_active)` | `install_go()` | `runtimes_manager.install_go()` |
| `uninstall_go()` | `uninstall_go()` | `runtimes_manager.uninstall_go()` |
| `toggle_global_path(engine, enable)` | `toggle_global_path()` | `runtimes_manager.toggle_user_path()` |
| `get_available_python_versions()` | `get_available_python_versions()` | `runtimes_manager.get_available_python_versions()` |
| `get_available_java_versions()` | `get_available_java_versions()` | `runtimes_manager.get_available_java_versions()` |
| `get_available_go_versions()` | `get_available_go_versions()` | `runtimes_manager.get_available_go_versions()` |
| `get_engine_versions(engine)` | `get_engine_versions()` | `runtimes_manager.get_engine_versions()` |
| `set_active_runtime_version(engine, ver)` | `set_active_runtime_version()` | `runtimes_manager.set_active_version()` |
| `deactivate_runtime_version(engine)` | `deactivate_runtime_version()` | `runtimes_manager.deactivate_active_version()` |
| `uninstall_runtime_version(engine, ver)` | `uninstall_runtime_version()` | `runtimes_manager.uninstall_engine_version()` |
| `open_runtime_dir(engine, ver?)` | `open_runtime_dir()` | `runtimes_manager.open_runtime_directory()` |

### Project & Git Endpoints
| Endpoint (JS) | Handler Python | Delegasi ke |
|--------------|----------------|-------------|
| `get_projects()` | `get_projects()` | `project.get_projects()` |
| `create_project(payload)` | `create_project()` | `project.create_project()` |
| `update_project(payload)` | `update_project()` | `project.update_project()` |
| `delete_project(id, del_files)` | `delete_project()` | `project.delete_project()` |
| `detect_framework(dir)` | `detect_framework()` | `project.detect_framework()` |
| `retry_sync_host(id)` | `retry_sync_host()` | `project.retry_sync_host()` |
| `open_in_explorer(path)` | `open_in_explorer()` | `project.open_in_explorer()` |
| `get_project_runtimes_info()` | `get_project_runtimes_info()` | `project.get_project_runtimes_info()` |
| `get_framework_versions(eng, fw, ver)` | `get_framework_versions()` | `project.get_framework_versions()` |
| `send_project_cli_input(data)` | `send_project_cli_input()` | `project.send_project_cli_input()` |
| `resize_project_cli(cols, rows)` | `resize_project_cli()` | `project.resize_project_cli()` |
| `cancel_project_install()` | `cancel_project_install()` | `project.cancel_project_install()` |
| `start_project_server(project_id)` | `start_project_server()` | `project.start_project_server()` |
| `stop_project_server(project_id)` | `stop_project_server()` | `project.stop_project_server()` |
| `get_project_server_status(project_id)` | `get_project_server_status()` | `project.get_project_server_status()` |
| `get_all_running_project_servers()` | `get_all_running_project_servers()` | `project.get_all_running_project_servers()` |
| `get_project_server_logs(project_id)` | `get_project_server_logs()` | `project.get_project_server_logs()` |
| `get_git_status()` | `get_git_status()` | `git_manager.get_git_status()` |
| `install_git(url, file, ver)` | `install_git()` | `git_manager.install_git()` |
| `uninstall_git()` | `uninstall_git()` | `git_manager.uninstall_git()` |
| `toggle_git_path(enable)` | `toggle_git_path()` | `git_manager.toggle_user_path()` |
| `get_git_config()` | `get_git_config()` | `git_manager.get_git_config()` |
| `set_git_config(name, email)` | `set_git_config()` | `git_manager.set_git_config()` |
| `get_available_git_versions()` | `get_available_git_versions()` | `git_manager.get_available_git_versions()` |

### Developer Terminal Endpoints
| Endpoint (JS) | Handler Python | Delegasi ke |
|--------------|----------------|-------------|
| `get_terminal_shells()` | `get_terminal_shells()` | `terminal.get_available_shells()` |
| `get_terminal_runtimes_matrix()` | `get_terminal_runtimes_matrix()` | `terminal.get_runtimes_matrix()` |
| `create_terminal_session(shell, cwd, scope)` | `create_terminal_session()` | `terminal.create_session()` |
| `send_terminal_input(id, data, ctx)` | `send_terminal_input()` | `terminal.send_input()` |
| `resize_terminal(id, cols, rows)` | `resize_terminal()` | `terminal.resize()` |
| `close_terminal_session(id)` | `close_terminal_session()` | `terminal.close_session()` |
| `list_terminal_sessions()` | `list_terminal_sessions()` | `terminal.list_sessions()` |
| `get_terminal_session_cwd(id)` | `get_terminal_session_cwd()` | `terminal.get_session_cwd()` |
| `get_terminal_config()` | `get_terminal_config()` | `terminal.get_terminal_config()` |
| `save_terminal_default_profile(profile)` | `save_terminal_default_profile()` | `terminal.save_terminal_default_profile()` |
| `save_terminal_settings(settings)` | `save_terminal_settings()` | `terminal.save_terminal_settings()` |
| `get_terminal_saved_sessions()` | `get_terminal_saved_sessions()` | `terminal.get_saved_sessions()` |
| `save_terminal_preset(data)` | `save_terminal_preset()` | `terminal.save_preset()` |
| `delete_terminal_preset(id)` | `delete_terminal_preset()` | `terminal.delete_preset()` |
| `save_terminal_workspace(data)` | `save_terminal_workspace()` | `terminal.save_workspace()` |
| `delete_terminal_workspace(id)` | `delete_terminal_workspace()` | `terminal.delete_workspace()` |

### System & Utility Endpoints
| Endpoint (JS) | Handler Python | Delegasi ke |
|--------------|----------------|-------------|
| `get_all_services_status()` | `get_all_services_status()` | `apache/php/database + psutil` |
| `start_service(id)` | `start_service()` | Dispatch ke manager |
| `stop_service(id)` | `stop_service()` | Dispatch ke manager |
| `get_dashboard_config()` | `get_dashboard_config()` | `dashboard.get_config()` |
| `save_dashboard_config(data)` | `save_dashboard_config()` | `dashboard.save_config()` |
| `get_app_settings()` | `get_app_settings()` | `settings.get_settings()` |
| `save_app_settings(data)` | `save_app_settings()` | `settings.save_settings()` |
| `browse_directory()` | `browse_directory()` | `window.create_file_dialog()` |
| `open_browser(url)` | `open_browser()` | `webbrowser.open()` |
| `test_connection(data)` | `test_connection()` | Return ping |
| `close_app()` | `close_app()` | `quit_callback()` (jika di-set `main.py`) atau `os._exit(0)` langsung — lihat `docs/known_bugs.md` #6 untuk isu cleanup proses child |
| `save_base64_file(filename, base64_data, file_types?)` | `save_base64_file()` | `window.create_file_dialog(SAVE_DIALOG)` lalu tulis file hasil decode base64 langsung — satu-satunya endpoint yang tidak melalui Manager manapun |
| `show_native_notification(message, type)` | `show_native_notification()` | `win11toast.toast()` di thread terpisah — notifikasi native Windows, dipanggil `ToastContext.tsx` saat window backgrounded. Detail: `docs/backend_services.md` §14.4 |
| `apply_titlebar_theme(theme)` | `apply_titlebar_theme()` | `system_utils.apply_window_titlebar_theme()` — sinkronisasi caption bar dan text titlebar native Windows via DWM API |
| `check_internet_connection()` | `check_internet_connection()` | `network_utils.check_internet_connection()` — multi-probe internet physical connection |
| `cancel_installation(task_id)` | `cancel_installation()` | `cancellation.cancel_task(task_id)` — sinyal pembatalan unduhan/ekstraksi berdurasi panjang |

### Markdown Documentation Viewer Endpoints
| Endpoint (JS) | Handler Python | Delegasi ke |
|--------------|----------------|-------------|
| `md_select_directory()` | `md_select_directory()` | `markdown_viewer.select_directory()` |
| `md_get_tree(path)` | `md_get_tree()` | `markdown_viewer.get_markdown_tree()` |
| `md_read_file(path)` | `md_read_file()` | `markdown_viewer.read_markdown_file()` |
| `md_get_media(path)` | `md_get_media()` | `markdown_viewer.get_local_media_base64()` |
| `ai_get_doc_info()` | `ai_get_doc_info()` | `ai_assistant.get_doc_ai_info()` (mengembalikan `provider`, `global_model`, `doc_model`, `model`, `is_local`, `is_configured`) |
| `ai_doc_query(prompt, doc_content, query_type, model_override, provider_override, doc_path, folder_path)` | `ai_doc_query()` | `ai_assistant.doc_query()` |

> **Catatan:** `Api.start_log_watcher()`/`stop_log_watcher()` **bukan** endpoint yang dipanggil dari JS — ini method internal yang dipanggil sekali oleh `main.py` saat window dibuat/ditutup untuk menjalankan thread background yang menyalurkan file log Apache/Database ke System Logs. Detail: `docs/backend_services.md` §11.2.
>
> **Catatan:** `Api.emit_window_state()`/`set_notification_icon()` juga **bukan** endpoint yang dipanggil dari JS — `emit_window_state()` di-push ke frontend lewat `evaluate_js` (bukan dipanggil JS), `set_notification_icon()` dipanggil sekali oleh `main.py` saat window dibuat (pola sama `set_window()`). Detail: `docs/backend_services.md` §14.4.

### Updater Endpoints
| Endpoint (JS) | Handler Python | Delegasi ke |
|--------------|----------------|-------------|
| `get_app_version()` | `get_app_version()` | `main.APP_VERSION` (satu-satunya sumber kebenaran versi — lihat AGENTS.md rule 11) |
| `check_for_updates()` | `check_for_updates()` | `updater.check_for_updates()` |
| `get_update_status()` | `get_update_status()` | `updater.get_update_status()` |
| `start_download_update(asset_url, asset_name)` | `start_download_update()` | `updater.start_download_update()` (non-blocking, thread background) |
| `install_update()` | `install_update()` | `updater.install_update()` |

### Tunnels Endpoints (zrok + Cloudflare)
Fitur *public tunnel* — expose project lokal/`localhost:port` apa pun ke internet — mendukung **DUA provider** lewat satu `TunnelsManager`: [zrok](https://zrok.io) (OpenZiti, butuh `enable_zrok(token)` sekali sebelum bisa share) dan **Cloudflare Tunnel** (`cloudflared`, *quick tunnel* `*.trycloudflare.com` — TIDAK butuh token/akun, makanya tidak ada `enable_cloudflare`/`disable_cloudflare`). `TunnelsManager` tidak menyimpan state share ke `data/*.json` sendiri untuk provider manapun (share aktif disimpan in-memory di `self.active_shares`/`self.active_cloudflare_shares` masing-masing, hilang saat aplikasi restart); satu-satunya jejak persisten adalah field `tunnel_url` yang disisipkan ke record project terkait di `data/projects.json` saat share dimulai/dihentikan (lewat `Api.project`).

| Endpoint (JS) | Handler Python | Delegasi ke |
|--------------|----------------|-------------|
| `get_available_zrok_versions()` | `get_available_zrok_versions()` | `tunnels.get_available_zrok_versions()` |
| `get_zrok_status()` | `get_zrok_status()` | `tunnels.get_zrok_status()` |
| `install_zrok(version='latest')` | `install_zrok()` | `tunnels.install_zrok()` |
| `uninstall_zrok()` | `uninstall_zrok()` | `tunnels.uninstall_zrok()` |
| `enable_zrok(token)` | `enable_zrok()` | `tunnels.enable_zrok()` |
| `disable_zrok()` | `disable_zrok()` | `tunnels.disable_zrok()` |
| `start_zrok_share(project_id_or_'localhost:port')` | `start_zrok_share()` | `tunnels.start_zrok_share()` |
| `stop_zrok_share(share_id)` | `stop_zrok_share()` | `tunnels.stop_zrok_share()` |
| `get_available_cloudflare_versions()` | `get_available_cloudflare_versions()` | `tunnels.get_available_cloudflare_versions()` — fetch rilis dari GitHub API `cloudflare/cloudflared`, filter yang punya asset `cloudflared-windows-amd64.exe` |
| `get_cloudflare_status()` | `get_cloudflare_status()` | `tunnels.get_cloudflare_status()` |
| `install_cloudflare(version='latest')` | `install_cloudflare()` | `tunnels.install_cloudflare()` |
| `uninstall_cloudflare()` | `uninstall_cloudflare()` | `tunnels.uninstall_cloudflare()` — turut menghentikan semua share Cloudflare aktif dulu |
| `start_cloudflare_share(project_id_or_'localhost:port')` | `start_cloudflare_share()` | `tunnels.start_cloudflare_share()` |
| `stop_cloudflare_share(share_id)` | `stop_cloudflare_share()` | `tunnels.stop_cloudflare_share()` |

### AI Assistant Endpoints (Server Copilot, RAG, Usage Tracker, & Service Control)
| Endpoint (JS) | Handler Python | Delegasi ke |
|--------------|----------------|-------------|
| `ai_send_message(prompt, ctx, model, prov)` | `ai_send_message()` | `ai.send_message()` — streaming SSE non-blocking di background thread via `Api.emit_ai_chunk()` |
| `ai_abort_generation()` | `ai_abort_generation()` | `ai.abort_generation()` |
| `ai_test_connection(provider, key, model, url)` | `ai_test_connection()` | `ai.test_connection()` |
| `ai_get_chat_history()` | `ai_get_chat_history()` | `ai.get_chat_history()` |
| `ai_save_chat_history(messages)` | `ai_save_chat_history()` | `ai.save_chat_history()` |
| `ai_clear_chat_history()` | `ai_clear_chat_history()` | `ai.clear_chat_history()` |
| `ai_get_server_context(screen?, logs?)` | `ai_get_server_context()` | `ai.get_server_context()` |
| `ai_get_available_models(provider, key, url, tier)` | `ai_get_available_models()` | `ai.get_available_models()` — dynamic model discovery dari endpoint API |
| `ai_detect_account_tier(provider, key, url)` | `ai_detect_account_tier()` | `ai.detect_account_tier()` — empirical tier probing |
| `ai_get_action_states()` | `ai_get_action_states()` | `ai.get_action_states()` |
| `ai_save_action_states(states)` | `ai_save_action_states()` | `ai.save_action_states()` |
| `ai_get_usage_stats(provider?)` | `ai_get_usage_stats()` | `ai.get_usage_stats()` — metrik pemakaian token & request harian/mingguan beserta batas free-tier |
| `ai_reset_usage_stats()` | `ai_reset_usage_stats()` | `ai.reset_usage_stats()` |

### GitLab CLI Endpoints (`glab`)
| Method di Frontend (`api.*`) | Method di `api.py` | Delegasi ke Service |
|------------------------------|-------------------|---------------------|
| `get_gitlab_status()` | `get_gitlab_status()` | `gitlab_manager.get_glab_status()` |
| `install_glab(version?)` | `install_glab()` | `gitlab_manager.install_glab()` |
| `uninstall_glab()` | `uninstall_glab()` | `gitlab_manager.uninstall_glab()` |
| `authenticate_gitlab(host, token, auth_type, ...)` | `authenticate_gitlab()` | `gitlab_manager.authenticate()` |
| `get_gitlab_accounts()` | `get_gitlab_accounts()` | `gitlab_manager.get_gitlab_accounts()` |
| `set_default_gitlab_account(account_id)` | `set_default_gitlab_account()` | `gitlab_manager.set_default_gitlab_account()` |
| `remove_gitlab_account(account_id)` | `remove_gitlab_account()` | `gitlab_manager.remove_gitlab_account()` |
| `get_gitlab_account_projects(account_id)` | `get_gitlab_account_projects()` | `gitlab_manager.get_account_projects()` |
| `get_gitlab_recent_issues(repo?, limit?)` | `get_gitlab_recent_issues()` | `gitlab_manager.get_recent_issues()` — dilengkapi VPN reachability circuit breaker |
| `comment_gitlab_issue(repo, issue_id, comment)` | `comment_gitlab_issue()` | `gitlab_manager.comment_issue()` |
| `comment_gitlab_mr(repo, mr_id, comment)` | `comment_gitlab_mr()` | `gitlab_manager.comment_mr()` |
| `detect_project_gitlab_remote(project_dir)` | `detect_project_gitlab_remote()` | `gitlab_manager.detect_project_gitlab_remote()` |
| `toggle_gitlab_user_path(enable)` | `toggle_gitlab_user_path()` | `gitlab_manager.toggle_user_path()` |

### Mail Sandbox Endpoints
| Method di Frontend (`api.*`) | Method di `api.py` | Delegasi ke Service |
|------------------------------|-------------------|---------------------|
| `start_mail_server(port?)` | `start_mail_server()` | `mail_sandbox.start_server()` |
| `stop_mail_server()` | `stop_mail_server()` | `mail_sandbox.stop_server()` |
| `get_mail_messages(limit?)` | `get_mail_messages()` | `mail_sandbox.get_messages()` |
| `get_mail_detail(message_id)` | `get_mail_detail()` | `mail_sandbox.get_message_detail()` |
| `clear_mail_messages()` | `clear_mail_messages()` | `mail_sandbox.clear_messages()` |
| `export_mail_eml(message_id)` | `export_mail_eml()` | `mail_sandbox.export_eml()` |
| `get_mail_status()` | `get_mail_status()` | `mail_sandbox.get_status()` |

### Webhook Inspector Endpoints
| Method di Frontend (`api.*`) | Method di `api.py` | Delegasi ke Service |
|------------------------------|-------------------|---------------------|
| `start_webhook_server(port?, path?)` | `start_webhook_server()` | `webhook_inspector.start_inspector()` |
| `stop_webhook_server()` | `stop_webhook_server()` | `webhook_inspector.stop_inspector()` |
| `get_webhook_requests(limit?)` | `get_webhook_requests()` | `webhook_inspector.get_requests()` |
| `clear_webhook_requests()` | `clear_webhook_requests()` | `webhook_inspector.clear_requests()` |
| `get_webhook_status()` | `get_webhook_status()` | `webhook_inspector.get_status()` |

### Port Manager Endpoints
| Method di Frontend (`api.*`) | Method di `api.py` | Delegasi ke Service |
|------------------------------|-------------------|---------------------|
| `get_active_ports(filter_text?)` | `get_active_ports()` | `port_manager.get_active_ports()` |
| `kill_port_process(pid)` | `kill_port_process()` | `port_manager.kill_process()` |

### Crypto Tools Endpoints
| Method di Frontend (`api.*`) | Method di `api.py` | Delegasi ke Service |
|------------------------------|-------------------|---------------------|
| `generate_crypto_hash(text, algo?)` | `generate_crypto_hash()` | `crypto_tools.generate_hash()` |
| `generate_crypto_hmac(key, msg, algo?)` | `generate_crypto_hmac()` | `crypto_tools.generate_hmac()` |
| `generate_crypto_token(type?, length?)` | `generate_crypto_token()` | `crypto_tools.generate_token()` |

### Project Advanced Modals Endpoints (App Logs, Env Editor, SSL Hosts)
| Method di Frontend (`api.*`) | Method di `api.py` | Delegasi ke Service |
|------------------------------|-------------------|---------------------|
| `get_project_app_logs(id, lines?)` | `get_project_app_logs()` | `project.get_project_app_logs()` |
| `clear_project_app_logs(id)` | `clear_project_app_logs()` | `project.clear_project_app_logs()` |
| `get_project_env(id)` | `get_project_env()` | `project.get_project_env()` — parsing key-value & diff .env.example |
| `save_project_env(id, content)` | `save_project_env()` | `project.save_project_env()` — auto backup ke .env.backup |
| `get_project_ssl_hosts(id)` | `get_project_ssl_hosts()` | `project.get_project_ssl_hosts()` |

### Health & Bootstrapper Endpoints
| Method di Frontend (`api.*`) | Method di `api.py` | Delegasi ke Service |
|------------------------------|-------------------|---------------------|
| `run_startup_health_check()` | `run_startup_health_check()` | `health_manager.run_startup_health_check()` |


> ✅ **Sudah diperbaiki (sebelumnya dicatat di sini sebagai item belum diselesaikan):** Ke-7 handler delegasi di atas (selain `get_available_zrok_versions`) sempat ditulis dengan pola defensif `getattr(self, "tunnels").xxx() if hasattr(self, "tunnels") else {}` — sudah disederhanakan jadi `self.tunnels.xxx()` langsung, konsisten dengan seluruh delegasi lain di `core/api.py`.
>
> ✅ **Sudah diperbaiki:** `start_zrok_share()` sempat membaca `self.api.settings.get_settings().get("apache_port", 80)` — key yang **tidak pernah ada** di `SettingsManager.default_config`, sehingga selalu fallback ke `80` berapa pun port Apache sesungguhnya. Sekarang memakai `ApacheManager.get_http_port()` (parsing `Listen <port>` langsung dari `httpd.conf` aktif, abaikan `Listen 443`). Lihat `docs/known_bugs.md` #31.
>
> ✅ **Sudah diperbaiki — root cause fungsional yang jauh lebih serius dari dua di atas:** `start_zrok_share()` mendeteksi URL publik zrok lewat regex yang mencari pola teks `"access your zrok share:\s+https?://..."` — tapi `zrok.exe` v2 ternyata mencetak log sebagai **JSON satu baris per entry** dengan frasa berbeda dan domain TANPA skema http(s), sehingga regex lama **tidak pernah bisa match sama sekali**, menyebabkan fitur share gagal 100% dari waktu dengan pesan "url_not_found" meski share sebenarnya berhasil dibuat di sisi cloud zrok. Ditemukan dengan menjalankan `zrok.exe` v2.0.7 asli secara langsung (binary sudah ada di `bin/zrok/zrok.exe`), bukan dari membaca kode saja. Diperbaiki via `TunnelsManager._extract_zrok_public_url()` (parsing JSON dulu, baru cari frasa endpoint). Diverifikasi end-to-end sungguhan: share server lokal, akses URL publiknya dari internet, dapat response 200 (bukan Bad Gateway). Lihat `docs/known_bugs.md` #34 dan #35 (termasuk koreksi jujur bahwa diagnosis awal #34 ternyata salah arah).
>
> ✅ **Enhancement:** Setiap tahap di `TunnelsManager` (instal, enable/disable, mulai/stop share, uninstall, termasuk SEMUA precondition-failure dan blok `except`) sekarang memanggil `self._log(...)` ke System Logs — sebelumnya banyak jalur error hanya memakai `traceback.print_exc()` yang tidak pernah terlihat user di build production tanpa console window.

---

## 2. Peta File & Tanggung Jawab

### Backend Files
| File | Ukuran | Tanggung Jawab |
|------|--------|----------------|
| `core/api.py` | ~930 baris | Facade/Router — meneruskan semua panggilan JS ke manager; juga memiliki `start_log_watcher()`/`stop_log_watcher()`, `emit_window_state()`, `emit_ai_chunk()`, `emit_cli_output()`, `emit_terminal_output()`, dan `show_native_notification()` |
| `core/services/project.py` | ~1750 baris | ⚠️ File backend terbesar — Scaffolding multi-runtime, Dev Server process management, VirtualHost & WebSocket proxy, UAC hosts injection, interactive CLI streaming via PTY, App Logs reader, .Env editor & diff, SSL Hosts inspector |
| `core/services/ai_assistant.py` | ~1580 baris | Copilot AI: `DocRetriever` (in-memory RAG panduan pengguna), SSE streaming, empirical tier probing, context aggregator sistem server, token usage tracker (`data/ai_usage.json`), persistensi chat & action states |
| `core/services/runtimes_manager.py` | ~1200 baris | Multi-version concurrency (Node, Python, Java, Go), Centralized `RuntimePathHub`, isolasi instalasi eksternal, dan Windows Registry PATH injection |
| `core/services/terminal.py` | ~1110 baris | Developer Terminal: session manager, subprocess reader threads, real-time CWD tracking, environment scoping (`_build_session_env`), saved presets, workspace & settings persistence |
| `core/services/tunnels.py` | ~867 baris | Public tunnel — **dua provider**: zrok (install/enable/disable/share) DAN Cloudflare Tunnel (install/share) — lihat §1 "Tunnels Endpoints" |
| `core/services/database.py` | ~1200 baris | Triple-engine (MySQL/MariaDB, PostgreSQL, Redis) daemon management; Database Schema Manager; Redis live metrics & ping; `tail_new_logs()`/`get_log_content()`; `_assert_installer_present()`; CLI execution helpers |
| `core/services/gitlab_manager.py` | ~850 baris | Integrasi GitLab CLI (`glab`): portable binary lifecycle, multi-host PAT/SSH accounts, VPN reachability circuit breaker (`_is_vpn_unreachable`), Issue/MR comments, Human-in-the-Loop review |
| `core/services/health_manager.py` | ~560 baris | 3-Tier Self-Healing Startup Health Check: orphan temp files cleanup, local config restore (<150ms), online binary recovery, safe cleansing & database dataDir protection |
| `core/services/mail_sandbox.py` | ~380 baris | In-process Async SMTP server (port 1025), email MIME parser, in-memory buffer, detail viewer, EML exporter |
| `core/services/webhook_inspector.py` | ~340 baris | In-process Async HTTP webhook receiver (port 9000), payload & headers logger, cURL replay command generator |
| `core/services/port_manager.py` | ~170 baris | Active port listening scanner (psutil/netstat), PID resolving, process killer dengan proteksi PID sistem |
| `core/services/crypto_tools.py` | ~150 baris | Cryptographic utilities: hashing (MD5, SHA), HMAC generator, secure random tokens & API keys |
| `core/services/apache.py` | ~555 baris | Instalasi, konfigurasi, dan lifecycle httpd.exe; `tail_new_logs()`/`get_log_content()` untuk System Logs; `get_http_port()` untuk resolusi port HTTP aktif |
| `core/services/php.py` | ~438 baris | Multi-version PHP-CGI, extensions, php.ini management, `update_version()` |
| `core/services/git_manager.py` | ~363 baris | PortableGit installer, credential helper anti-freeze, global git config, dan PATH management |
| `core/services/updater.py` | ~242 baris | Auto-Updater: cek/unduh/pasang rilis baru dari GitHub Releases |
| `core/services/ssl_manager.py` | ~101 baris | Root CA generation via OpenSSL |
| `core/services/markdown_viewer.py` | ~96 baris | Scanner hierarki folder rekursif, filter direktori berkas markdown, reader isi teks `.md`, dan converter media lokal ke Base64 data URI |
| `core/services/settings.py` | ~85 baris | CRUD preferensi aplikasi (`language`, `theme`, `ai_*` termasuk `ai_doc_model`, `receive_prerelease_updates`, `enable_desktop_notifications`, `default_apache_install_location`, `system_log_levels`/`system_log_sources`) |
| `core/services/dashboard.py` | ~64 baris | CRUD konfigurasi dashboard (JSON) |
| `core/utils/splash_window.py` | ~440 baris | Native Tkinter splash screen bootstrapper OS-level frameless, thread worker queue polling, localized progress |
| `core/utils/file_utils.py` | ~291 baris | JSON I/O, download multi-part, ekstraksi ZIP/TAR, `read_log_tail()`/`read_new_lines()` untuk System Logs |
| `core/utils/system_utils.py` | ~170 baris | subprocess silent, port checker, path resolver, DWM titlebar palette, Named Pipe IPC single-instance |
| `core/utils/cancellation.py` | ~90 baris | Token pembatalan asinkron thread-safe (`CancellationToken`), registry tugas aktif, pembatalan I/O unduhan/ekstraksi berdurasi panjang |
| `core/utils/network_utils.py` | ~65 baris | Multi-endpoint socket probe konektivitas internet fisik, deteksi `is_network_error`, dan generator respons offline standar |
| `main.py` | ~330 baris | Entrypoint: PyWebView window, isolasi mode dev/prod Mutex & IPC, AppLifecycle, System Tray setup, hook DWM titlebar & window state |
| `main.spec` | ~55 baris | Spesifikasi PyInstaller executable bundling: datas (locales, assets, docs), webview binaries & datas, certifi datas, dan hiddenimports |

### Frontend Files (Halaman Utama, Domain Contexts, & Sub-Komponen)
| File | Ukuran | Konten |
|------|--------|--------|
| `menu/projects/Main.tsx` | ~280 baris | Projects Hub orchestrator dengan tampilan ganda (`ProjectsTable.tsx`, `ProjectCards.tsx`, `NewProjectModal.tsx`, `ProjectSettingsModal.tsx`, `ProjectAppLogsModal.tsx`, `ProjectEnvModal.tsx`, `ProjectSslHostsModal.tsx`) |
| `menu/tools/terminal/Main.tsx` | ~250 baris | Developer Terminal multi-tab orchestrator (`TerminalInstance.tsx`, `TerminalTabBar.tsx`, `TerminalToolbar.tsx`, `TerminalSettingsModal.tsx`, `TerminalPresetsMenu.tsx`, `TerminalSavePresetModal.tsx`, `TerminalEnvModal.tsx`) |
| `menu/tools/mail-sandbox/Main.tsx` | ~260 baris | UI Local Mail Sandbox (SMTP viewer, HTML/Text preview, attachment downloader, clear inbox) |
| `menu/tools/webhook-inspector/Main.tsx` | ~250 baris | UI Local Webhook Inspector (request list, JSON payload formatter, header inspector, copy cURL) |
| `menu/tools/port-manager/Main.tsx` | ~220 baris | UI System Port Manager (active port list, process killer modal, search/filter) |
| `menu/utilities/*` | ~150–280 baris | Developer Utilities: `json-studio/Main.tsx`, `jwt-debugger/Main.tsx`, `crypto-generator/Main.tsx`, `regex-epoch/Main.tsx`, `data-converter/Main.tsx` |
| `menu/tools/git/Main.tsx` | ~180 baris | Git manager UI dengan `GitLabIntegrationTab.tsx`, `GitAccountModal.tsx`, `GitLabAccountModal.tsx`, `InstallGitLabModal.tsx` |
| `menu/tools/settings/SettingsModals.tsx` | ~460 baris | Modal settings terpusat (General, Logs, Updates, About) dengan pencarian 15 tema |
| `context/ProjectContext.tsx` | ~320 baris | State provider Projects Hub: proses dev server, live logs, dan scaffolding multi-runtime |
| `context/GitLabContext.tsx` | ~280 baris | State provider GitLab CLI: accounts, VPN status, recent issues, merge requests |
| `context/AiContext.tsx` | ~350 baris | State provider AI global: SSE streaming, riwayat chat, usage stats, dual-layer action states persistence |
| `menu/tools/tunnels/Main.tsx` | ~240 baris | UI tunnel publik (zrok + Cloudflare) dengan Card & Table View mode dan searchable project selector (`TunnelsComponents.tsx`, `InstallTunnel.tsx`) |
| `menu/apache/Main.tsx` | ~230 baris | Apache server UI (Golden Standard), didekomposisi bersama `ApacheInstallModal.tsx` |
| `menu/database/Main.tsx` | ~220 baris | Database instance cards & table view (`DatabaseTable.tsx`), didekomposisi bersama `NewInstance.tsx`, `DatabasePasswordModal.tsx`, `RedisStatsWidget.tsx`, dan `Settings.tsx` |
| `menu/runtimes/Main.tsx` | ~140 baris | Runtime orchestrator (Node, Python, Java, Go) dengan `RuntimePathHub.tsx` terpusat, `RuntimeTable.tsx`, dan `RuntimeEnginePanel.tsx` |
| `menu/tools/ai-assistant/Main.tsx` | ~260 baris | Workspace penuh AI Copilot dengan `AiSettingsModal.tsx`, `AiUsageBadge.tsx`, `AiSuggestionChips.tsx`, dan `AiChatInput.tsx` |
| `menu/tools/ai-assistant/components/*` | ~100–250 baris | Sub-komponen AI terisolasi: `AiActionCard.tsx`, `GitLabActionCard.tsx`, `AiChatInput.tsx`, `AiChatMessage.tsx`, `AiFloatingWidget.tsx`, `AiSuggestionChips.tsx`, `AiUsageBadge.tsx` |
| `menu/dashboard/Main.tsx` | ~120 baris | Dashboard orchestrator, didekomposisi bersama `components/DashboardControlPanel.tsx`, `RecentProjectsSection.tsx`, `SystemResourcesCard.tsx`, dan `OptimizationSuggestions.tsx` |
| `menu/php/Main.tsx` | ~160 baris | PHP instance cards & table view (`PhpTable.tsx`), didekomposisi bersama `NewInstance.tsx` dan `Settings.tsx` |
| `menu/tools/markdown-viewer/Main.tsx` | ~200 baris | UI Markdown Documentation Viewer (`FolderTreeView.tsx`, `MarkdownRenderer.tsx`, `DocAiDrawer.tsx`) |
| `components/Input.tsx` | ~90 baris | Komponen input teks standar theme-aware dengan label terhubung a11y (`id`/`htmlFor`) |
| `components/TableActionMenu.tsx` | ~120 baris | Dropdown popover action menu untuk tabel data |
| `components/DataTable.tsx` | ~180 baris | Komponen tabel data modern berdensitas tinggi (compact/normal/relaxed) |
| `components/skeleton/*` | ~30–140 baris | Sistem primitif Skeleton (`Skeleton.tsx`, `SkeletonCard.tsx`, `SkeletonForm.tsx`, `SkeletonDocument.tsx`, `SkeletonChatMessage.tsx`, `AppSkeletonLayout.tsx`) |

---

## 3. Data Storage — Lokasi & Format JSON

Semua state aplikasi disimpan di folder `data/` (di-ignore git). Format **selalu JSON**.

| File JSON | Isi | Dibaca oleh |
|-----------|-----|-------------|
| `data/apache.json` | `{"active_version": "2.4.68"}` — **hanya** versi aktif, TIDAK menyimpan `port` (port Apache dikonfigurasi langsung di `httpd.conf`, bukan JSON ini) | `ApacheManager` |
| `data/databases.json` *(plural — bukan `database.json`)* | List instance database `[{id, name, engine, version, port, dataDir, installDir}]` | `DatabaseManager` |
| `data/projects.json` | List project multi-runtime `[{id, name, domain, path, runtime_engine, framework, proxy_port, php_version?, php_port?, host_synced, tunnel_url?}]` | `ProjectManager` (ditulis juga oleh `TunnelsManager` lewat `Api.project`) |
| `data/gitlab.json` | `{"default_host": "gitlab.com", "default_account_id": "...", "accounts": [{id, host, username, token, auth_type, requires_vpn, is_default}]}` | `GitLabManager` |
| `data/terminal_config.json` | Konfigurasi Developer Terminal: font family, font size, cursor style, blink, scrollback, copy on select, default shell profile | `TerminalManager` |
| `data/terminal_presets.json` | List konfigurasi environment scoping preset tersimpan `[{id, name, shell, runtimes: {php?, node?, python?, java?, go?, git?}}]` | `TerminalManager` |
| `data/terminal_sessions.json` | Snapshot tab sesi terminal untuk pemulihan workspace | `TerminalManager` |
| `data/settings.json` | `{"language": "en", "theme": "vyloserve-dark", "ai_provider": "openrouter", "ai_model": "...", "receive_prerelease_updates": false, "default_apache_install_location": "", "system_log_levels": null, "system_log_sources": null}` — preferensi UI generik. `theme`: salah satu dari 15 preset tema — dipetakan ke warna background window pywebview oleh `main.py` `get_theme_bg_color()`. | `SettingsManager`; `theme` juga dibaca oleh `main.py` `get_theme_bg_color()` |
| `data/dashboard.json` | Toggle config mana service yang tampil | `DashboardManager` |
| `data/ai_chat_history.json` | List pesan percakapan `[{id, role, content, timestamp, model?, provider?, sources?, context?}]` — dibatasi `MAX_HISTORY_ITEMS = 40` | `AIAssistantManager` |
| `data/ai_action_states.json` | Status eksekusi kartu proposal aksi `{"action_id": "idle" | "executing" | "executed" | "failed"}` | `AIAssistantManager` |
| `data/ai_usage.json` | Metrik penggunaan token & request AI harian (`YYYY-MM-DD`) dan mingguan (`YYYY-Www`) per provider `{"daily": {"2026-10-15": {"gemini": {"prompt_tokens", "completion_tokens", "total_tokens", "requests"}}}}` | `AIAssistantManager` |
| `data/db_startup.log` | Error log saat daemon DB gagal start (per-instance, di dalam `dataDir` masing-masing, bukan satu file global di `data/`) | `DatabaseManager` |
| `data/VyloServeRootCA.key` | SSL private key | `SslManager` |
| `data/temp/*.exe/.bat/.tmp` | Installer update yang sedang/sudah diunduh — dibersihkan otomatis saat aplikasi start (`UpdaterManager._cleanup_temp()`) | `UpdaterManager` |
| `data/dashboard.json` | Toggle config mana service yang tampil | `DashboardManager` |
| `data/ai_chat_history.json` | List pesan percakapan `[{id, role, content, timestamp, model?, provider?, sources?, context?}]` — dibatasi `MAX_HISTORY_ITEMS = 40` | `AIAssistantManager` |
| `data/ai_action_states.json` | Status eksekusi kartu proposal aksi `{"action_id": "idle" | "executing" | "executed" | "failed"}` | `AIAssistantManager` |
| `data/ai_usage.json` | Metrik penggunaan token & request AI harian (`YYYY-MM-DD`) dan mingguan (`YYYY-Www`) per provider `{"daily": {"2026-10-15": {"gemini": {"prompt_tokens", "completion_tokens", "total_tokens", "requests"}}}}` | `AIAssistantManager` |
| `data/db_startup.log` | Error log saat daemon DB gagal start (per-instance, di dalam `dataDir` masing-masing, bukan satu file global di `data/`) | `DatabaseManager` |
| `data/VyloServeRootCA.key` | SSL private key | `SslManager` |
| `data/temp/*.exe/.bat/.tmp` | Installer update yang sedang/sudah diunduh — dibersihkan otomatis saat aplikasi start (`UpdaterManager._cleanup_temp()`) | `UpdaterManager` |

> **Catatan AI:** Gunakan `core/utils/file_utils.read_json(path, dict)` untuk membaca. Jangan buka manual dengan `open()`. **Pengecualian yang sudah ada dan belum diperbaiki:** `main.py` `get_theme_bg_color()` membaca `data/settings.json` lewat `json.load()` mentah (bukan `read_json()`) karena dipanggil SEBELUM `Api`/`SettingsManager` diinstansiasi (dibutuhkan untuk `background_color` saat `webview.create_window()` dibuat) — ini melanggar konvensi di atas secara sengaja/tak terhindarkan untuk kasus ini, tapi tetap berisiko kalau `settings.json` korup (sudah dibungkus `try/except` sendiri jadi tidak crash, hanya fallback ke tema default). Jangan jadikan contoh pola untuk kode lain.

---

## 4. Pola Debugging (Debugging Patterns)

### 4.1 Backend Crash — Langkah Diagnosis

```
GEJALA: Frontend stuck / tidak ada response dari api.xxx()

LANGKAH:
1. Cek apakah ada Exception Python yang tidak tertangkap
   → Search: grep -r "except Exception: pass" core/
   → Pattern berbahaya — pastikan exception di-log minimal

2. Verifikasi data JSON tidak korup
   → Cek apakah file di data/ valid JSON
   → Test: python -c "import json; json.load(open('data/apache.json'))"

3. Cek apakah Manager berhasil diinisiasi
   → Tambahkan print sementara di core/api.py __init__

4. Verifikasi path executable ada
   → Cek os.path.exists(exe_path) sebelum subprocess.run
```

### 4.2 Frontend Tidak Menerima Response

```
GEJALA: Tombol diklik, tidak ada Toast/perubahan UI

LANGKAH:
1. Cek apakah pywebview API sudah siap
   → Di App.tsx, isApiReady harus True sebelum memanggil API
   → Event: window.addEventListener('pywebviewready', ...)

2. Verifikasi nama fungsi di frontend cocok dengan nama di api.py
   → Contoh SALAH: api.startApache() vs api.start_apache_server()

3. Cek apakah response backend dihandle dengan benar
   → Backend WAJIB return dict {"status": "success/error", "message": "..."}
   → Frontend harus cek res.status sebelum res.message

4. Cek apakah event vylo_log sampai ke frontend
   → Buka browser DevTools (jika IS_PRODUCTION=False)
   → Cek console.error / Network tab
```

### 4.3 Event Emitter Tidak Berjalan

```
GEJALA: Progress bar / log panel tidak muncul saat instalasi

PENYEBAB UMUM:
- self.api._window belum di-set (set_window() belum dipanggil)
- Backend memanggil emit_log() dari thread berbeda tanpa GIL lock

SOLUSI:
1. Pastikan main.py memanggil api.set_window(window) setelah window dibuat
2. Gunakan try-except di emit_log() untuk mencegah crash silent

CONTOH GUARD YANG BENAR:
def emit_log(self, message, level="info", args=None):
    if not self._window:
        return  # Silent skip — window belum siap
    try:
        detail = json.dumps({"message": message, "level": level, "args": args or {}})
        self._window.evaluate_js(...)
    except Exception:
        pass  # Window mungkin sudah tertutup
```

### 4.4 Windows PATH / Registry Tidak Terupdate

```
GEJALA: Node/Python/Go terinstall tapi tidak terdeteksi di terminal baru

PENYEBAB:
- toggle_user_path() berhasil write registry tapi signal broadcast gagal

DIAGNOSIS:
1. Verifikasi key registry:
   reg query "HKCU\Environment" /v Path

2. Pastikan SendMessageTimeoutW dipanggil setelah update:
   ctypes.windll.user32.SendMessageTimeoutW(
       0xFFFF, 0x001A, 0, "Environment", 0x0002, 5000, None
   )

3. Cek apakah antivirus memblokir winreg write
```

### 4.5 Database Timeout Saat Start

```
GEJALA: "Timeout waiting for database to start" padahal DB sebenarnya hidup

PENYEBAB TERVERIFIKASI (Known Bug #1):
- Windows 11 modern: PostgreSQL bind ke ::1 (IPv6), bukan 127.0.0.1 (IPv4)
- check_port_in_use() hanya cek IPv4

SOLUSI YANG SUDAH ADA:
- system_utils.py check_port_in_use() sudah punya fallback IPv6
- Jika bug muncul lagi, cek apakah fallback masih aktif

DIAGNOSIS MANUAL:
netstat -an | findstr ":5432"
```

---

## 5. Pola Implementasi Fitur Baru (Implementation Patterns)

### 5.1 Template: Menambah Endpoint Backend Baru

```python
# Langkah 1: Tambahkan fungsi di core/services/your_service.py
class YourManager:
    def new_feature(self, param: str) -> dict:
        """Deskripsi singkat fungsi ini."""
        # Validasi input
        if not param or not isinstance(param, str):
            return {"status": "error", "message": "backend.error.invalid_input"}
        
        # Logika utama
        self.api.emit_log("backend.your_service.doing_something", "info")
        try:
            # ... logika
            return {"status": "success", "message": "backend.your_service.done"}
        except RuntimeError as e:
            # JANGAN "message": str(e) — itu string mentah, tidak diterjemahkan.
            # Selalu key + args, gunakan key generik jika belum ada key spesifik.
            return {"status": "error", "message": "backend.error.unexpected", "args": {"e": str(e)}}

# Langkah 2: Daftarkan di core/api.py
def your_new_endpoint(self, param: str) -> dict:
    return self.your_service.new_feature(param)

# Langkah 3: Tambahkan translation key di frontend/src/locales/en/translation.json
# "your_service": { "doing_something": "Processing...", "done": "Done!" }

# Langkah 4: Buat unit test di tests/test_services/test_your_service.py
```

### 5.2 Template: Memanggil Backend dari Frontend

```typescript
// Pattern standar (sesuai Golden Standard Apache/PHP)
const handleNewFeature = async () => {
    if (!isApiReady) return;
    const api = window.pywebview?.api;
    setIsLoading(true);
    try {
        const res = await api.your_new_endpoint(param);
        if (res?.status === 'success') {
            showToast(t(res.message), 'success');
            // refresh data jika perlu
            await loadData();
        } else {
            showToast(t(res?.message || 'common.error'), 'error');
        }
    } catch (err) {
        console.error(err);
        showToast(t('common.error'), 'error');
    } finally {
        setIsLoading(false);
    }
};
```

### 5.3 Template: Long-Running Task (Instalasi)

```python
# Backend: Gunakan emit_log + emit_progress, JANGAN blocking return
def install_something(self, version: str) -> dict:
    try:
        self.api.emit_progress(0, "backend.common.starting")
        
        # Step 1 — Download
        self.api.emit_log("backend.x.downloading", "info", {"version": version})
        self.api.emit_progress(10, "backend.common.downloading")
        download_advanced(url, dest, log_cb=self.api.emit_log, progress_cb=self.api.emit_progress)
        
        # Step 2 — Extract
        self.api.emit_progress(65, "backend.common.extracting")
        extract_archive(zip_path, dest_dir, progress_cb=self.api.emit_progress)
        
        # Step 3 — Configure
        self.api.emit_progress(85, "backend.common.configuring")
        # ... konfigurasi
        
        self.api.emit_progress(100, "backend.common.done")
        return {"status": "success", "message": "backend.x.installed"}
    except RuntimeError as e:
        # Sama seperti §5.1: key + args, bukan str(e) mentah.
        return {"status": "error", "message": "backend.error.unexpected", "args": {"e": str(e)}}
```

```typescript
// Frontend: Dengarkan event dari BackgroundProgressWidget
// Komponen ini sudah mendengarkan 'vylo_progress' dan 'vylo_log' secara global
// Cukup panggil API — progress bar muncul otomatis
const handleInstall = async () => {
    const res = await api.install_something(version);
    // BackgroundProgressWidget menampilkan progress secara realtime
    if (res.status === 'success') showToast(t(res.message), 'success');
};
```

### 5.4 Template: Memilih Komponen UI untuk Elemen Baru

**WAJIB baca `docs/ui_consistency_guide.md` dulu sebelum menulis button/toggle/dropdown baru.** Jangan tulis ulang markup Tailwind dari nol untuk pola-pola ini — pakai komponen bersama di `frontend/src/components/`:

| Butuh elemen... | Pakai komponen | JANGAN |
|---|---|---|
| Tombol aksi (primary/secondary/danger/dst.) | `<Button variant="..." />` | `<button className="bg-primary hover:bg-blue-600 ...">` |
| Tombol Start/Stop service (warna berubah per state) | `<ServiceToggleButton />` | Ternary `isRunning ? 'bg-amber-500...' : 'bg-emerald-500...'` manual |
| Sakelar on/off | `<ToggleSwitch />` | `<label><input type="checkbox" className="sr-only peer">` manual |
| Dropdown/value-picker (dengan atau tanpa search) | `<Select searchable={true|false} />` | `<select>` manual atau combobox custom baru |
| Progress bar (track+fill) | `<ProgressBar percent={...} />` | `<div className="bg-slate-200 ..."><div style={{width}} /></div>` manual |
| Kartu "OS terdeteksi + badge compatible" | `<OsCompatibilityCard ... />` | Markup kartu+badge disalin dari wizard lain |
| Tab navigasi underline | `<Tabs tabs={...} value={...} onChange={...} />` | `<button>` tab manual per-item (BUKAN untuk segmented-pill atau chip toggle — lihat `docs/ui_consistency_guide.md` §2) |
| Label field (di atas input/select) | `<FieldLabel size="sm\|xs" tone="..." htmlFor="...">` | `<label className="text-xs font-medium text-slate-...">` manual (BUKAN untuk heading section atau label pembungkus checkbox/toggle card — lihat `docs/ui_consistency_guide.md` §2) |
| Kotak info/warning/danger (ikon+teks) | `<InfoBox tone="info\|warning\|danger" icon="...">` | `<div className="p-3 bg-blue-50 ...">` manual (BUKAN untuk chip deteksi inline atau label checkbox bertint — lihat `docs/ui_consistency_guide.md` §2) |
| Placeholder loading (kartu, form, dokumen, chat, splash) | `<SkeletonCard>`, `<SkeletonForm>`, `<SkeletonDocument>`, `<SkeletonChatMessage>`, `<AppSkeletonLayout>` (`components/skeleton/`) | `<div className="animate-pulse bg-slate-..." />` manual |

Kalau butuh variant/kapabilitas baru yang belum ada di salah satu komponen ini (mis. warna baru, ukuran baru), **perluas komponennya**, jangan bikin implementasi paralel — dan perbarui `docs/ui_consistency_guide.md` begitu selesai.

---

## 6. Panduan Troubleshooting Frontend

### 6.1 Komponen React Tidak Re-render Setelah API Call

```
PENYEBAB: State tidak diupdate setelah response

SOLUSI:
- Pastikan ada await loadData() atau setState() setelah API call sukses
- Jika menggunakan useEffect dependency, pastikan dependency list benar
- Jangan mutasi state secara langsung (gunakan spread: {...prev, key: val})
```

### 6.2 Hook Order Violation (React Error)

```
ERROR: "Rendered more hooks than during the previous render"

PENYEBAB:
- Hook dipanggil di dalam conditional atau setelah early return

SOLUSI (Aturan #4 AGENTS.md):
- SELALU deklarasikan SEMUA hooks di bagian paling atas fungsi komponen
- Baru kemudian lakukan conditional check

// SALAH
if (!isReady) return <Loading />;
const { t } = useTranslation(); // Hook setelah early return!

// BENAR
const { t } = useTranslation(); // Semua hooks di atas
if (!isReady) return <Loading />;
```

### 6.3 Translation Key Tidak Ditemukan (Tampil sebagai Key)

```
GEJALA: UI/Log Panel menampilkan "backend.apache.started" bukan teks terjemahan,
        atau menampilkan teks Bahasa Indonesia mentah walau bahasa aplikasi = English.

LANGKAH:
1. Jalankan `python -m pytest tests/test_i18n_keys.py -v` — test ini otomatis
   memindai semua literal "backend.xxx.yyy" di core/ dan menandai key yang
   tidak terdaftar di salah satu/kedua file locale (typo, atau lupa ditambahkan).
2. Jika testnya LULUS tapi bug tetap muncul: kemungkinan besar kode masih
   mengirim STRING MENTAH (bukan key sama sekali), bukan key yang salah nama —
   test di atas hanya menangkap key yang SUDAH berupa string "backend.*", bukan
   f-string/literal biasa. Grep manual: cari `self._log(f"`, `self._emit_log(f"`,
   `self._progress(`, `self.api.emit_log(f"` di service terkait — semua argumen
   msg/text WAJIB "backend.xxx.yyy", tidak boleh f-string atau .format().
3. Cek apakah key sudah ada di en/translation.json dan id/translation.json
4. Verifikasi namespace: pastikan key tidak salah prefix
   - "backend.xxx" = key yang dikembalikan backend → diterjemahkan di frontend
   - "ui.xxx" = key UI yang digunakan langsung di komponen TSX
5. Pastikan i18n sudah diinisialisasi di main.tsx sebelum render
6. Jika wrapper `_log()`/`_progress()` service tersebut baru dibuat, pastikan
   signature-nya menerima & meneruskan `args` (lihat `docs/backend_services.md` §2.2)
   — wrapper yang membuang `args` sering jadi alasan developer menyerah dan
   menulis f-string mentah alih-alih key + args.
```

### 6.4 `pywebview.api` Undefined

```
GEJALA: "Cannot read properties of undefined (reading 'start_apache_server')"

PENYEBAB: API dipanggil sebelum bridge PyWebView siap

SOLUSI:
- Gunakan guard: if (!isApiReady) return;
- isApiReady di-set True oleh App.tsx saat event 'pywebviewready' diterima
- Jangan panggil api di dalam useEffect tanpa dependency [isApiReady]
```

---

## 7. Konteks Dependency Antar Service

Beberapa service memiliki ketergantungan yang wajib diketahui:

```
PhpManager
 └── Memanggil ApacheManager.update_global_php_proxy(port) setiap start_php()/save_config()/uninstall()
 └── TIDAK menyimpan port di JSON — port dibaca dari komentar di dalam php.ini itu sendiri

ApacheManager
 └── Memanggil ProjectManager.sync_apache_vhosts() saat start_server()/set_active_version()
 └── Memanggil SslManager.generate_domain_cert("localhost") saat update_global_php_proxy() (try/except, silent HTTP-only jika gagal)
 └── Membaca/menulis: data/apache.json

ProjectManager
 └── Memanggil ApacheManager.sync_apache_vhosts() + restart_server() setiap create/update/delete project
 └── Memanggil SslManager.generate_domain_cert(domain)/delete_domain_cert(domain) per project
 └── Memanggil Api.get_installed_php() untuk resolusi port PHP aktif (lintas-facade, bukan langsung ke PhpManager)
 └── Menulis ke: C:/Windows/System32/drivers/etc/hosts (UAC!)
 └── Membaca/menulis: data/projects.json

SslManager
 └── Membutuhkan ApacheManager → get_status() untuk path openssl.exe & openssl.cnf (RuntimeError jika Apache belum terinstall)
 └── Menulis ke Windows Trust Store via certutil.exe (UAC!)
 └── Dipanggil OLEH ApacheManager dan ProjectManager (lihat di atas) — relasi SIRKULER dengan ApacheManager

DatabaseManager
 └── TIDAK bergantung service lain
 └── Membaca/menulis: data/databases.json

RuntimesManager / GitManager
 └── Menulis ke Windows Registry: HKCU\Environment\Path (+ JAVA_HOME khusus Java)
 └── TIDAK bergantung service lain

TunnelsManager (zrok + Cloudflare)
 └── Memanggil ApacheManager.get_http_port() untuk resolusi port HTTP aktif saat share target 'localhost:port' tidak eksplisit
 └── Memanggil ProjectManager._read_projects()/_save_projects() LANGSUNG (method privat, bukan lewat API publik ProjectManager) untuk menulis/menghapus field tunnel_url saat share dimulai/dihentikan, lalu ProjectManager.sync_apache_vhosts() untuk refresh vhost
 └── Membaca/menulis: data/projects.json (tidak langsung — lewat ProjectManager, lihat di atas); TIDAK punya file JSON sendiri (share aktif in-memory saja, self.active_shares/self.active_cloudflare_shares)
```

> Diagram lengkap (graph TD) dependency di atas tersedia di `docs/backend_services.md` §1.

---

## 8. Checklist Serah Terima Fitur (Definition of Done)

Sebelum menyerahkan perubahan, pastikan seluruh checklist ini terpenuhi:

### Backend
- [ ] Fungsi publik baru memiliki docstring yang menjelaskan tujuan dan return value
- [ ] Semua input dari frontend divalidasi tipe dan nilainya di `api.py`
- [ ] Return value selalu `{"status": "success/error", "message": "translation.key"}`
- [ ] Tidak ada hardcoded path (gunakan `get_project_root()`)
- [ ] Tidak ada hardcoded pesan string — **berlaku juga untuk log/progress internal**
      (`self._log(...)`, `self._progress(...)`, `self.api.emit_log(...)`,
      `self.api.emit_progress(...)`), bukan cuma field `"message"` return value
- [ ] `except Exception as e: return {"message": str(e)}` **DILARANG** — pakai
      `"message": "backend.error.unexpected", "args": {"e": str(e)}` atau key spesifik
- [ ] Jika membuat/mengubah wrapper `_log()`/`_progress()` di service, signature-nya
      menerima & meneruskan `args: dict = None` ke `self.api.emit_log/emit_progress` —
      **berlaku juga untuk closure lokal** (`def prog_cb(pct, msg, args=None): ...`,
      `def download_cb(pct, msg, args=None): ...`) yang diteruskan sebagai
      `progress_cb=`/`log_cb=` ke `download_advanced()`/`extract_archive()`
      (`core/utils/file_utils.py`) — closure-closure ini dipanggil dengan 3 argumen
      posisional di beberapa titik (`percent, message_key, args_dict`), BUKAN cuma 2;
      lupa menambah parameter ketiga di closure menyebabkan crash `takes 2 positional
      arguments but 3 were given` yang luput dari test karena `download_advanced`/
      `extract_archive` biasanya di-mock total di unit test service (lihat
      `docs/known_bugs.md` #46 — regresi ini sempat ada di 5 service sekaligus)
- [ ] Nama method di `Api` facade yang mendelegasikan ke service (`self.xxx.method_name()`)
      **cocok persis** dengan nama method yang benar-benar ada di service tersebut — cek
      langsung ke file service, jangan asumsikan dari nama endpoint JS (lihat `docs/known_bugs.md` #28)
- [ ] Subprocess menggunakan list argument, bukan string
- [ ] Unit test tersedia dan cover: happy path, edge case, error path
- [ ] `python -m pytest tests/ --cov=. --cov-report=xml` lulus tanpa error
- [ ] `python -m pytest tests/test_i18n_keys.py` lulus (key `backend.*` baru terdaftar di KEDUA locale)

### Frontend
- [ ] Semua hooks dideklarasikan di bagian paling atas komponen
- [ ] Teks yang ditampilkan ke user menggunakan `t('...')` (bukan hardcoded)
- [ ] Translation key baru ditambahkan ke `en/translation.json` DAN `id/translation.json`
- [ ] Loading state (`isLoading`) ditangani dengan benar (disable tombol saat loading)
- [ ] Error dari backend ditangkap dan ditampilkan via `showToast`
- [ ] Tidak ada `dangerouslySetInnerHTML` yang memuat konten dinamis dari backend
- [ ] Unit test Vitest tersedia untuk komponen baru/yang berubah signifikan — lihat `docs/development_testing.md` §3
- [ ] Test baru pakai helper bersama `tests/test-utils.tsx` dan `it.each`/`describe.each` untuk variasi data, BUKAN copy-paste blok test yang mirip antar file (lihat `docs/development_testing.md` §3.1) — proyek ini menjaga *new code duplication* SonarQube di bawah 3%
- [ ] `npm run test` (di `frontend/`) lulus tanpa error
- [ ] `npm run test:coverage` tidak menurunkan coverage statement keseluruhan di bawah 95%
- [ ] **`npx tsc -b` (BUKAN `tsc --noEmit -p tsconfig.json`, lihat `docs/development_testing.md` §3.5) lulus tanpa error** — perintah tanpa `-b` vakum/tidak benar-benar men-type-check apa pun di project ini

### Umum
- [ ] Tidak ada file scratch/generator yang tertinggal (gen_*.py, parse_*.py, check_*.py)
- [ ] Tidak ada `git commit` yang dilakukan sebelum mendapat persetujuan eksplisit
- [ ] File `.md`/teks berisi emoji yang diedit besar-besaran (terutama lewat PowerShell)
      diverifikasi bebas byte `\x00`/karakter `U+FFFD` sebelum commit — lihat AGENTS.md
      rule 30 & `docs/known_bugs.md` #29

### Analisis Multi-Dimensi & Kualitas Holistik
- [ ] **UI/UX & HCI (IMK):** Layout desktop-first memenuhi lebar layar yang wajar (`w-full`, Rule 32), status sistem & progress terpancar seketika, barrier proaktif aktif (offline, port collision, validasi form sebelum submit), dan kontras visual harmonis di seluruh 15 tema.
- [ ] **Usabilitas & Heuristik:** Pengguna memiliki kontrol penuh (aksi cancel/escape/undo, konfirmasi aksi destruktif), error message deskriptif dengan petunjuk perbaikan, dan skenario ekstrim (cold-start, sparse data, ketiadaan koneksi) teruji aman.
- [ ] **Keamanan:** Input API Python tervalidasi tipe & rentang nilai, subprocess wajib berbentuk list (anti Command Injection), path traversal dicegah via `realpath`, XSS dicegah via `json.dumps()`, dan tidak ada kredensial bocor.
- [ ] **Clean Code & DRY:** Memanfaatkan reusable component (`components/`, `skeleton/`, `hooks/`, `utils/`), prinsip SRP terpenuhi (fungsi <= 40 baris), state input frekuensi tinggi terisolasi, zero new code smells di SonarQube, dan 100% paritas key i18n `en` & `id`.

## 9. Framework Analisis Multi-Dimensi untuk AI

Setiap kali asisten AI menerima tugas perencanaan fitur (`/plan`), investigasi masalah (bug fixing), maupun modifikasi arsitektur kode, AI **WAJIB** menerapkan **Framework Analisis Multi-Dimensi**. Target utama penggunaan kerangka kerja ini adalah **menaikkan kualitas holistik aplikasi, mengoptimalkan interaksi pengguna, memperkokoh struktur kode, serta meminimalisir potensi timbulnya bug di masa depan.**

```
+---------------------------------------------------------------------------------+
|                  FRAMEWORK ANALISIS MULTI-DIMENSI VYLOSERVE                     |
+---------------------------------------------------------------------------------+
| 1. UI/UX & HCI (IMK)              | 2. Usability Testing & Heuristik            |
| - Mental Model Server Desktop     | - 10 Heuristik Usabilitas Nielsen          |
| - Visibility of System Status     | - User Control & Safety Confirmation        |
| - Proactive Error Barriers        | - Recognition over Recall                   |
| - Desktop-First Ergonomics        | - Error Recovery Guidance                   |
| - Theming & Visual Harmony        | - Edge Cases & Real-World Simulation        |
+-----------------------------------+---------------------------------------------+
| 3. Security & Defensive           | 4. Clean Code, DRY & Reusability            |
| - Strict API Boundary Validation  | - Single Responsibility Principle (SRP)     |
| - Subprocess List Injection Guard | - Reusable Component First Hierarchy        |
| - Realpath Traversal Guard        | - High-Frequency Input State Isolation      |
| - JSON XSS Sanitization           | - Defensive Typing & Sparse-Data Resilience |
| - Zero Credential Leakage         | - Zero SonarQube Smells & 100% i18n Parity  |
+-----------------------------------+---------------------------------------------+
```

---

### 9.1 Pilar 1: UI/UX & Interaksi Manusia dan Komputer (HCI / IMK)
Aplikasi desktop lokal memiliki karakteristik dan ekspektasi interaksi yang berbeda dengan situs web konvensional:
1. **Mental Model Pengembang Lokal:**
   - Pengembang menggunakan VyloServe untuk mengelola stack server lokal secara cepat dan andal. Alur kerja harus mencerminkan proses berpikir mereka: *pilih layanan -> atur parameter -> jalankan/pantau -> buka browser/terminal*.
   - Kurangi friksi navigasi dengan menyediakan navigasi langsung, tombol aksi cepat, serta status badge yang informatif.
2. **Visibilitas Status Sistem (Visibility of System Status):**
   - Setiap operasi asinkron (mengunduh engine, mengekstrak arsip, menjalankan daemon, mengekspor database) **wajib** memberikan umpan balik visual seketika.
   - Gunakan `emit_progress` dan `emit_log` dari backend Python secara bertahap, dan tangkap di frontend menggunakan `<BackgroundProgressWidget>` atau komponen progress inline.
   - Jangan pernah membiarkan pengguna menghadapi layar diam tanpa indikator aktivitas (*silent processing*).
3. **Barrier Proaktif & Pencegahan Galat (Proactive Error Barriers):**
   - Bangun penghalang sistem sebelum kesalahan fatal terjadi:
     - *Offline Barrier:* Jika sebuah aksi membutuhkan unduhan dari internet (instalasi runtime, clone template, update), periksa status koneksi internet terlebih dahulu dan berikan banner informatif alih-alih membiarkan proses timeout/crash.
     - *Port Collision Guard:* Cek ketersediaan port jaringan sebelum meluncurkan server lokal (Apache, MySQL, Redis, dll.).
     - *Form Validation Barrier:* Nonaktifkan tombol submit jika input kritis belum diisi atau formatnya salah, disertai helper text yang menjelaskan penyebabnya.
4. **Ergonomi Desktop & Progressive Disclosure (Rule 32):**
   - VyloServe berjalan di jendela desktop (Windows). **Dilarang** membatasi kontainer halaman secara sempit seperti tampilan mobile (`max-w-md`, `max-w-lg`). Biarkan layout memanfaatkan lebar jendela secara proporsional (`w-full`, layout grid `sm:grid-cols-2 lg:grid-cols-3`).
   - Terapkan *Progressive Disclosure*: tampilkan parameter umum di tampilan utama kartu/form, dan letakkan konfigurasi lanjutan di balik modal atau tab sekunder untuk menghindari kelebihan beban kognitif pengguna (*cognitive overload*).
5. **Konsistensi Visual & Harmoni Tema:**
   - Seluruh komponen UI harus kompatibel dengan 15 preset tema VyloServe melalui CSS variable Tailwind v4. Pastikan teks selalu memiliki kontras tinggi yang memenuhi standar keterbacaan WCAG AA.

---

### 9.2 Pilar 2: Usability Testing & Heuristik Interaksi
Pemeriksaan usabilitas didasarkan pada prinsip heuristik interaksi manusia-komputer (Nielsen Norman Group & Ben Shneiderman):
1. **Kontrol dan Kebebasan Pengguna (User Control & Freedom):**
   - Sediakan tombol pembatalan yang jelas (*Cancel*) pada setiap modal, wizard, atau proses yang sedang berjalan.
   - Aksi destruktif (menghapus database, mereset password root, menghapus versi runtime, mematikan instance aktif) **wajib** meminta konfirmasi eksplisit pengguna (misal konfirmasi nama database atau tombol bahaya berwarna merah).
2. **Pengenalan daripada Mengingat (Recognition over Recall):**
   - Hindari memaksa pengguna mengingat sintaks, port default, atau nama engine.
   - Sediakan dropdown suggestion, placeholder deskriptif, schema explorer untuk basis data, dan tooltip penjelasan di samping opsi yang kurang familier.
3. **Fleksibilitas dan Efisiensi Penggunaan (Flexibility & Efficiency of Use):**
   - Sediakan filter pencarian instan pada daftar yang panjang (proyek, ekstensi, basis data, log).
   - Pastikan keyboard accessibility (a11y) terpenuhi: setiap `<label>` terhubung ke inputnya via `htmlFor`/`id` (Rule 6 & 21), dropdown dapat dioperasikan via keyboard, dan modal dapat ditutup dengan tombol Escape.
4. **Diagnosis dan Pemulihan Galat (Error Diagnosis & Recovery):**
   - Hindari menampilkan raw stack trace, exception Python mentah, atau pesan error samar seperti "Terjadi kesalahan sistem".
   - Gunakan format terstruktur: *Apa masalahnya* + *Mengapa terjadi* + *Langkah perbaikan yang disarankan*.
   - Contoh: Daripada "Port 80 error", tampilkan "Port 80 sedang digunakan oleh aplikasi lain (PID: 4120 - Skype). Silakan ganti port Apache atau hentikan aplikasi tersebut."
5. **Simulasi Skenario Riil (Real-World Usability Scenarios):**
   - Uji skenario di mana konfigurasi JSON lama kosong atau memiliki struktur berbeda (*sparse data / legacy config*).
   - Uji skenario pengguna baru yang belum menginstal layanan apa pun (*first-time onboarding empty state*).
   - Uji skenario ketiadaan hak akses administrator (UAC) pada aksi yang memodifikasi file `hosts` atau port istimewa.

---

### 9.3 Pilar 3: Security Testing & Defensive Engineering
Keamanan pada aplikasi desktop lokal berfokus pada pencegahan eksploitasi hak istimewa OS dan sanitasi input:
1. **Validasi Batas Input di Pintu Masuk API (API Boundary Validation):**
   - Setiap endpoint di `core/api.py` adalah gerbang antara antarmuka webview (JavaScript) dan eksekusi OS (Python).
   - Validasi ketat tipe data (`isinstance`), panjang string, rentang angka (misal port 1-65535), dan karakter terlarang sebelum menyentuh service mana pun.
2. **Pencegahan Injeksi Perintah OS (Command Injection Guard):**
   - **DILARANG** menggunakan `shell=True` dengan string format atau konkatenasi variabel pengguna.
   - Seluruh pemanggilan `subprocess.Popen` atau `subprocess.run` **WAJIB** berupa list argumen terpisah (`["mysql.exe", "-u", user, "-p" + password]`).
3. **Proteksi Path Traversal:**
   - Semua input yang merepresentasikan path direktori/file wajib dinormalisasi dengan `os.path.realpath()` dan divalidasi apakah berada di bawah direktori akar yang diizinkan (misal `bin/`, `data/`, `www/`).
4. **Sanitasi Komunikasi JavaScript (XSS Prevention):**
   - Saat memanggil `window.evaluate_js()` dari Python, selalu bungkus payload dengan `json.dumps()` agar tanda kutip dan karakter khusus ter-escape dengan benar.
5. **Ketahanan Integritas Data & Proteksi Sumber Daya Kritis:**
   - Hindari penulisan konfigurasi secara langsung yang berisiko merusak file jika aplikasi terhenti mendadak.
   - Proteksi database sistem default (seperti `information_schema`, `mysql`, `sys`, `postgres`) agar tidak dapat dihapus atau di-drop melalui antarmuka schema manager.
   - Terapkan isolasi registry Windows pada saat pengujian (Rule 34).

---

### 9.4 Pilar 4: Clean Code, DRY & Reusable Components
Kualitas kode menentukan kemudahan perawatan dan mencegah akumulasi *technical debt*:
1. **Single Responsibility Principle (SRP):**
   - Satu file, satu kelas, satu tujuan spesifik. Di Python, pisahkan API facade (`core/api.py`), logika modul (`core/services/*.py`), dan parser/helper file (`core/utils/*.py`).
   - Pecah fungsi yang melebihi 40 baris atau memiliki lebih dari 2 tingkat indentasi nested menjadi sub-metode privat (`_helper`).
2. **Reusable Component First:**
   - Sebelum membuat elemen UI baru di React, selalu periksa pustaka komponen yang sudah tersedia:
     - Modal: `<Modal>` (`frontend/src/components/Modal.tsx`)
     - Header: `<PageHeader>` (`frontend/src/components/PageHeader.tsx`)
     - Loading: `<SkeletonCard>`, `<SkeletonForm>`, `<SkeletonDocument>` (`frontend/src/components/skeleton/`)
     - Feedback: `showToast` via `useToast()`, `<BackgroundProgressWidget>`
     - Form: `<Select>` (`frontend/src/components/Select.tsx`)
3. **Isolasi State Input Berfrekuensi Tinggi (Rule 7):**
   - Kolom teks yang menerima ketukan keyboard cepat (seperti pencarian, filter, live query, input chat AI) **dilarang** ditempatkan langsung di komponen induk yang merender list besar.
   - Isolasikan state ketikan di komponen anak terdedikasi dan gunakan `React.memo` pada item list untuk mencegah lag pengetikan.
4. **Pengetikan Ketat & Pemrograman Defensif (Defensive Coding - Rule 25):**
   - Gunakan `read_json(path, default_type)` untuk memastikan tipe data JSON sesuai harapan.
   - Jangan pernah memanggil fungsi manipulasi string (`.split()`, `.trim()`, `.replaceAll()`) tanpa memastikan nilainya bertipe string non-null terlebih dahulu (contoh pelajaran kasus: bug #88).
5. **Zero SonarQube Smells & 100% i18n Parity:**
   - Kode baru tidak boleh memicu code smell, cognitive complexity warning, atau security hotspot baru di SonarQube.
   - Setiap teks baru wajib berupa translation key yang terdaftar di `locales/en/translation.json` **DAN** `locales/id/translation.json`.

---

### 9.5 Panduan Penerapan saat Menyusun Rencana Kerja (`/plan`)
Ketika pengguna meminta `/plan` atau asisten AI menyusun rancangan fitur, struktur dokumen rencana kerja **wajib menyertakan tinjauan analisis multi-dimensi**:
- Bagian **User Experience & HCI Considerations**: Menguraikan alur interaksi, transparansi status, pencegahan salah klik, dan ergonomi desktop.
- Bagian **Usability & Edge Case Matrix**: Menguraikan simulasi skenario riil (data kosong, network offline, data korup, permission error).
- Bagian **Security & Defensive Design**: Menguraikan validasi input, sanitasi subprocess, proteksi path traversal, dan proteksi integritas data.
- Bagian **Architecture, Clean Code & Component Reuse**: Menguraikan komponen reusable yang dipakai, pembagian fungsi SRP, dan strategi pencegahan duplikasi kode.
