from __future__ import annotations

import os
import re
import secrets
import shutil
import tempfile
import uuid
from functools import wraps
from pathlib import Path
from typing import Callable, TypeVar

from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)

from common import (
    DEFAULT_QUOTA,
    db,
    directory_size,
    hash_secret,
    init_db,
    make_token,
    registration_open,
    safe_tenant_path,
    tenant_dir,
    utcnow,
    verify_secret,
)

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("TNFS_SECRET_KEY", secrets.token_hex(32)),
    MAX_CONTENT_LENGTH=int(os.environ.get("TNFS_MAX_UPLOAD", str(256 * 1024 * 1024))),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("TNFS_COOKIE_SECURE", "1") == "1",
)

USERNAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{2,31}$")
F = TypeVar("F", bound=Callable)


LANGUAGES = ("pl", "en")

TRANSLATIONS = {
    "pl": {
        "brand_subtitle": "Wieloużytkownikowa przestrzeń dla Atari / FujiNet",
        "files": "Pliki",
        "administration": "Administracja",
        "logout": "Wyloguj",
        "login": "Logowanie",
        "login_field": "Login",
        "password": "Hasło",
        "sign_in": "Zaloguj",
        "no_account": "Nie masz konta?",
        "create_account": "Załóż konto",
        "already_account": "Masz już konto?",
        "login_subtitle": "Zaloguj się do panelu administracyjnego lub swojego konta użytkownika.",
        "login_hero_title": "Przechowuj i udostępniaj pliki przez TNFS",
        "login_hero_text": "Panel do zarządzania plikami, kontami i dostępem dla użytkowników FujiNet. Każdy użytkownik ma własny katalog, własny token TNFS i własny limit miejsca.",
        "own_folder": "Własny katalog",
        "own_folder_text": "Każde konto ma odseparowaną przestrzeń plików.",
        "web_panel": "Panel WWW",
        "web_panel_text": "Wysyłanie i porządkowanie plików, zmiana hasła oraz tokenu TNFS.",
        "fujinet_access": "Dostęp z FujiNet",
        "fujinet_access_text": "Łączenie przez login i token TNFS bez mieszania kont.",
        "new_account": "Nowe konto",
        "register_hero_title": "Załóż konto TNFS Cloud",
        "register_hero_text": "Po rejestracji otrzymasz własny katalog, dostęp do panelu WWW oraz oddzielny token TNFS.",
        "register_subtitle": "Wypełnij formularz, aby utworzyć nowe konto użytkownika.",
        "tnfs_login": "Login TNFS",
        "email": "E-mail",
        "panel_password": "Hasło do panelu",
        "data_isolation": "Izolacja danych",
        "data_isolation_text": "Użytkownicy nie widzą swoich plików nawzajem.",
        "simple_upload": "Proste wysyłanie",
        "simple_upload_text": "Wgrywanie plików ATR, XEX, CAS i innych z panelu WWW.",
        "separate_token": "Oddzielny token TNFS",
        "separate_token_text": "Hasło do panelu i dostęp TNFS są rozdzielone.",
        "user_files": "Pliki użytkownika",
        "path": "Ścieżka",
        "used": "Zajęte",
        "choose_files": "Wybierz pliki",
        "no_file_selected": "Nie wybrano pliku",
        "files_selected": "Wybrano plików: {count}",
        "upload_files": "Wyślij pliki",
        "new_folder": "Nowy katalog",
        "create": "Utwórz",
        "name": "Nazwa",
        "size": "Rozmiar",
        "actions": "Operacje",
        "rename": "Zmień nazwę",
        "delete": "Usuń",
        "delete_confirm": "Usunąć ten element?",
        "empty_directory": "Ten katalog jest pusty.",
        "tnfs_access": "Dostęp TNFS",
        "host_description": "Host: adres serwera, port domyślny",
        "generated_key": "wygenerowany klucz TNFS",
        "mountpoint_description": "Dla klienta bez pól login/hasło można użyć mountpointu",
        "your_key": "TWÓJ_KLUCZ",
        "regenerate_token": "Unieważnij stary i wygeneruj nowy klucz",
        "allow_write": "Zezwól na zapis bezpośrednio przez TNFS",
        "save": "Zapisz",
        "safer_note": "Bezpieczniejszy wariant to zapis tylko przez panel HTTPS i TNFS w trybie odczytu.",
        "current_password": "Bieżące hasło",
        "new_password": "Nowe hasło",
        "change_password": "Zmień hasło",
        "registration_open": "Rejestracja otwarta",
        "user": "Użytkownik",
        "settings": "Ustawienia",
        "active": "Aktywne",
        "read_only": "TNFS tylko do odczytu",
        "quota_mib": "Limit MiB",
        "account_created": "Konto utworzone",
        "new_tnfs_key": "Nowy klucz TNFS",
        "save_key_note": "Zapisz klucz teraz. W bazie jest przechowywany wyłącznie jego hash i później nie da się go odczytać.",
        "tnfs_warning": "TNFS nie szyfruje transmisji. Nie używaj tutaj hasła do panelu ani żadnego ważnego hasła.",
        "go_to_files": "Przejdź do plików",
        "invalid_username": "Login: 3–32 znaki; litery, cyfry, kropka, myślnik lub podkreślenie.",
        "invalid_email": "Niepoprawny adres e-mail.",
        "password_too_short": "Hasło musi mieć co najmniej 10 znaków.",
        "username_or_email_taken": "Login lub e-mail jest już zajęty.",
        "invalid_credentials": "Nieprawidłowy login lub hasło.",
        "files_uploaded": "Pliki zostały wysłane.",
        "new_password_too_short": "Nowe hasło musi mieć co najmniej 10 znaków.",
        "current_password_invalid": "Bieżące hasło jest nieprawidłowe.",
        "panel_password_changed": "Hasło do panelu zostało zmienione.",
        "write_mode_changed": "Ustawienie dotyczy nowych sesji TNFS; zamontuj udział ponownie.",
        "registration_disabled": "Rejestracja jest wyłączona",
    },
    "en": {
        "brand_subtitle": "Multi-tenant storage for Atari / FujiNet",
        "files": "Files",
        "administration": "Administration",
        "logout": "Log out",
        "login": "Login",
        "login_field": "Login",
        "password": "Password",
        "sign_in": "Sign in",
        "no_account": "No account yet?",
        "create_account": "Create account",
        "already_account": "Already have an account?",
        "login_subtitle": "Sign in to the administration panel or your user account.",
        "login_hero_title": "Store and share files over TNFS",
        "login_hero_text": "A panel for managing files, accounts and access for FujiNet users. Each user has a separate folder, TNFS token and storage quota.",
        "own_folder": "Own folder",
        "own_folder_text": "Each account gets its own isolated file space.",
        "web_panel": "Web panel",
        "web_panel_text": "Upload and organize files, change your password and rotate the TNFS token.",
        "fujinet_access": "FujiNet access",
        "fujinet_access_text": "Connect using a login and TNFS token without mixing user spaces.",
        "new_account": "New account",
        "register_hero_title": "Create your TNFS Cloud account",
        "register_hero_text": "After registration you will receive your own folder, web panel access and a separate TNFS token.",
        "register_subtitle": "Complete the form to create a new user account.",
        "tnfs_login": "TNFS login",
        "email": "E-mail",
        "panel_password": "Panel password",
        "data_isolation": "Data isolation",
        "data_isolation_text": "Users cannot see one another's files.",
        "simple_upload": "Simple uploads",
        "simple_upload_text": "Upload ATR, XEX, CAS and other files from the web panel.",
        "separate_token": "Separate TNFS token",
        "separate_token_text": "Panel password and TNFS access are separated.",
        "user_files": "User files",
        "path": "Path",
        "used": "Used",
        "choose_files": "Choose files",
        "no_file_selected": "No file selected",
        "files_selected": "Files selected: {count}",
        "upload_files": "Upload files",
        "new_folder": "New folder",
        "create": "Create",
        "name": "Name",
        "size": "Size",
        "actions": "Actions",
        "rename": "Rename",
        "delete": "Delete",
        "delete_confirm": "Delete this item?",
        "empty_directory": "This directory is empty.",
        "tnfs_access": "TNFS access",
        "host_description": "Host: server address, default port",
        "generated_key": "generated TNFS key",
        "mountpoint_description": "For clients without login/password fields, use mountpoint",
        "your_key": "YOUR_KEY",
        "regenerate_token": "Invalidate the old key and generate a new one",
        "allow_write": "Allow direct write access over TNFS",
        "save": "Save",
        "safer_note": "The safer option is writing only through the HTTPS panel and using TNFS in read-only mode.",
        "current_password": "Current password",
        "new_password": "New password",
        "change_password": "Change password",
        "registration_open": "Registration open",
        "user": "User",
        "settings": "Settings",
        "active": "Active",
        "read_only": "TNFS read-only",
        "quota_mib": "Quota MiB",
        "account_created": "Account created",
        "new_tnfs_key": "New TNFS key",
        "save_key_note": "Save the key now. Only its hash is stored in the database, so it cannot be displayed later.",
        "tnfs_warning": "TNFS does not encrypt traffic. Do not use your panel password or any other important password here.",
        "go_to_files": "Go to files",
        "invalid_username": "Login: 3–32 characters; letters, digits, dot, dash or underscore.",
        "invalid_email": "Invalid e-mail address.",
        "password_too_short": "Password must be at least 10 characters long.",
        "username_or_email_taken": "Username or e-mail is already taken.",
        "invalid_credentials": "Invalid username or password.",
        "files_uploaded": "Files uploaded successfully.",
        "new_password_too_short": "The new password must be at least 10 characters long.",
        "current_password_invalid": "Current password is invalid.",
        "panel_password_changed": "Panel password changed.",
        "write_mode_changed": "This setting affects new TNFS sessions; remount the share.",
        "registration_disabled": "Registration is disabled",
    },
}


