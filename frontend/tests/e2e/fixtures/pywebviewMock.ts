import { expect, type ConsoleMessage, type Page } from '@playwright/test';

export type PywebviewLanguage = 'en' | 'id';
export type PywebviewEventName = 'vylo_log' | 'vylo_progress';
export type PywebviewOverrideHandler = (...args: unknown[]) => unknown | Promise<unknown>;
export type PywebviewOverrideValue = PywebviewOverrideHandler | unknown;

export interface PywebviewMockOptions {
  readonly language?: PywebviewLanguage;
  readonly theme?: string;
  readonly overrides?: Record<string, PywebviewOverrideValue>;
  readonly delayMs?: Record<string, number>;
}

export interface MockCallRecord {
  readonly method: string;
  readonly args: unknown[];
  readonly timestamp: number;
}

export interface MockController {
  readonly calls: Record<string, unknown[][]>;
  readonly callHistory: ReadonlyArray<MockCallRecord>;
  getCalls: (method: string) => unknown[][];
  clearCalls: () => void;
  setOverride: (method: string, value: PywebviewOverrideValue) => void;
  clearOverride: (method: string) => void;
  setDelay: (method: string, delayMs: number) => void;
}

interface MockPhpInstance {
  id: string;
  name: string;
  version: string;
  port: number;
  status: 'running' | 'stopped';
  dir: string;
  memory_limit: string;
}

interface MockDbInstance {
  id: string;
  name: string;
  engine: 'mysql' | 'postgres' | 'redis';
  version: string;
  port: number;
  status: 'running' | 'stopped';
  dataDir: string;
}

interface MockProjectItem {
  id: string;
  name: string;
  domain: string;
  path: string;
  php_version: string;
  php_port: number;
  project_type: 'php' | 'node' | 'python' | 'go' | 'java';
  proxy_port: number | null;
  framework: string;
  host_synced: boolean;
}

interface MockLocalGitRepo {
  name: string;
  path: string;
  origin: 'project' | 'custom' | 'www';
  remote_url: string;
  local_name: string;
  local_email: string;
  global_name: string;
  global_email: string;
  effective_name: string;
  effective_email: string;
  source: 'local' | 'global';
}

interface InternalMockState {
  settings: Record<string, unknown>;
  dashboardConfig: Record<string, unknown>;
  apacheRunning: boolean;
  apacheActiveVersion: string;
  phpInstances: MockPhpInstance[];
  dbInstances: MockDbInstance[];
  projects: MockProjectItem[];
  gitGlobalConfig: { name: string; email: string };
  localRepos: MockLocalGitRepo[];
  mailRunning: boolean;
  mailPort: number;
  webhookRunning: boolean;
  webhookPort: number;
  terminalCounter: number;
  overrides: Map<string, PywebviewOverrideValue>;
  delays: Map<string, number>;
  calls: Record<string, unknown[][]>;
  callHistory: MockCallRecord[];
}

interface PageBindingRecord {
  currentState: InternalMockState;
  themeScriptRouted: boolean;
}

const DISPATCH_BRIDGE_NAME = '__vyloMockRpcDispatch';
const DEMO_UNIX_TIMESTAMP = 1_764_738_000;

const METHOD_ALIASES: Readonly<Record<string, string>> = {
  get_settings: 'get_app_settings',
  get_app_settings: 'get_settings',
  save_settings: 'save_app_settings',
  save_app_settings: 'save_settings',
  get_system_resources: 'get_all_services_status',
  get_all_services_status: 'get_system_resources',
  scan_www_git_repos: 'list_local_git_repos',
  list_local_git_repos: 'scan_www_git_repos',
};

const pageBindings = new WeakMap<Page, PageBindingRecord>();

function isPlainRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function cloneJson<T>(value: T): T {
  if (value === undefined || typeof value === 'function') {
    return value;
  }
  return structuredClone(value);
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, ms);
  });
}

function createInitialMockState(options?: PywebviewMockOptions): InternalMockState {
  const initialLanguage: PywebviewLanguage = options?.language ?? 'en';
  const initialTheme = options?.theme ?? 'vyloserve-dark';
  const globalName = 'Vylo Developer';
  const globalEmail = 'dev@vyloserve.local';

  const overrides = new Map<string, PywebviewOverrideValue>();
  if (options?.overrides) {
    for (const [key, val] of Object.entries(options.overrides)) {
      overrides.set(key, val);
    }
  }

  const delays = new Map<string, number>();
  if (options?.delayMs) {
    for (const [key, ms] of Object.entries(options.delayMs)) {
      delays.set(key, ms);
    }
  }

  return {
    settings: {
      language: initialLanguage,
      theme: initialTheme,
      receive_prerelease_updates: false,
      enable_desktop_notifications: false,
      window_maximized: false,
      default_apache_install_location: 'D:/Projects/Python/vyloserve/www',
      system_log_levels: null,
      system_log_sources: null,
      enable_ai_assistant: true,
      enable_floating_ai: true,
      ai_provider: 'gemini',
      ai_model: 'gemini-3.5-flash-lite',
      ai_doc_model: '',
      ai_api_key: '',
      ai_base_url: 'http://localhost:11434/v1',
      ai_auto_context: true,
      ai_temperature: 0.5,
      sidebar_density: 'normal',
    },
    dashboardConfig: {
      apache: true,
      php: true,
      database: true,
      selected_php: ['8.3.12'],
      selected_database: ['mysql-8.0.36'],
    },
    apacheRunning: true,
    apacheActiveVersion: '2.4.62',
    phpInstances: [
      {
        id: 'php-8.3.12',
        name: 'PHP 8.3.12',
        version: '8.3.12',
        port: 9000,
        status: 'running',
        dir: 'D:/Projects/Python/vyloserve/bin/php/8.3.12',
        memory_limit: '512M',
      },
    ],
    dbInstances: [
      {
        id: 'mysql-8.0.36',
        name: 'MySQL 8.0.36',
        engine: 'mysql',
        version: '8.0.36',
        port: 3306,
        status: 'stopped',
        dataDir: 'D:/Projects/Python/vyloserve/data/mysql/8.0.36',
      },
    ],
    projects: [
      {
        id: 'proj-demo-app',
        name: 'Demo Laravel App',
        domain: 'demo-app.test',
        path: 'D:/Projects/Python/vyloserve/www/demo-app',
        php_version: '8.3.12',
        php_port: 9000,
        project_type: 'php',
        proxy_port: null,
        framework: 'laravel',
        host_synced: true,
      },
    ],
    gitGlobalConfig: {
      name: globalName,
      email: globalEmail,
    },
    localRepos: [
      {
        name: 'demo-app',
        path: 'D:/Projects/Python/vyloserve/www/demo-app',
        origin: 'project',
        remote_url: 'https://github.com/vylo-dev/demo-app.git',
        local_name: '',
        local_email: '',
        global_name: globalName,
        global_email: globalEmail,
        effective_name: globalName,
        effective_email: globalEmail,
        source: 'global',
      },
      {
        name: 'api-service',
        path: 'D:/Projects/Python/vyloserve/www/api-service',
        origin: 'www',
        remote_url: 'https://gitlab.com/work-engineer/api-service.git',
        local_name: 'Work Engineer',
        local_email: 'engineer@company.example',
        global_name: globalName,
        global_email: globalEmail,
        effective_name: 'Work Engineer',
        effective_email: 'engineer@company.example',
        source: 'local',
      },
    ],
    mailRunning: false,
    mailPort: 1025,
    webhookRunning: false,
    webhookPort: 8787,
    terminalCounter: 0,
    overrides,
    delays,
    calls: {},
    callHistory: [],
  };
}

