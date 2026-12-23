import sqlite3
from werkzeug.security import generate_password_hash

DB_NAME = "rekam_jejak.db"


def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def tambah_kolom_jika_belum_ada(conn, tabel, kolom, definisi):
    """Menambah kolom baru ke tabel lama tanpa menghapus data yang sudah ada."""
    kolom_ada = [r["name"] for r in conn.execute(f"PRAGMA table_info({tabel})")]
    if kolom not in kolom_ada:
        conn.execute(f"ALTER TABLE {tabel} ADD COLUMN {kolom} {definisi}")


def init_db():
    conn = get_db()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS pengguna (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            peran TEXT NOT NULL DEFAULT 'pengunjung'
        );
        CREATE TABLE IF NOT EXISTS politikus (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nama TEXT NOT NULL,
            partai TEXT,
            bio TEXT
        );
        CREATE TABLE IF NOT EXISTS jabatan (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            politikus_id INTEGER NOT NULL REFERENCES politikus(id) ON DELETE CASCADE,
            nama_jabatan TEXT NOT NULL,
            tahun_mulai INTEGER,
            tahun_selesai INTEGER
        );
        CREATE TABLE IF NOT EXISTS berita (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            politikus_id INTEGER NOT NULL REFERENCES politikus(id) ON DELETE CASCADE,
            judul TEXT NOT NULL,
            media TEXT NOT NULL,
            tanggal TEXT NOT NULL,
            url TEXT,
            ringkasan TEXT,
            jenis TEXT NOT NULL,
            sentimen TEXT NOT NULL
        );
        """
    )
    # Kolom baru untuk fitur foto dan penanda hoaks
    tambah_kolom_jika_belum_ada(conn, "politikus", "foto", "TEXT")
    tambah_kolom_jika_belum_ada(conn, "politikus", "hoaks", "INTEGER NOT NULL DEFAULT 0")
    tambah_kolom_jika_belum_ada(conn, "politikus", "link_cek_fakta", "TEXT")

    admin = conn.execute("SELECT id FROM pengguna WHERE username = 'admin'").fetchone()
    if admin is None:
        conn.execute(
            "INSERT INTO pengguna (username, password_hash, peran) VALUES (?, ?, ?)",
            ("admin", generate_password_hash("admin123"), "admin"),
        )
    conn.commit()
    conn.close()