def get_language() -> str:
    language = session.get("language", "pl")
    return language if language in LANGUAGES else "pl"


def translate(key: str, **values: object) -> str:
    value = TRANSLATIONS[get_language()].get(key, key)
    return value.format(**values) if values else value


def csrf_token() -> str:
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(24)
        session["csrf_token"] = token
    return token


app.jinja_env.globals["csrf_token"] = csrf_token
app.jinja_env.globals["t"] = translate


@app.before_request
def load_user_and_csrf() -> None:
    g.user = None
    g.language = get_language()
    user_id = session.get("user_id")
    if user_id:
        with db() as conn:
            g.user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if g.user is None or not g.user["active"]:
            session.clear()
            g.user = None

    if request.method == "POST":
        supplied = request.form.get("csrf_token", "")
        expected = session.get("csrf_token", "")
        if not expected or not secrets.compare_digest(supplied, expected):
            abort(400, "Invalid CSRF token")


def login_required(fn: F) -> F:
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper  # type: ignore[return-value]


def admin_required(fn: F) -> F:
    @wraps(fn)
    @login_required
    def wrapper(*args, **kwargs):
        if not g.user["is_admin"]:
            abort(403)
        return fn(*args, **kwargs)
    return wrapper  # type: ignore[return-value]


def clean_name(name: str) -> str:
    name = name.strip()
    if not name or name in {".", ".."} or "/" in name or "\\" in name or "\x00" in name:
        raise ValueError("Invalid file name")
    return name