function recordCall(state: InternalMockState, method: string, args: unknown[]): void {
  const safeArgs = cloneJson(args);
  state.calls[method] ??= [];
  state.calls[method].push(safeArgs);

  const alias = METHOD_ALIASES[method];
  if (alias) {
    state.calls[alias] ??= [];
    state.calls[alias].push(cloneJson(args));
  }

  state.callHistory.push({
    method,
    args: cloneJson(args),
    timestamp: Date.now(),
  });
}

function resolveConfiguredEntry<T>(map: Map<string, T>, method: string): { found: boolean; value: T | undefined } {
  if (map.has(method)) {
    return { found: true, value: map.get(method) };
  }
  const alias = METHOD_ALIASES[method];
  if (alias && map.has(alias)) {
    return { found: true, value: map.get(alias) };
  }
  return { found: false, value: undefined };
}

function buildCoreServiceHandlers(
  state: InternalMockState,
): Record<string, (...args: unknown[]) => unknown> {
  const getSystemMetrics = () => ({
    apache: state.apacheRunning,
    php: state.phpInstances.some((item) => item.status === 'running'),
    database: state.dbInstances.some((item) => item.status === 'running'),
    cpu_load: 18,
    ram_usage: 42.5,
    ram_used_gb: 6.8,
    ram_total_gb: 16,
    disk_usage: 54.2,
    disk_free_gb: 118.4,
    disk_total_gb: 256,
    disk_read_mbps: 1.25,
    disk_write_mbps: 0.45,
  });

  const getSettingsResponse = () => ({
    status: 'success',
    data: cloneJson(state.settings),
  });

  const saveSettingsResponse = (patch: unknown) => {
    if (isPlainRecord(patch)) {
      state.settings = { ...state.settings, ...cloneJson(patch) };
    }
    return { status: 'success' };
  };

  const toggleService = (serviceId: unknown, running: boolean) => {
    if (serviceId === 'apache') {
      state.apacheRunning = running;
      return {
        status: 'success',
        message: running ? 'backend.apache.start_success' : 'backend.apache.stopped_success',
      };
    }
    if (serviceId === 'php') {
      state.phpInstances = state.phpInstances.map((inst) => ({
        ...inst,
        status: running ? 'running' : 'stopped',
      }));
      return {
        status: 'success',
        message: running ? 'backend.php.multi_started' : 'backend.php.multi_stopped',
      };
    }
    if (serviceId === 'database') {
      state.dbInstances = state.dbInstances.map((db) => ({
        ...db,
        status: running ? 'running' : 'stopped',
      }));
      return {
        status: 'success',
        message: running ? 'backend.database.started_success' : 'backend.database.stopped_success',
        args: { name: 'Database' },
      };
    }
    return { status: 'success' };
  };

  return {
    // Bootstrap, Settings & Updates
    test_connection: () => ({ status: 'success', message: 'backend.api.connection_success' }),
    check_internet_connection: () => ({ status: 'success', online: true }),
    get_app_version: () => '1.5.0',
    run_startup_health_check: () => ({
      status: 'success',
      test_mode: true,
      healed: [],
      issues: [],
      recovered: [],
      purged: [],
      deferred_offline: [],
    }),
    get_startup_health_report: () => ({
      status: 'success',
      test_mode: true,
      healed: [],
      issues: [],
      recovered: [],
      purged: [],
      deferred_offline: [],
    }),
    get_app_settings: getSettingsResponse,
    get_settings: getSettingsResponse,
    save_app_settings: saveSettingsResponse,
    save_settings: saveSettingsResponse,
    apply_titlebar_theme: () => true,
    show_native_notification: () => ({ status: 'success' }),
    close_app: () => ({ status: 'success' }),
    cancel_installation: () => ({ status: 'success', message: 'backend.common.cancelling' }),
    check_for_updates: () => ({
      status: 'success',
      is_update_available: false,
      message: 'backend.updater.already_latest',
    }),
    get_update_status: () => ({
      is_downloading: false,
      is_ready: false,
      progress_percent: 0,
      progress_text: '',
      progress_args: {},
      result: null,
    }),
    start_download_update: () => ({ status: 'success' }),
    install_update: () => ({ status: 'success', message: 'backend.updater.restarting' }),

    // Dashboard & Global Services
    get_all_services_status: getSystemMetrics,
    get_system_resources: getSystemMetrics,
    get_dashboard_config: () => ({ status: 'success', data: cloneJson(state.dashboardConfig) }),
    save_dashboard_config: (payload: unknown) => {
      if (isPlainRecord(payload)) {
        state.dashboardConfig = { ...state.dashboardConfig, ...cloneJson(payload) };
      }
      return { status: 'success' };
    },
    get_dashboard_summary: () => ({
      status: 'success',
      data: {
        ports: { total_listening: 2, conflicts: [] },
        ssl: { ca_installed: true },
        projects_count: state.projects.length,
        tunnels: { active_count: 0 },
        mail: { unread_count: 1 },
        webhooks: { event_count: 1 },
      },
    }),
    start_service: (serviceId: unknown) => toggleService(serviceId, true),
    stop_service: (serviceId: unknown) => toggleService(serviceId, false),

    // Apache
    get_apache_status: () => ({
      status: 'success',
      installed: true,
      running: state.apacheRunning,
      path: 'D:/Projects/Python/vyloserve/bin/apache/Apache24',
      system_apache: { exists: false, version: '', path: '', running: false },
    }),
    get_apache_installed_versions: () => ({
      status: 'success',
      data: [state.apacheActiveVersion],
      active: state.apacheActiveVersion,
    }),
    get_available_apache: () => ({
      status: 'success',
      data: [
        {
          version: '2.4.62',
          url: 'https://www.apachelounge.com/download/VS17/binaries/httpd-2.4.62-win64-VS17.zip',
          filename: 'httpd-2.4.62-win64-VS17.zip',
        },
        {
          version: '2.4.63',
          url: 'https://www.apachelounge.com/download/VS17/binaries/httpd-2.4.63-win64-VS17.zip',
          filename: 'httpd-2.4.63-win64-VS17.zip',
        },
      ],
    }),
    get_apache_ports_status: () => ({
      status: 'success',
      data: {
        http: { port: 80, status: state.apacheRunning ? 'listening' : 'ready' },
        https: { port: 443, status: state.apacheRunning ? 'listening' : 'ready' },
      },
    }),
    get_apache_log_content: () => ({
      status: 'success',
      content: '[Apache] Server initialized cleanly.\n',
    }),
    set_apache_active_version: (version: unknown) => {
      const ver = typeof version === 'string' && version ? version : state.apacheActiveVersion;
      state.apacheActiveVersion = ver;
      return { status: 'success', message: 'backend.apache.version_changed', args: { version: ver } };
    },
    start_apache_server: () => {
      state.apacheRunning = true;
      return { status: 'success', message: 'backend.apache.start_success' };
    },
    stop_apache_server: () => {
      state.apacheRunning = false;
      return { status: 'success', message: 'backend.apache.stopped_success' };
    },
    restart_apache_server: () => ({ status: 'success', message: 'backend.apache.reloaded' }),
    reload_apache_server: () => ({ status: 'success', message: 'backend.apache.reloaded' }),
    install_apache: (version: unknown) => ({
      status: 'success',
      message: 'backend.apache.install_success',
      args: { version: typeof version === 'string' && version ? version : '2.4.63' },
    }),
    uninstall_apache: () => ({ status: 'success', message: 'backend.apache.uninstall_success' }),
    open_apache_config: () => ({ status: 'success' }),
    open_apache_directory: () => ({ status: 'success' }),
    open_apache_htdocs: () => ({ status: 'success' }),
    open_apache_conf_dir: () => ({ status: 'success' }),
    open_apache_logs_dir: () => ({ status: 'success' }),
    open_apache_file: () => ({ status: 'success' }),

    // PHP
    get_installed_php: () => cloneJson(state.phpInstances),
    get_php_versions: () => ({
      status: 'success',
      data: [
        { version: '8.4.1', filename: 'php-8.4.1-nts-Win32-vs17-x64.zip', name: 'PHP 8.4.1 (NTS x64)' },
        { version: '8.3.14', filename: 'php-8.3.14-nts-Win32-vs16-x64.zip', name: 'PHP 8.3.14 (NTS x64)' },
      ],
    }),
    get_php_config: () => ({
      status: 'success',
      config: {
        port: 9000,
        memory_limit: '512M',
        upload_max_filesize: '64M',
        post_max_size: '64M',
        max_execution_time: '120',
      },
      extensions: [
        { name: 'curl', active: true },
        { name: 'mbstring', active: true },
        { name: 'pdo_mysql', active: true },
        { name: 'openssl', active: true },
        { name: 'gd', active: false },
      ],
    }),
    save_php_config: (version: unknown) => ({
      status: 'success',
      message: 'backend.php.config_updated',
      args: { version: typeof version === 'string' ? version : '8.3.12' },
    }),
    start_php: (version: unknown) => {
      const ver = typeof version === 'string' ? version : '8.3.12';
      state.phpInstances = state.phpInstances.map((inst) =>
        inst.version === ver ? { ...inst, status: 'running' } : inst,
      );
      return { status: 'success', message: 'backend.php.started', args: { version: ver } };
    },
    stop_php: (version: unknown) => {
      const ver = typeof version === 'string' ? version : '8.3.12';
      state.phpInstances = state.phpInstances.map((inst) =>
        inst.version === ver ? { ...inst, status: 'stopped' } : inst,
      );
      return { status: 'success', message: 'backend.php.stopped', args: { version: ver } };
    },
    install_php: (version: unknown) => ({
      status: 'success',
      message: 'backend.php.install_success',
      args: { version: typeof version === 'string' ? version : '8.4.1' },
    }),
    update_php: (_oldVer: unknown, newVer: unknown) => ({
      status: 'success',
      message: 'backend.php.install_success',
      args: { version: typeof newVer === 'string' ? newVer : '8.4.1' },
    }),
    uninstall_php: () => ({ status: 'success', message: 'backend.php.saved' }),
    open_php_ini: () => ({ status: 'success' }),
    open_php_dir: () => ({ status: 'success' }),

    // Database
    get_installed_databases: () => ({ status: 'success', data: cloneJson(state.dbInstances) }),
    discover_orphan_databases: () => ({ status: 'success', data: [] }),
    check_port_in_use: () => false,
    get_available_databases: (engine: unknown) => {
      const eng = typeof engine === 'string' ? engine : 'mysql';
      const verMap: Record<string, string> = { mysql: '8.0.36', postgres: '16.4.0', redis: '7.4.0' };
      const ver = verMap[eng] ?? '8.0.36';
      return {
        status: 'success',
        data: [{ name: `${eng.toUpperCase()} ${ver}`, version: ver, url: `https://downloads.example.org/${eng}-${ver}.zip` }],
      };
    },
    get_db_config: () => ({
      status: 'success',
      data: { port: 3306, max_connections: 151, innodb_buffer_pool_size: '128M' },
      config: { port: 3306, max_connections: 151, innodb_buffer_pool_size: '128M' },
    }),
    save_db_config: () => ({ status: 'success', message: 'backend.database.config_saved_pending' }),
    start_database: (dbId: unknown) => {
      const id = typeof dbId === 'string' ? dbId : 'mysql-8.0.36';
      state.dbInstances = state.dbInstances.map((db) => (db.id === id ? { ...db, status: 'running' } : db));
      return { status: 'success', message: 'backend.database.started_success', args: { name: id } };
    },
    stop_database: (dbId: unknown) => {
      const id = typeof dbId === 'string' ? dbId : 'mysql-8.0.36';
      state.dbInstances = state.dbInstances.map((db) => (db.id === id ? { ...db, status: 'stopped' } : db));
      return { status: 'success', message: 'backend.database.stopped_success' };
    },
    install_database: (engine: unknown, version: unknown) => ({
      status: 'success',
      message: 'backend.database.install_success',
      args: {
        engine: typeof engine === 'string' ? engine : 'mysql',
        version: typeof version === 'string' ? version : '8.0.36',
      },
    }),
    update_database: (_id: unknown, newVer: unknown) => ({
      status: 'success',
      message: 'backend.database.install_success',
      args: { engine: 'Database', version: typeof newVer === 'string' ? newVer : '8.0.40' },
    }),
    uninstall_database: () => ({ status: 'success', message: 'backend.database.stopped_success' }),
    open_db_config_file: () => ({ status: 'success' }),
    open_db_dir: () => ({ status: 'success' }),
    get_database_log_content: () => ({ status: 'success', content: '[DB] Ready for connections.\n' }),
    change_db_credentials: () => ({ status: 'success', message: 'backend.database.password_updated_success' }),
    list_database_schemas: () => ({
      status: 'success',
      data: [{ name: 'vyloserve_app', tables_count: 8, size_mb: 1.4 }],
    }),
    create_database_schema: (_id: unknown, schemaName: unknown) => ({
      status: 'success',
      message: 'backend.database.schema_created_success',
      args: { name: typeof schemaName === 'string' ? schemaName : 'new_schema' },
    }),
    drop_database_schema: (_id: unknown, schemaName: unknown) => ({
      status: 'success',
      message: 'backend.database.schema_dropped_success',
      args: { name: typeof schemaName === 'string' ? schemaName : 'schema' },
    }),
    export_database_schema: (_id: unknown, schemaName: unknown) => ({
      status: 'success',
      message: 'backend.database.schema_export_success',
      args: { name: typeof schemaName === 'string' ? schemaName : 'schema' },
    }),
    import_database_schema: (_id: unknown, schemaName: unknown) => ({
      status: 'success',
      message: 'backend.database.schema_import_success',
      args: { name: typeof schemaName === 'string' ? schemaName : 'schema' },
    }),
    get_redis_stats: () => ({
      status: 'success',
      stats: {
        connected_clients: 1,
        used_memory_human: '1.20M',
        total_keys: 12,
        uptime_in_seconds: 3600,
        hit_rate: 98.5,
      },
    }),
    flush_redis_db: () => ({
      status: 'success',
      message: 'backend.database.redis_flushed',
      args: { port: 6379 },
    }),
  };
}

