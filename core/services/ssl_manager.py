import os
import sys
from typing import Tuple

from core.utils.system_utils import get_project_root, run_silent_command
from core.utils.file_utils import safe_join_contained, validate_safe_identifier

DOMAIN_PATTERN = r"^[a-zA-Z0-9_-]+(?:\.[a-zA-Z0-9_-]+)*$"

LINUX_OPENSSL_CNF = "/etc/ssl/openssl.cnf"
LINUX_CA_CERT_DEST = "/usr/local/share/ca-certificates/VyloServeRootCA.crt"
MSG_CA_TRUSTED_SUCCESS = "backend.ssl.ca_trusted_success"
MSG_CA_UAC_DENIED = "backend.ssl.ca_uac_denied"
MSG_CA_SETUP_ERROR = "backend.ssl.ca_setup_error"

class SslManager:
    """Manager untuk menciptakan Certificate Authority (CA) dan menandatangani sertifikat HTTPS"""
    def __init__(self, api_ref):
        self.api = api_ref
        self.ssl_dir = os.path.join(get_project_root(), 'data', 'ssl')
        os.makedirs(self.ssl_dir, exist_ok=True)

        self.ca_key = os.path.join(self.ssl_dir, 'VyloServeRootCA.key')
        self.ca_crt = os.path.join(self.ssl_dir, 'VyloServeRootCA.crt')

    @staticmethod
    def _resolve_system_linux_openssl() -> Tuple[str, str]:
        import shutil
        openssl_bin = shutil.which("openssl") or "/usr/bin/openssl"
        openssl_cnf = LINUX_OPENSSL_CNF if os.path.exists(LINUX_OPENSSL_CNF) else ""
        if not os.path.exists(openssl_bin) and not shutil.which("openssl"):
            raise RuntimeError("OpenSSL tidak ditemukan di sistem Linux.")
        return openssl_bin, openssl_cnf

    @staticmethod
    def _resolve_portable_linux_openssl(apache_path: str) -> Tuple[str, str]:
        import shutil
        openssl_bin = os.path.join(apache_path, 'bin', 'openssl')
        if not os.path.exists(openssl_bin):
            openssl_bin = shutil.which("openssl") or "/usr/bin/openssl"
        openssl_cnf = os.path.join(apache_path, 'conf', 'openssl.cnf')
        if not os.path.exists(openssl_cnf):
            openssl_cnf = LINUX_OPENSSL_CNF if os.path.exists(LINUX_OPENSSL_CNF) else ""
        return openssl_bin, openssl_cnf

    def _get_openssl_paths(self) -> Tuple[str, str]:
        status = self.api.apache.get_status()
        if not status.get("installed"):
            raise RuntimeError("Apache belum terinstal. OpenSSL tidak ditemukan.")
        
        apache_path = status.get("path") or ""
        is_system = (
            sys.platform != 'win32'
            and (status.get("system", False) or status.get("system_apache", {}).get("exists", False) or apache_path.startswith(('/usr', '/etc')))
        )
        if is_system:
            return self._resolve_system_linux_openssl()

        if sys.platform == 'win32':
            return os.path.join(apache_path, 'bin', 'openssl.exe'), os.path.join(apache_path, 'conf', 'openssl.cnf')

        return self._resolve_portable_linux_openssl(apache_path)

    def _run_elevated_certutil_windows(self, cert_path: str) -> bool:
        """
        Menjalankan instalasi sertifikat ke root store menggunakan ShellExecuteExW native
        dengan flag SEE_MASK_NOCLOSEPROCESS dan WaitForSingleObject agar eksekusi sinkron dan deterministik.
        """
        import ctypes
        from ctypes import wintypes

        SEE_MASK_NOCLOSEPROCESS = 0x00000040
        INFINITE = 0xFFFFFFFF

        class SHELLEXECUTEINFOW(ctypes.Structure):
            _fields_ = [
                ('cbSize', wintypes.DWORD),
                ('fMask', wintypes.ULONG),
                ('hwnd', wintypes.HWND),
                ('lpVerb', wintypes.LPCWSTR),
                ('lpFile', wintypes.LPCWSTR),
                ('lpParameters', wintypes.LPCWSTR),
                ('lpDirectory', wintypes.LPCWSTR),
                ('nShow', ctypes.c_int),
                ('hInstApp', wintypes.HINSTANCE),
                ('lpIDList', wintypes.LPVOID),
                ('lpClass', wintypes.LPCWSTR),
                ('hkeyClass', wintypes.HKEY),
                ('dwHotKey', wintypes.DWORD),
                ('hIconOrMonitor', wintypes.HANDLE),
                ('hProcess', wintypes.HANDLE)
            ]

        try:
            params = f'-addstore -f "Root" "{cert_path}"'
            sei = SHELLEXECUTEINFOW()
            sei.cbSize = ctypes.sizeof(SHELLEXECUTEINFOW)
            sei.fMask = SEE_MASK_NOCLOSEPROCESS
            sei.hwnd = None
            sei.lpVerb = "runas"
            sei.lpFile = "certutil.exe"
            sei.lpParameters = params
            sei.lpDirectory = None
            sei.nShow = 0  # SW_HIDE

            success = ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(sei))
            if not success or not sei.hProcess:
                return False

            ctypes.windll.kernel32.WaitForSingleObject(sei.hProcess, INFINITE)
            exit_code = wintypes.DWORD()
            ctypes.windll.kernel32.GetExitCodeProcess(sei.hProcess, ctypes.byref(exit_code))
            ctypes.windll.kernel32.CloseHandle(sei.hProcess)
            return exit_code.value == 0
        except Exception:
            return False

    def _trust_ca_in_system_store(self) -> bool:
        if sys.platform == 'win32':
            # Daftarkan ke store LocalMachine dengan hak elevated Administrator secara sinkron.
            # Jangan jalankan 'certutil -user -addstore' tanpa elevasi karena memicu popup modal
            # Win32 Security Warning yang menggantung background process.
            self._run_elevated_certutil_windows(self.ca_crt)

            # Verifikasi ketersediaan di store OS
            if self.is_ca_installed():
                self.api.emit_log(MSG_CA_TRUSTED_SUCCESS, "success")
                return True
            self.api.emit_log(MSG_CA_UAC_DENIED, "error")
            return False

        import shutil, subprocess
        pkexec = shutil.which("pkexec")
        if pkexec:
            copy_res = subprocess.run([pkexec, "cp", self.ca_crt, LINUX_CA_CERT_DEST])
            if copy_res.returncode == 0:
                subprocess.run([pkexec, "update-ca-certificates"])
                if self.is_ca_installed():
                    self.api.emit_log(MSG_CA_TRUSTED_SUCCESS, "success")
                    return True
        self.api.emit_log(MSG_CA_UAC_DENIED, "error")
        return False

    @staticmethod
    def _run_openssl_command(cmd: list) -> None:
        res = run_silent_command(cmd)
        rc = getattr(res, 'returncode', None)
        if isinstance(rc, int) and rc != 0:
            err = (getattr(res, 'stderr', '') or getattr(res, 'stdout', '') or '').strip()
            raise RuntimeError(err or f"OpenSSL command failed with exit code {rc}")

    def setup_root_ca(self) -> bool:
        if os.path.exists(self.ca_key) and os.path.exists(self.ca_crt):
            return True 

        openssl_exe, openssl_cnf = self._get_openssl_paths()
        self.api.emit_log("backend.ssl.creating_root_ca", "info")

        try:
            self._run_openssl_command([openssl_exe, 'genrsa', '-out', self.ca_key, '2048'])
            req_cmd = [
                openssl_exe, 'req', '-x509', '-new', '-nodes', '-key', self.ca_key, 
                '-sha256', '-days', '3650', '-out', self.ca_crt, 
                '-subj', '/CN=VyloServe Local Root CA/O=VyloServe/C=ID',
            ]
            if openssl_cnf and os.path.exists(openssl_cnf):
                req_cmd.extend(['-config', openssl_cnf])
            self._run_openssl_command(req_cmd)

            self.api.emit_log("backend.ssl.requesting_uac", "warn")
            return self._trust_ca_in_system_store()
        except Exception as e:
            self.api.emit_log(MSG_CA_SETUP_ERROR, "error", {"e": str(e)})
            return False

    def is_ca_installed(self) -> bool:
        """Mengecek apakah VyloServe Root CA sudah dipercaya di trust store OS (Machine atau User)"""
        if sys.platform == 'win32':
            try:
                # 1. Periksa store Root LocalMachine
                res_mach = run_silent_command(['certutil', '-store', 'root', 'VyloServe Local Root CA'])
                if res_mach.returncode == 0 and 'VyloServe Local Root CA' in (res_mach.stdout or ''):
                    return True

                # 2. Periksa store Root CurrentUser
                res_user = run_silent_command(['certutil', '-user', '-store', 'root', 'VyloServe Local Root CA'])
                if res_user.returncode == 0 and 'VyloServe Local Root CA' in (res_user.stdout or ''):
                    return True

                # 3. Verifikasi langsung integritas rantai trust berkas CA jika ada di disk
                if os.path.exists(self.ca_crt):
                    res_verify = run_silent_command(['certutil', '-verify', self.ca_crt])
                    if res_verify.returncode == 0:
                        return True

                return False
            except Exception:
                return False
        else:
            return os.path.exists(LINUX_CA_CERT_DEST)

    def install_ca_cert(self) -> dict:
        """Memasang / menginstal ulang sertifikat Root CA ke OS Root store dengan hak administrator"""
        try:
            if not os.path.exists(self.ca_crt) or not os.path.exists(self.ca_key):
                if not self.setup_root_ca():
                    return {"status": "error", "message": "backend.ssl.ca_generate_failed"}

            self.api.emit_log("backend.ssl.requesting_uac", "warn")
            if self._trust_ca_in_system_store():
                return {"status": "success", "message": MSG_CA_TRUSTED_SUCCESS}
            return {"status": "error", "message": MSG_CA_UAC_DENIED}
        except Exception as e:
            self.api.emit_log(MSG_CA_SETUP_ERROR, "error", {"e": str(e)})
            return {"status": "error", "message": MSG_CA_SETUP_ERROR, "args": {"e": str(e)}}

    def _resolve_domain_cert_paths(self, domain: str):
        if not validate_safe_identifier(domain, pattern=DOMAIN_PATTERN):
            return None
        paths = []
        for ext in ('.key', '.csr', '.crt', '.ext'):
            resolved = safe_join_contained(self.ssl_dir, f"{domain}{ext}")
            if not resolved:
                return None
            paths.append(resolved)
        return tuple(paths)

    def generate_domain_cert(self, domain: str) -> Tuple[str, str]:
        resolved_paths = self._resolve_domain_cert_paths(domain)
        if not resolved_paths:
            raise ValueError("Invalid domain for SSL certificate")
        domain_key, domain_csr, domain_crt, domain_ext = resolved_paths

        if not self.setup_root_ca():
            raise RuntimeError("Root CA setup failed")

        if os.path.exists(domain_crt) and os.path.exists(domain_key):
            return domain_crt, domain_key 

        openssl_exe, openssl_cnf = self._get_openssl_paths()

        try:
            self._run_openssl_command([openssl_exe, 'genrsa', '-out', domain_key, '2048'])
            req_cmd = [
                openssl_exe, 'req', '-new', '-key', domain_key, '-out', domain_csr, 
                '-subj', f'/CN={domain}/O=VyloServe Dev/C=ID'
            ]
            if openssl_cnf:
                req_cmd.extend(['-config', openssl_cnf])
            self._run_openssl_command(req_cmd)

            with open(domain_ext, 'w') as f:
                f.write(f"authorityKeyIdentifier=keyid,issuer\nbasicConstraints=CA:FALSE\nkeyUsage = digitalSignature, nonRepudiation, keyEncipherment, dataEncipherment\nsubjectAltName = @alt_names\n[alt_names]\nDNS.1 = {domain}\nDNS.2 = *.{domain}\n")

            self._run_openssl_command([
                openssl_exe, 'x509', '-req', '-in', domain_csr, '-CA', self.ca_crt, 
                '-CAkey', self.ca_key, '-CAcreateserial', '-out', domain_crt, 
                '-days', '3650', '-sha256', '-extfile', domain_ext
            ])

            if os.path.exists(domain_csr): os.remove(domain_csr)
            if os.path.exists(domain_ext): os.remove(domain_ext)
            
            self.api.emit_log("backend.ssl.cert_created", "success", {"domain": domain})
            return domain_crt, domain_key
            
        except Exception as e:
            self.api.emit_log("backend.ssl.cert_failed", "error", {"domain": domain, "e": str(e)})
            raise e

    def delete_domain_cert(self, domain: str) -> bool:
        """Menghapus file sertifikat SSL jika virtual host dihapus"""
        resolved_paths = self._resolve_domain_cert_paths(domain)
        if not resolved_paths:
            return False
        for file_path in resolved_paths:
            if os.path.exists(file_path):
                try: os.remove(file_path)
                except Exception: pass
        return True