@app.get("/")
def index():
    return redirect(url_for("dashboard") if g.user else url_for("login"))


@app.get("/language/<code>")
def set_language(code: str):
    if code not in LANGUAGES:
        abort(404)
    session["language"] = code
    destination = request.args.get("next", "")
    if not destination.startswith("/") or destination.startswith("//"):
        destination = url_for("index")
    return redirect(destination)


@app.route("/register", methods=["GET", "POST"])
def register():
    with db() as conn:
        open_registration = registration_open(conn)
    if not open_registration:
        abort(403, translate("registration_disabled"))

    if request.method == "GET":
        return render_template("register.html")

    username = request.form.get("username", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    if not USERNAME_RE.fullmatch(username):
        flash(translate("invalid_username"), "danger")
        return render_template("register.html"), 400
    if "@" not in email or len(email) > 254:
        flash(translate("invalid_email"), "danger")
        return render_template("register.html"), 400
    if len(password) < 10:
        flash(translate("password_too_short"), "danger")
        return render_template("register.html"), 400

    token = make_token()
    tenant_uuid = str(uuid.uuid4())
    root = tenant_dir(tenant_uuid)
    root.mkdir(mode=0o770, parents=True, exist_ok=False)
    try:
        with db() as conn:
            cur = conn.execute(
                """INSERT INTO users
                   (username,email,password_hash,tnfs_token_hash,tenant_uuid,
                    quota_bytes,read_only,active,is_admin,created_at)
                   VALUES (?,?,?,?,?,?,1,1,0,?)""",
                (username, email, hash_secret(password), hash_secret(token),
                 tenant_uuid, DEFAULT_QUOTA, utcnow()),
            )
            user_id = cur.lastrowid
    except Exception as exc:
        shutil.rmtree(root, ignore_errors=True)
        if "UNIQUE" in str(exc).upper():
            flash(translate("username_or_email_taken"), "danger")
            return render_template("register.html"), 409
        raise

    language = get_language()
    session.clear()
    session["user_id"] = user_id
    session["language"] = language
    csrf_token()
    return render_template("token.html", token=token, first_time=True)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    with db() as conn:
        user = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if user and user["active"] and verify_secret(user["password_hash"], password):
            conn.execute("UPDATE users SET last_login_at=? WHERE id=?", (utcnow(), user["id"]))
            language = get_language()
            session.clear()
            session["user_id"] = user["id"]
            session["language"] = language
            csrf_token()
            return redirect(url_for("dashboard"))
    flash(translate("invalid_credentials"), "danger")
    return render_template("login.html"), 401


@app.post("/logout")
def logout():
    language = get_language()
    session.clear()
    session["language"] = language
    return redirect(url_for("login"))


@app.get("/dashboard")
@login_required
def dashboard():
    rel = request.args.get("path", "").strip("/")
    try:
        current = safe_tenant_path(g.user["tenant_uuid"], rel, must_exist=True)
    except (ValueError, FileNotFoundError):
        abort(404)
    if not current.is_dir():
        abort(404)

    root = tenant_dir(g.user["tenant_uuid"]).resolve()
    entries = []
    for path in sorted(current.iterdir(), key=lambda p: (not p.is_dir(), p.name.casefold())):
        if path.is_symlink():
            continue
        entries.append({
            "name": path.name,
            "is_dir": path.is_dir(),
            "size": path.stat().st_size if path.is_file() else None,
        })
    used = directory_size(root)
    parent_rel = ""
    if current != root:
        parent_rel = str(current.parent.relative_to(root))
    return render_template(
        "dashboard.html", entries=entries, rel=rel, parent_rel=parent_rel,
        used=used, quota=g.user["quota_bytes"],
    )


@app.post("/upload")
@login_required
def upload():
    rel = request.form.get("path", "").strip("/")
    current = safe_tenant_path(g.user["tenant_uuid"], rel, must_exist=True)
    if not current.is_dir():
        abort(404)
    files = request.files.getlist("files")
    root = tenant_dir(g.user["tenant_uuid"])
    used = directory_size(root)
    quota = int(g.user["quota_bytes"])

    for item in files:
        if not item or not item.filename:
            continue
        name = clean_name(Path(item.filename).name)
        destination = current / name
        if destination.is_symlink() or (destination.exists() and destination.is_dir()):
            abort(409)
        previous_size = destination.stat().st_size if destination.exists() else 0
        fd, temporary_name = tempfile.mkstemp(prefix=".tnfs-upload-", dir=current)
        temporary = Path(temporary_name)
        written = 0
        try:
            with os.fdopen(fd, "wb") as output:
                while True:
                    chunk = item.stream.read(1024 * 1024)
                    if not chunk:
                        break
                    written += len(chunk)
                    if quota and used - previous_size + written > quota:
                        abort(413, "Quota exceeded")
                    output.write(chunk)
                output.flush()
                os.fsync(output.fileno())
            os.chmod(temporary, 0o660)
            os.replace(temporary, destination)
            used = used - previous_size + written
        finally:
            temporary.unlink(missing_ok=True)
    flash(translate("files_uploaded"), "success")
    return redirect(url_for("dashboard", path=rel))


@app.post("/mkdir")
@login_required
def mkdir():
    rel = request.form.get("path", "").strip("/")
    name = clean_name(request.form.get("name", ""))
    destination = safe_tenant_path(g.user["tenant_uuid"], f"{rel}/{name}")
    destination.mkdir(mode=0o770)
    return redirect(url_for("dashboard", path=rel))


@app.post("/delete")
@login_required
def delete():
    rel = request.form.get("path", "").strip("/")
    name = clean_name(request.form.get("name", ""))
    target = safe_tenant_path(g.user["tenant_uuid"], f"{rel}/{name}", must_exist=True)
    if target.is_dir():
        shutil.rmtree(target)
    else:
        target.unlink()
    return redirect(url_for("dashboard", path=rel))


@app.post("/rename")
@login_required
def rename():
    rel = request.form.get("path", "").strip("/")
    old = clean_name(request.form.get("old", ""))
    new = clean_name(request.form.get("new", ""))
    source = safe_tenant_path(g.user["tenant_uuid"], f"{rel}/{old}", must_exist=True)
    destination = safe_tenant_path(g.user["tenant_uuid"], f"{rel}/{new}")
    if destination.exists():
        abort(409)
    source.rename(destination)
    return redirect(url_for("dashboard", path=rel))


@app.get("/download")
@login_required
def download():
    rel = request.args.get("path", "").strip("/")
    target = safe_tenant_path(g.user["tenant_uuid"], rel, must_exist=True)
    if not target.is_file():
        abort(404)
    return send_file(target, as_attachment=True, download_name=target.name)


@app.post("/account/password")
@login_required
def change_password():
    current = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    if len(new_password) < 10:
        flash(translate("new_password_too_short"), "danger")
        return redirect(url_for("dashboard"))
    if not verify_secret(g.user["password_hash"], current):
        flash(translate("current_password_invalid"), "danger")
        return redirect(url_for("dashboard"))
    with db() as conn:
        conn.execute("UPDATE users SET password_hash=? WHERE id=?",
                     (hash_secret(new_password), g.user["id"]))
    flash(translate("panel_password_changed"), "success")
    return redirect(url_for("dashboard"))


@app.post("/token/regenerate")
@login_required
def regenerate_token():
    token = make_token()
    with db() as conn:
        conn.execute("UPDATE users SET tnfs_token_hash=? WHERE id=?",
                     (hash_secret(token), g.user["id"]))
    return render_template("token.html", token=token, first_time=False)


@app.post("/tnfs/write-mode")
@login_required
def write_mode():
    read_only = 0 if request.form.get("write_enabled") == "1" else 1
    with db() as conn:
        conn.execute("UPDATE users SET read_only=? WHERE id=?", (read_only, g.user["id"]))
    flash(translate("write_mode_changed"), "success")
    return redirect(url_for("dashboard"))


@app.get("/admin")
@admin_required
def admin():
    with db() as conn:
        users = conn.execute("SELECT * FROM users ORDER BY username COLLATE NOCASE").fetchall()
        reg_open = registration_open(conn)
    return render_template("admin.html", users=users, registration_open=reg_open)


@app.post("/admin/user/<int:user_id>")
@admin_required
def admin_user(user_id: int):
    active = 1 if request.form.get("active") == "1" else 0
    read_only = 1 if request.form.get("read_only") == "1" else 0
    try:
        quota_mib = int(request.form.get("quota_mib", "1024"))
    except ValueError:
        abort(400, "Invalid quota")
    quota_mib = min(max(1, quota_mib), 1024 * 1024)
    if user_id == g.user["id"]:
        active = 1  # prevent an administrator from locking out the current session
    with db() as conn:
        conn.execute(
            "UPDATE users SET active=?, read_only=?, quota_bytes=? WHERE id=?",
            (active, read_only, quota_mib * 1024 * 1024, user_id),
        )
    return redirect(url_for("admin"))


@app.post("/admin/registration")
@admin_required
def admin_registration():
    value = "1" if request.form.get("open") == "1" else "0"
    with db() as conn:
        conn.execute(
            "INSERT INTO settings(key,value) VALUES('registration_open',?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (value,),
        )
    return redirect(url_for("admin"))


init_db()