function buildRuntimesProjectsAndGitHandlers(
  state: InternalMockState,
): Record<string, (...args: unknown[]) => unknown> {
  const listLocalGitRepos = () => ({
    status: 'success',
    repos: cloneJson(state.localRepos),
  });

  return {
    // Runtimes
    get_node_status: () => ({
      installed: true,
      version: '20.18.0',
      subtool: 'npm 10.8.2',
      in_path: true,
      active_version: '20.18.0',
      installed_versions: [
        {
          version: '20.18.0',
          path: 'D:/Projects/Python/vyloserve/bin/node/20.18.0',
          subtool: 'npm 10.8.2',
          is_active: true,
          in_path: true,
        },
      ],
      external: { exists: false, path: '', version: '' },
    }),
    get_python_status: () => ({
      installed: true,
      version: '3.12.7',
      subtool: 'pip 24.2',
      in_path: true,
      active_version: '3.12.7',
      installed_versions: [
        {
          version: '3.12.7',
          path: 'D:/Projects/Python/vyloserve/bin/python/3.12.7',
          subtool: 'pip 24.2',
          is_active: true,
          in_path: true,
        },
      ],
      external: { exists: false, path: '', version: '' },
    }),
    get_java_status: () => ({
      installed: false,
      version: '',
      in_path: false,
      installed_versions: [],
      external: { exists: false, path: '', version: '' },
    }),
    get_go_status: () => ({
      installed: false,
      version: '',
      in_path: false,
      installed_versions: [],
      external: { exists: false, path: '', version: '' },
    }),
    get_available_node_versions: () => ({
      status: 'success',
      data: [
        { value: '20.18.0', label: 'v20.18.0 (LTS)' },
        { value: '22.11.0', label: 'v22.11.0 (Current)' },
      ],
    }),
    get_available_python_versions: () => ({
      status: 'success',
      data: [
        { value: '3.12.7', label: 'Python 3.12.7' },
        { value: '3.13.0', label: 'Python 3.13.0' },
      ],
    }),
    get_available_java_versions: () => ({
      status: 'success',
      data: [{ value: '21.0.5', label: 'Temurin JDK 21.0.5 (LTS)' }],
    }),
    get_available_go_versions: () => ({
      status: 'success',
      data: [{ value: '1.23.3', label: 'Go 1.23.3' }],
    }),
    get_engine_versions: () => ({ status: 'success', data: [] }),
    install_node: (ver: unknown) => ({
      status: 'success',
      message: 'backend.runtimes.node_ready',
      args: { version: typeof ver === 'string' ? ver : '20.18.0' },
    }),
    install_python: () => ({ status: 'success', message: 'backend.runtimes.configuring_environment' }),
    install_java: () => ({ status: 'success', message: 'backend.runtimes.configuring_environment' }),
    install_go: () => ({ status: 'success', message: 'backend.runtimes.configuring_environment' }),
    uninstall_node: () => ({ status: 'success', message: 'backend.runtimes.node_uninstalled' }),
    uninstall_python: () => ({ status: 'success', message: 'backend.runtimes.node_uninstalled' }),
    uninstall_java: () => ({ status: 'success', message: 'backend.runtimes.node_uninstalled' }),
    uninstall_go: () => ({ status: 'success', message: 'backend.runtimes.node_uninstalled' }),
    toggle_global_path: (engine: unknown) => ({
      status: 'success',
      message: 'backend.runtimes.path_updated',
      args: { engine: typeof engine === 'string' ? engine : 'node' },
    }),
    set_active_runtime_version: (engine: unknown) => ({
      status: 'success',
      message: 'backend.runtimes.path_updated',
      args: { engine: typeof engine === 'string' ? engine : 'node' },
    }),
    deactivate_runtime_version: (engine: unknown) => ({
      status: 'success',
      message: 'backend.runtimes.path_updated',
      args: { engine: typeof engine === 'string' ? engine : 'node' },
    }),
    uninstall_runtime_version: () => ({ status: 'success', message: 'backend.runtimes.node_uninstalled' }),
    open_runtime_dir: () => ({ status: 'success' }),

    // Projects, SSL/Hosts, .env & App Logs
    get_projects: () => ({ status: 'success', data: cloneJson(state.projects) }),
    get_all_running_project_servers: () => ({}),
    get_project_server_status: () => ({ running: false, port: null, pid: null }),
    get_project_server_logs: () => ({ status: 'success', logs: '' }),
    start_project_server: () => ({
      status: 'success',
      message: 'backend.project.server_started',
      args: { name: 'Demo Laravel App', port: 8000 },
      port: 8000,
      pid: 9100,
    }),
    stop_project_server: () => ({
      status: 'success',
      message: 'backend.project.server_stopped',
      args: { name: 'Demo Laravel App' },
    }),
    get_project_runtimes_info: () => ({
      status: 'success',
      data: {
        php: { installed: true, in_path: true, version: '8.3.12' },
        node: { installed: true, in_path: true, version: '20.18.0' },
        python: { installed: true, in_path: true, version: '3.12.7' },
        go: { installed: false, in_path: false, version: '' },
        java: { installed: false, in_path: false, version: '' },
      },
    }),
    get_framework_versions: () => ({
      status: 'success',
      data: [{ value: '11.x', label: '11.x (Latest)' }],
    }),
    detect_framework: () => 'laravel',
    create_project: (payload: unknown) => {
      const domain = isPlainRecord(payload) && typeof payload.domain === 'string' ? payload.domain : 'new-app.test';
      return { status: 'success', message: 'backend.project.project_ready', args: { domain } };
    },
    update_project: () => ({ status: 'success', message: 'backend.project.settings_saved' }),
    delete_project: () => ({
      status: 'success',
      message: 'backend.project.project_deleted',
      args: { domain: 'demo-app.test' },
    }),
    fix_project_permissions: () => ({ status: 'success', message: 'backend.project.permissions_fixed' }),
    retry_sync_host: () => ({ status: 'success', message: 'backend.project.domain_synced' }),
    get_ssl_hosts_overview: () => ({
      status: 'success',
      data: {
        ca: {
          installed: true,
          cert_exists: true,
          cert_path: 'D:/Projects/Python/vyloserve/data/ssl/VyloServeRootCA.crt',
          name: 'VyloServe Local Root CA',
        },
        hosts: {
          path: 'C:/Windows/System32/drivers/etc/hosts',
          exists: true,
          is_writable: true,
          entries: state.projects.map((proj) => ({
            id: proj.id,
            name: proj.name,
            domain: proj.domain,
            target_ip: '127.0.0.1',
            is_mapped: true,
            project_type: proj.project_type,
            php_version: proj.php_version,
            ssl_ready: true,
          })),
        },
      },
    }),
    reinstall_root_ca: () => ({ status: 'success', message: 'backend.ssl.ca_trusted_success' }),
    sync_all_hosts: () => ({ status: 'success', message: 'backend.project.hosts_all_synced' }),
    get_project_env_details: () => ({
      status: 'success',
      has_env: true,
      has_example: true,
      env_content: 'APP_NAME=VyloServeDemo\nAPP_ENV=local\n',
      parsed_env: [
        { key: 'APP_NAME', value: 'VyloServeDemo' },
        { key: 'APP_ENV', value: 'local' },
      ],
      missing_keys: [],
    }),
    save_project_env: () => ({ status: 'success', message: 'backend.project.env_saved' }),
    list_project_env_snapshots: () => ({ status: 'success', snapshots: [] }),
    restore_project_env_snapshot: () => ({ status: 'success', message: 'backend.project.env_restored' }),
    sync_project_env_example_keys: () => ({ status: 'success', message: 'backend.project.env_saved' }),
    list_project_log_files: () => ({
      status: 'success',
      log_files: [{ name: 'laravel.log', path: 'storage/logs/laravel.log', size_bytes: 512 }],
    }),
    get_project_app_logs: () => ({
      status: 'success',
      lines: ['[2026-12-03 00:00:00] local.INFO: Application booted.'],
      offset: 54,
    }),
    clear_project_app_log: () => ({ status: 'success', message: 'backend.project.log_cleared' }),

    // Git & GitLab CLI (including Per-Repo Identity & www scanner)
    get_git_status: () => ({
      installed: true,
      version: '2.47.0',
      in_path: true,
      external: { exists: false, path: '', version: '' },
    }),
    get_available_git_versions: () => ({
      status: 'success',
      data: [
        {
          value: 'https://github.com/git-for-windows/git/releases/download/v2.47.0.windows.1/PortableGit-2.47.0-64-bit.7z.exe',
          filename: 'PortableGit-2.47.0-64-bit.7z.exe',
          version_text: '2.47.0',
          label: 'Git 2.47.0 (64-bit)',
        },
      ],
    }),
    install_git: () => ({ status: 'success', message: 'backend.git.install_success' }),
    uninstall_git: () => ({ status: 'success', message: 'backend.git.uninstalled' }),
    toggle_git_path: () => ({ status: 'success', message: 'backend.git.path_updated' }),
    get_git_config: () => ({
      status: 'success',
      data: cloneJson(state.gitGlobalConfig),
    }),
    set_git_config: (name: unknown, email: unknown) => {
      state.gitGlobalConfig = {
        name: typeof name === 'string' ? name : state.gitGlobalConfig.name,
        email: typeof email === 'string' ? email : state.gitGlobalConfig.email,
      };
      return { status: 'success', message: 'backend.git.config_updated' };
    },
    list_local_git_repos: listLocalGitRepos,
    scan_www_git_repos: listLocalGitRepos,
    get_repo_git_config: (repoPath: unknown) => {
      const targetPath = typeof repoPath === 'string' ? repoPath : '';
      const found = state.localRepos.find((repo) => repo.path === targetPath);
      if (found) {
        return {
          status: 'success',
          data: {
            local_name: found.local_name,
            local_email: found.local_email,
            global_name: found.global_name,
            global_email: found.global_email,
            effective_name: found.effective_name,
            effective_email: found.effective_email,
            source: found.source,
          },
        };
      }
      return {
        status: 'success',
        data: {
          local_name: '',
          local_email: '',
          global_name: state.gitGlobalConfig.name,
          global_email: state.gitGlobalConfig.email,
          effective_name: state.gitGlobalConfig.name,
          effective_email: state.gitGlobalConfig.email,
          source: 'global',
        },
      };
    },
    set_repo_git_config: (repoPath: unknown, name: unknown, email: unknown) => {
      const targetPath = typeof repoPath === 'string' ? repoPath : '';
      const cleanName = typeof name === 'string' ? name.trim() : '';
      const cleanEmail = typeof email === 'string' ? email.trim() : '';
      state.localRepos = state.localRepos.map((repo) => {
        if (repo.path !== targetPath) {
          return repo;
        }
        return {
          ...repo,
          local_name: cleanName,
          local_email: cleanEmail,
          effective_name: cleanName || repo.global_name,
          effective_email: cleanEmail || repo.global_email,
          source: cleanName || cleanEmail ? 'local' : 'global',
        };
      });
      return { status: 'success', message: 'backend.git.repo_config_updated' };
    },
    reset_repo_git_config: (repoPath: unknown) => {
      const targetPath = typeof repoPath === 'string' ? repoPath : '';
      state.localRepos = state.localRepos.map((repo) => {
        if (repo.path !== targetPath) {
          return repo;
        }
        return {
          ...repo,
          local_name: '',
          local_email: '',
          effective_name: repo.global_name,
          effective_email: repo.global_email,
          source: 'global',
        };
      });
      return { status: 'success', message: 'backend.git.repo_config_reset' };
    },
    add_custom_git_repo: (repoPath: unknown) => {
      const targetPath = typeof repoPath === 'string' ? repoPath : 'D:/Projects/custom-repo';
      return { status: 'success', message: 'backend.git.repo_imported', path: targetPath };
    },
    remove_custom_git_repo: () => ({ status: 'success', message: 'backend.git.repo_removed' }),
    get_git_accounts: () => ({
      status: 'success',
      accounts: [
        {
          id: 'acc-github-main',
          label: 'Personal GitHub',
          endpoint: 'github.com',
          username: 'vylo-dev',
          email: 'vylo-dev@users.noreply.github.com',
          protocol: 'https',
          auth_mode: 'pat',
          has_token: true,
          masked_token: 'ghp_****abcd',
          ssh_key_path: '',
          is_default: true,
          is_push_active: true,
        },
        {
          id: 'acc-work-gitlab',
          label: 'Work GitLab',
          endpoint: 'gitlab.com',
          username: 'work-engineer',
          email: 'engineer@company.example',
          protocol: 'ssh',
          auth_mode: 'ssh',
          has_token: false,
          masked_token: '',
          ssh_key_path: 'C:/Users/dev/.ssh/id_ed25519',
          is_default: false,
          is_push_active: false,
        },
      ],
    }),
    save_git_account: () => ({
      status: 'success',
      message: 'backend.git.account_saved',
      args: { user: 'vylo-dev', host: 'github.com' },
    }),
    delete_git_account: () => ({
      status: 'success',
      message: 'backend.git.account_deleted',
      args: { user: 'vylo-dev' },
    }),
    set_default_git_account: () => ({
      status: 'success',
      message: 'backend.git.account_default_set',
      args: { user: 'vylo-dev' },
    }),
    get_ssh_keys: () => ({
      status: 'success',
      data: [
        {
          filename: 'id_ed25519.pub',
          path: 'C:/Users/dev/.ssh/id_ed25519',
          type: 'ssh-ed25519',
          comment: 'dev@vyloserve',
          public_key: 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIMockPublicKey dev@vyloserve',
        },
      ],
    }),
    get_git_account_projects: () => ({
      status: 'success',
      data: {
        projects: [
          {
            id: 'repo-1',
            name: 'demo-app',
            full_name: 'vylo-dev/demo-app',
            visibility: 'public',
            web_url: 'https://github.com/vylo-dev/demo-app',
            ssh_url: 'git@github.com:vylo-dev/demo-app.git',
            http_url: 'https://github.com/vylo-dev/demo-app.git',
            default_branch: 'main',
            last_activity_at: '2026-12-01T10:00:00Z',
            account_id: 'acc-github-main',
            host: 'github.com',
            source: 'remote',
          },
        ],
        account_id: 'acc-github-main',
        host: 'github.com',
        username: 'vylo-dev',
        auth_warning: false,
        requires_vpn: false,
        vpn_blocked: false,
        vpn_host: '',
      },
    }),
    get_gitlab_status: () => ({
      installed: true,
      version: '1.48.0',
      path: 'D:/Projects/Python/vyloserve/bin/glab/bin/glab.exe',
      in_path: true,
      is_external: false,
      authenticated: true,
      host: 'gitlab.com',
      username: 'work-engineer',
    }),
    get_available_gitlab_versions: () => ({
      status: 'success',
      data: [{ value: '1.48.0', version_text: '1.48.0', label: 'glab v1.48.0' }],
    }),
    install_gitlab_cli: () => ({
      status: 'success',
      message: 'backend.gitlab.install_success',
      args: { version: '1.48.0' },
    }),
    cancel_gitlab_install: () => ({ status: 'cancelled', message: 'backend.gitlab.install_cancelled' }),
    uninstall_gitlab_cli: () => ({ status: 'success', message: 'backend.gitlab.uninstall_success' }),
    toggle_gitlab_path: () => ({ status: 'success', message: 'backend.gitlab.path_updated' }),
    authenticate_gitlab: () => ({
      status: 'success',
      message: 'backend.gitlab.auth_success',
      args: { host: 'gitlab.com', user: 'work-engineer' },
    }),
    get_gitlab_accounts: () => ({ status: 'success', accounts: [] }),
    set_default_gitlab_account: () => ({
      status: 'success',
      message: 'backend.gitlab.account_switched',
      args: { user: 'work-engineer', host: 'gitlab.com' },
    }),
    remove_gitlab_account: () => ({
      status: 'success',
      message: 'backend.gitlab.logout_success',
      args: { host: 'gitlab.com' },
    }),
    logout_gitlab: () => ({
      status: 'success',
      message: 'backend.gitlab.logout_success',
      args: { host: 'gitlab.com' },
    }),
    get_gitlab_recent_issues: () => ({ status: 'success', issues: [], vpn_blocked: false, vpn_host: '' }),
    get_gitlab_account_projects: () => ({
      status: 'success',
      data: { projects: [], account_id: '', vpn_blocked: false, vpn_host: '' },
    }),
    execute_gitlab_action: () => ({ status: 'success' }),
  };
}

function buildToolsAndUtilitiesHandlers(
  state: InternalMockState,
): Record<string, (...args: unknown[]) => unknown> {
  return {
    // Tunnels
    get_zrok_status: () => ({
      installed: true,
      enabled: false,
      version: '0.4.44',
      env_status: 'disabled',
      active_shares: [],
    }),
    get_available_zrok_versions: () => ({
      status: 'success',
      data: [{ value: '0.4.44', label: 'v0.4.44 (Latest)' }],
    }),
    install_zrok: () => ({ status: 'success', message: 'backend.zrok.install_success' }),
    uninstall_zrok: () => ({ status: 'success', message: 'backend.zrok.uninstalled' }),
    enable_zrok: () => ({ status: 'success', message: 'backend.zrok.enable_success' }),
    disable_zrok: () => ({ status: 'success', message: 'backend.zrok.disable_success' }),
    start_zrok_share: () => ({
      status: 'success',
      message: 'backend.zrok.share_active',
      args: { url: 'https://demo.share.zrok.io' },
    }),
    stop_zrok_share: () => ({ status: 'success', message: 'backend.zrok.disable_success' }),
    get_cloudflare_status: () => ({
      installed: true,
      version: '2024.11.0',
      active_shares: [],
    }),
    get_available_cloudflare_versions: () => ({
      status: 'success',
      data: [{ value: '2024.11.0', label: '2024.11.0 (Latest)' }],
    }),
    install_cloudflare: () => ({ status: 'success', message: 'backend.cloudflare.install_success' }),
    uninstall_cloudflare: () => ({ status: 'success', message: 'backend.cloudflare.uninstalled' }),
    start_cloudflare_share: () => ({
      status: 'success',
      message: 'backend.cloudflare.share_active',
      args: { url: 'https://demo.trycloudflare.com' },
    }),
    stop_cloudflare_share: () => ({ status: 'success', message: 'backend.cloudflare.share_stopped' }),

    // Port Manager
    get_listening_ports: () => ({
      status: 'success',
      data: [
        {
          id: 'TCP-80-4120',
          port: 80,
          protocol: 'TCP',
          local_address: '0.0.0.0:80',
          pid: 4120,
          process_name: 'httpd.exe',
          exe_path: 'D:/Projects/Python/vyloserve/bin/apache/Apache24/bin/httpd.exe',
          cmdline: 'httpd.exe -d D:/Projects/Python/vyloserve/bin/apache/Apache24',
          memory_mb: 24.5,
          is_protected: false,
          is_vylo_managed: true,
        },
        {
          id: 'TCP-9000-4520',
          port: 9000,
          protocol: 'TCP',
          local_address: '127.0.0.1:9000',
          pid: 4520,
          process_name: 'php-cgi.exe',
          exe_path: 'D:/Projects/Python/vyloserve/bin/php/8.3.12/php-cgi.exe',
          cmdline: 'php-cgi.exe -b 127.0.0.1:9000',
          memory_mb: 18.2,
          is_protected: false,
          is_vylo_managed: true,
        },
      ],
    }),
    kill_process_by_pid: (pid: unknown) => ({
      status: 'success',
      message: 'backend.port_manager.killed_success',
      args: { name: 'node.exe', pid: String(pid ?? 0) },
    }),

    // Mail Sandbox
    get_mail_sandbox_status: () => ({
      status: 'success',
      running: state.mailRunning,
      host: '127.0.0.1',
      port: state.mailPort,
      total_messages: 1,
      unread_count: 1,
    }),
    start_mail_sandbox: (port: unknown) => {
      state.mailRunning = true;
      state.mailPort = typeof port === 'number' ? port : 1025;
      return {
        status: 'success',
        message: 'backend.mail_sandbox.started',
        args: { port: state.mailPort },
      };
    },
    stop_mail_sandbox: () => {
      state.mailRunning = false;
      return { status: 'success', message: 'backend.mail_sandbox.stopped' };
    },
    get_mail_sandbox_messages: () => ({
      status: 'success',
      data: [
        {
          id: 'mail-demo-1',
          subject: 'Welcome to VyloServe Mail Sandbox',
          sender: 'noreply@demo-app.test',
          recipients: ['developer@vyloserve.local'],
          timestamp: DEMO_UNIX_TIMESTAMP,
          size_bytes: 1024,
          attachments_count: 0,
          is_read: false,
          snippet: 'Hello from VyloServe local SMTP server!',
        },
      ],
    }),
    get_mail_sandbox_message_detail: (msgId: unknown) => ({
      status: 'success',
      data: {
        id: typeof msgId === 'string' && msgId ? msgId : 'mail-demo-1',
        subject: 'Welcome to VyloServe Mail Sandbox',
        sender: 'noreply@demo-app.test',
        recipients: ['developer@vyloserve.local'],
        to: ['developer@vyloserve.local'],
        cc: [],
        bcc: [],
        timestamp: DEMO_UNIX_TIMESTAMP,
        size_bytes: 1024,
        attachments_count: 0,
        is_read: true,
        snippet: 'Hello from VyloServe local SMTP server!',
        headers: {
          From: 'noreply@demo-app.test',
          To: 'developer@vyloserve.local',
          Subject: 'Welcome to VyloServe Mail Sandbox',
        },
        text_body: 'Hello from VyloServe local SMTP server!',
        html_body: '<p>Hello from VyloServe local SMTP server!</p>',
        raw_source: 'From: noreply@demo-app.test\r\nTo: developer@vyloserve.local\r\n\r\nHello!',
        attachments: [],
      },
    }),
    delete_mail_sandbox_message: () => ({ status: 'success', message: 'backend.mail_sandbox.deleted' }),
    clear_mail_sandbox_messages: () => ({ status: 'success', message: 'backend.mail_sandbox.cleared' }),
    send_test_mail: () => ({ status: 'success', message: 'backend.mail_sandbox.test_email_sent' }),

    // Webhook Inspector & HTTP Client
    get_webhook_inspector_status: () => ({
      status: 'success',
      running: state.webhookRunning,
      host: '127.0.0.1',
      port: state.webhookPort,
      total_captured: 1,
      tunnel_active: false,
      tunnel_url: '',
      response_config: {
        status_code: 200,
        content_type: 'application/json',
        body: '{"status": "ok"}',
      },
    }),
    start_webhook_listener: (port: unknown) => {
      state.webhookRunning = true;
      state.webhookPort = typeof port === 'number' ? port : 8787;
      return {
        status: 'success',
        message: 'backend.webhook.started',
        args: { port: state.webhookPort },
      };
    },
    stop_webhook_listener: () => {
      state.webhookRunning = false;
      return { status: 'success', message: 'backend.webhook.stopped' };
    },
    start_webhook_public_tunnel: () => ({
      status: 'success',
      message: 'backend.webhook.tunnel_started',
      args: { url: 'https://webhook.trycloudflare.com' },
    }),
    stop_webhook_public_tunnel: () => ({ status: 'success', message: 'backend.webhook.tunnel_stopped' }),
    get_webhook_history: () => ({
      status: 'success',
      data: [
        {
          id: 'wh-demo-1',
          method: 'POST',
          path: '/webhooks/payment',
          client_ip: '127.0.0.1',
          timestamp: DEMO_UNIX_TIMESTAMP,
          size_bytes: 64,
          is_json: true,
          query_count: 0,
          header_count: 2,
          snippet: '{"event":"payment.succeeded"}',
        },
      ],
    }),
    get_webhook_detail: (webhookId: unknown) => ({
      status: 'success',
      data: {
        id: typeof webhookId === 'string' && webhookId ? webhookId : 'wh-demo-1',
        method: 'POST',
        path: '/webhooks/payment',
        client_ip: '127.0.0.1',
        timestamp: DEMO_UNIX_TIMESTAMP,
        size_bytes: 64,
        is_json: true,
        query_count: 0,
        header_count: 2,
        snippet: '{"event":"payment.succeeded"}',
        headers: { 'Content-Type': 'application/json', 'X-Webhook-Source': 'vyloserve' },
        query_params: {},
        body: '{"event":"payment.succeeded"}',
        json_data: { event: 'payment.succeeded' },
      },
    }),
    clear_webhook_history: () => ({ status: 'success', message: 'backend.webhook.cleared' }),
    set_webhook_response_config: () => ({ status: 'success', message: 'backend.webhook.config_updated' }),
    get_webhook_response_config: () => ({
      status: 'success',
      data: { status_code: 200, content_type: 'application/json', body: '{"status": "ok"}' },
    }),
    send_sample_webhook: () => ({
      status: 'success',
      message: 'backend.webhook.request_captured',
      args: { method: 'POST', path: '/sample' },
    }),
    send_http_request: () => ({
      status: 'success',
      data: {
        status_code: 200,
        reason: 'OK',
        elapsed_ms: 42,
        size_bytes: 27,
        headers: { 'content-type': 'application/json' },
        body: '{"ok":true,"mocked":true}',
        is_json: true,
      },
    }),

    // Terminal
    get_terminal_config: () => ({
      status: 'success',
      config: { default_profile: {}, settings: {} },
    }),
    get_terminal_saved_sessions: () => ({
      status: 'success',
      presets: [],
      workspaces: [],
    }),
    get_terminal_shells: () => [
      {
        id: 'powershell',
        name: 'PowerShell',
        icon: 'terminal',
        available: true,
        path: 'C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe',
        is_default: true,
      },
      {
        id: 'cmd',
        name: 'Command Prompt',
        icon: 'terminal',
        available: true,
        path: 'C:/Windows/System32/cmd.exe',
        is_default: false,
      },
    ],
    get_terminal_runtimes_matrix: () => ({
      php: {
        name: 'PHP',
        has_vyloserve: true,
        has_os: false,
        versions: [
          {
            version: '8.3.12',
            path: 'D:/Projects/Python/vyloserve/bin/php/8.3.12',
            display_name: 'PHP 8.3.12',
          },
        ],
        default_mode: 'vyloserve',
      },
      node: {
        name: 'Node.js',
        has_vyloserve: true,
        has_os: false,
        versions: [
          {
            version: '20.18.0',
            path: 'D:/Projects/Python/vyloserve/bin/node/20.18.0',
            display_name: 'Node.js 20.18.0',
          },
        ],
        default_mode: 'vyloserve',
      },
    }),
    create_terminal_session: (shellId: unknown, cwd: unknown, title: unknown) => {
      state.terminalCounter += 1;
      const resolvedShell = typeof shellId === 'string' && shellId ? shellId : 'powershell';
      const resolvedCwd = typeof cwd === 'string' && cwd ? cwd : 'D:/Projects/Python/vyloserve';
      const resolvedTitle =
        typeof title === 'string' && title ? title : resolvedShell.toUpperCase();
      return {
        status: 'success',
        session: {
          id: `term-session-${state.terminalCounter}`,
          title: resolvedTitle,
          shell_id: resolvedShell,
          cwd: resolvedCwd,
        },
      };
    },
    close_terminal_session: () => ({ status: 'success', message: 'backend.terminal.session_closed' }),
    send_terminal_input: () => ({ status: 'success', message: 'backend.terminal.input_sent' }),
    resize_terminal: () => ({ status: 'success', message: 'backend.terminal.resized' }),
    list_terminal_sessions: () => ({ status: 'success', sessions: [] }),
    get_terminal_session_cwd: () => ({ status: 'success', cwd: 'D:/Projects/Python/vyloserve' }),
    save_terminal_default_profile: () => ({ status: 'success', message: 'backend.terminal.config_saved' }),
    save_terminal_preset: () => ({ status: 'success', message: 'backend.terminal.preset_saved' }),
    delete_terminal_preset: () => ({ status: 'success', message: 'backend.terminal.preset_deleted' }),
    save_terminal_workspace: () => ({ status: 'success', message: 'backend.terminal.workspace_saved' }),
    delete_terminal_workspace: () => ({ status: 'success', message: 'backend.terminal.workspace_deleted' }),
    save_terminal_settings: () => ({ status: 'success', message: 'backend.terminal.settings_saved' }),

    // Markdown Viewer
    md_select_directory: () => null,
    md_register_roots: () => ({ status: 'success' }),
    md_get_tree: () => ({ status: 'success', data: [] }),
    md_get_multi_tree: () => ({ status: 'success', data: [] }),
    md_read_file: () => ({
      status: 'success',
      data: '# Documentation\n\nWelcome to VyloServe Docs Reader.\n',
      content: '# Documentation\n\nWelcome to VyloServe Docs Reader.\n',
    }),
    md_get_media: () => ({ status: 'success', data: '' }),

    // AI Assistant
    ai_get_chat_history: () => ({ status: 'success', data: [] }),
    ai_save_chat_history: () => ({ status: 'success' }),
    ai_clear_chat_history: () => ({ status: 'success', message: 'backend.ai.history_cleared' }),
    ai_get_action_states: () => ({ status: 'success', data: {} }),
    ai_save_action_states: () => ({ status: 'success' }),
    ai_get_usage_stats: () => ({
      status: 'success',
      data: { prompt_tokens: 0, completion_tokens: 0, total_tokens: 0, request_count: 0 },
    }),
    ai_reset_usage_stats: () => ({ status: 'success', message: 'backend.ai.usage_reset_success' }),
    ai_get_available_models: () => ({
      status: 'success',
      data: [{ value: 'gemini-3.5-flash-lite', label: 'Gemini 3.5 Flash-Lite' }],
      tier: 'free',
    }),
    ai_detect_account_tier: () => ({ status: 'success', tier: 'free', is_pro: false }),
    ai_get_doc_provider_info: () => ({
      status: 'success',
      data: { provider: 'gemini', model: 'gemini-3.5-flash-lite', has_key: false },
    }),
    ai_get_server_context: () => ({ status: 'success', data: 'Apache: running, PHP 8.3.12: running' }),
    ai_send_message: () => ({ status: 'success', message_id: 'ai-msg-1' }),
    ai_doc_query: () => ({ status: 'success', message_id: 'doc-ai-msg-1' }),
    ai_abort_generation: () => ({ status: 'success', message: 'backend.ai.aborted' }),
    ai_abort_doc_generation: () => ({ status: 'success', message: 'backend.ai.aborted' }),
    ai_test_connection: () => ({ status: 'success', message: 'backend.ai.connection_success' }),

    // Crypto, File Dialogs & OS Openers
    generate_bcrypt_hash: (_plain: unknown, rounds: unknown, prefix: unknown) => {
      const cost = typeof rounds === 'number' && Number.isFinite(rounds) ? rounds : 10;
      const pref = typeof prefix === 'string' && prefix ? prefix : '2y';
      return {
        status: 'success',
        hash: `$${pref}$${String(cost).padStart(2, '0')}$N9qo8uLOickgx2ZMRZoMyeIjZAgcfl7p92ldGxad68LJZdL17lhWy`,
      };
    },
    verify_bcrypt_hash: () => ({
      status: 'success',
      is_match: true,
      message: 'backend.crypto.verify_match',
    }),
    generate_crypto_ids: (_kind: unknown, count: unknown) => {
      const total = typeof count === 'number' && count > 0 ? Math.min(count, 100) : 1;
      return {
        status: 'success',
        ids: Array.from(
          { length: total },
          (_, idx) => `018f3a2b-7c4e-4f0a-8d1e-${String(idx + 1).padStart(12, '0')}`,
        ),
      };
    },
    generate_text_hashes: () => ({
      status: 'success',
      hashes: {
        md5: '5d41402abc4b2a76b9719d911017c592',
        sha1: 'aaf4c61ddcc5e8a2dabede0f3b482cd9aea9434d',
        sha256: '2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824',
        sha512:
          '9b71d224bd62f3785d96d46ad3ea3d73319bfbc2890caadae2dff72519673ca72323c3d99ba5c11d7c7acc6e14b8c5da0c4663475c2e5c3adef46f73bcdec043',
      },
    }),
    browse_directory: () => null,
    browse_open_file: () => null,
    browse_save_file: () => null,
    save_base64_file: () => ({ status: 'cancelled', message: '' }),
    open_browser: () => ({ status: 'success' }),
    open_external_url: () => ({ status: 'success' }),
    open_in_explorer: () => ({ status: 'success' }),
  };
}

async function dispatchMockRpc(
  state: InternalMockState,
  handlers: Record<string, (...args: unknown[]) => unknown>,
  method: string,
  args: unknown[],
): Promise<unknown> {
  recordCall(state, method, args);

  const delayEntry = resolveConfiguredEntry(state.delays, method);
  if (delayEntry.found && typeof delayEntry.value === 'number' && delayEntry.value > 0) {
    await sleep(delayEntry.value);
  }

  const overrideEntry = resolveConfiguredEntry(state.overrides, method);
  if (overrideEntry.found) {
    const configured = overrideEntry.value;
    if (typeof configured === 'function') {
      return await (configured as PywebviewOverrideHandler)(...args);
    }
    return cloneJson(configured);
  }

  const defaultHandler = handlers[method];
  if (defaultHandler) {
    return defaultHandler(...args);
  }

  return { status: 'success', data: null };
}

export async function installPywebviewMock(
  page: Page,
  options?: PywebviewMockOptions,
): Promise<MockController> {
  const state = createInitialMockState(options);
  let handlers = buildAllHandlers(state);

  const existingBinding = pageBindings.get(page);
  if (existingBinding) {
    existingBinding.currentState = state;
  } else {
    const binding: PageBindingRecord = {
      currentState: state,
      themeScriptRouted: false,
    };
    pageBindings.set(page, binding);

    await page.exposeFunction(DISPATCH_BRIDGE_NAME, async (method: string, rawArgs: unknown[]) => {
      const activeState = binding.currentState;
      handlers = buildAllHandlers(activeState);
      const normalizedArgs = Array.isArray(rawArgs) ? rawArgs : [];
      return await dispatchMockRpc(activeState, handlers, method, normalizedArgs);
    });
  }

  const activeBinding = pageBindings.get(page);
  if (activeBinding && !activeBinding.themeScriptRouted) {
    activeBinding.themeScriptRouted = true;
    await page.route('**/vylo-theme.js', async (route) => {
      const themeValue = String(activeBinding.currentState.settings.theme ?? 'vyloserve-dark');
      await route.fulfill({
        status: 200,
        contentType: 'application/javascript; charset=utf-8',
        body: `window.__VYLO_INITIAL_THEME__ = ${JSON.stringify(themeValue)};\n`,
      });
    });
  }

  const initPayload = {
    bridgeName: DISPATCH_BRIDGE_NAME,
    initialLanguage: String(state.settings.language ?? 'en'),
    initialTheme: String(state.settings.theme ?? 'vyloserve-dark'),
  };

  await page.addInitScript((config) => {
    const win = window as unknown as Record<string, unknown>;

    try {
      if (!sessionStorage.getItem('__vylo_mock_seeded__')) {
        sessionStorage.setItem('__vylo_mock_seeded__', '1');
        localStorage.setItem('i18nextLng', config.initialLanguage);
        localStorage.setItem('vylo_theme', config.initialTheme);
      }
    } catch {
      // Ignore storage access errors on about:blank before origin navigation
    }

    win.__VYLO_INITIAL_THEME__ = config.initialTheme;

    const methodCache = new Map<string, (...callArgs: unknown[]) => Promise<unknown>>();
    const nonRpcProps = new Set([
      'then',
      'catch',
      'finally',
      'toJSON',
      'valueOf',
      'toString',
      'constructor',
      'prototype',
    ]);

    const apiProxy = new Proxy(
      {},
      {
        get(target, prop, receiver) {
          if (typeof prop === 'symbol' || nonRpcProps.has(prop) || prop.startsWith('__')) {
            return Reflect.get(target, prop, receiver);
          }

          const cached = methodCache.get(prop);
          if (cached) {
            return cached;
          }

          const rpcFn = (...callArgs: unknown[]): Promise<unknown> => {
            const bridge = win[config.bridgeName] as
              | ((methodName: string, argsList: unknown[]) => Promise<unknown>)
              | undefined;
            if (typeof bridge !== 'function') {
              return Promise.resolve({ status: 'success', data: null });
            }
            return bridge(prop, callArgs);
          };

          methodCache.set(prop, rpcFn);
          return rpcFn;
        },
        has(_target, prop) {
          if (typeof prop === 'symbol' || nonRpcProps.has(prop) || prop.startsWith('__')) {
            return false;
          }
          return true;
        },
      },
    );

    win.pywebview = { api: apiProxy };
  }, initPayload);

  return {
    get calls(): Record<string, unknown[][]> {
      return state.calls;
    },
    get callHistory(): ReadonlyArray<MockCallRecord> {
      return state.callHistory;
    },
    getCalls(method: string): unknown[][] {
      return state.calls[method] ?? [];
    },
    clearCalls(): void {
      state.calls = {};
      state.callHistory = [];
    },
    setOverride(method: string, value: PywebviewOverrideValue): void {
      state.overrides.set(method, value);
    },
    clearOverride(method: string): void {
      state.overrides.delete(method);
      const alias = METHOD_ALIASES[method];
      if (alias) {
        state.overrides.delete(alias);
      }
    },
    setDelay(method: string, delayMs: number): void {
      if (delayMs <= 0) {
        state.delays.delete(method);
        return;
      }
      state.delays.set(method, delayMs);
    },
  };
}

function buildAllHandlers(
  state: InternalMockState,
): Record<string, (...args: unknown[]) => unknown> {
  return {
    ...buildCoreServiceHandlers(state),
    ...buildRuntimesProjectsAndGitHandlers(state),
    ...buildToolsAndUtilitiesHandlers(state),
  };
}

export async function emitPywebviewEvent(
  page: Page,
  eventName: PywebviewEventName,
  detail: unknown,
): Promise<void> {
  await page.evaluate(
    ({ name, payload }) => {
      window.dispatchEvent(new CustomEvent(name, { detail: payload }));
    },
    { name: eventName, payload: detail },
  );
}

function isErrorAllowed(message: string, allowPatterns: ReadonlyArray<RegExp>): boolean {
  return allowPatterns.some((pattern) => pattern.test(message));
}

export function attachConsoleErrorGuard(
  page: Page,
  allowPatterns: ReadonlyArray<RegExp> = [],
): () => void {
  const unexpectedErrors: string[] = [];

  const handlePageError = (error: Error): void => {
    const formatted = `[pageerror] ${error.message}${error.stack ? `\n${error.stack}` : ''}`;
    if (!isErrorAllowed(formatted, allowPatterns)) {
      unexpectedErrors.push(formatted);
    }
  };

  const handleConsole = (msg: ConsoleMessage): void => {
    if (msg.type() !== 'error') {
      return;
    }
    const loc = msg.location();
    const locationSuffix = loc?.url ? ` (${loc.url}:${loc.lineNumber ?? 0})` : '';
    const formatted = `[console.error] ${msg.text()}${locationSuffix}`;
    if (!isErrorAllowed(formatted, allowPatterns)) {
      unexpectedErrors.push(formatted);
    }
  };

  page.on('pageerror', handlePageError);
  page.on('console', handleConsole);

  return () => {
    expect(
      unexpectedErrors,
      `Unexpected browser runtime/console error(s):\n${unexpectedErrors.join('\n')}`,
    ).toEqual([]);
  };
}
