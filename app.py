import os
import uuid
from functools import wraps
from flask import (Flask, render_template, request, redirect,
                   url_for, session, flash, abort)
from werkzeug.security import generate_password_hash

from database import get_db, init_db
from model import (Pengguna, buat_pengguna, Politikus, Jabatan,
                   JENIS_BERITA, SENTIMEN_VALID, buat_berita,
                   AnalisisRekamJejak)

app = Flask(__name__)
app.secret_key = "b632bdebd4e9c215b24e833f25e01c88"

# ------------------------------------------------------------
# Pengaturan upload foto
# ------------------------------------------------------------
FOLDER_UPLOAD = os.path.join(app.root_path, "static", "uploads")
EKSTENSI_BOLEH = {"png", "jpg", "jpeg", "webp"}
os.makedirs(FOLDER_UPLOAD, exist_ok=True)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024  # maksimal 2 MB


@app.errorhandler(413)
def file_terlalu_besar(e):
    flash("Ukuran file terlalu besar (maksimal 2 MB).", "error")
    return redirect(request.referrer or url_for("index"))


def simpan_foto(file):
    """Simpan foto upload dengan nama acak. Kembalikan (nama_file, pesan_error)."""
    if file is None or file.filename == "":
        return None, None
    ekstensi = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ekstensi not in EKSTENSI_BOLEH:
        return None, "Format foto harus PNG, JPG, JPEG, atau WEBP."
    nama_file = f"{uuid.uuid4().hex}.{ekstensi}"
    file.save(os.path.join(FOLDER_UPLOAD, nama_file))
    return nama_file, None


def hapus_file_foto(nama_file):
    """Hapus file foto lama dari folder upload (kalau ada)."""
    if nama_file:
        path = os.path.join(FOLDER_UPLOAD, os.path.basename(nama_file))
        if os.path.exists(path):
            os.remove(path)


# ------------------------------------------------------------
# Helper login
# ------------------------------------------------------------
def pengguna_sekarang():
    uid = session.get("user_id")
    if not uid:
        return None
    conn = get_db()
    row = conn.execute("SELECT * FROM pengguna WHERE id = ?", (uid,)).fetchone()
    conn.close()
    return buat_pengguna(row) if row else None


@app.context_processor
def kirim_user_ke_template():
    return {"user": pengguna_sekarang()}


def login_required(f):
    @wraps(f)
    def bungkus(*args, **kwargs):
        if pengguna_sekarang() is None:
            flash("Silakan login dulu.", "error")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return bungkus


def admin_required(f):
    @wraps(f)
    def bungkus(*args, **kwargs):
        user = pengguna_sekarang()
        if user is None:
            flash("Silakan login dulu.", "error")
            return redirect(url_for("login"))
        if not user.bisa_kelola_data():
            abort(403)
        return f(*args, **kwargs)
    return bungkus


def angka_atau_none(teks):
    teks = (teks or "").strip()
    return int(teks) if teks.isdigit() else None


# ------------------------------------------------------------
# Auth: register, login, logout
# ------------------------------------------------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        calon = Pengguna(username, "")
        errors = calon.validasi()
        if len(password) < 6:
            errors.append("Password minimal 6 karakter.")
        if not errors:
            conn = get_db()
            ada = conn.execute("SELECT id FROM pengguna WHERE username = ?", (username,)).fetchone()
            if ada:
                errors.append("Username sudah dipakai.")
            else:
                conn.execute(
                    "INSERT INTO pengguna (username, password_hash, peran) VALUES (?, ?, 'pengunjung')",
                    (username, generate_password_hash(password)),
                )
                conn.commit()
                conn.close()
                flash("Registrasi berhasil, silakan login.", "ok")
                return redirect(url_for("login"))
            conn.close()
        for e in errors:
            flash(e, "error")
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        conn = get_db()
        row = conn.execute("SELECT * FROM pengguna WHERE username = ?", (username,)).fetchone()
        conn.close()
        if row:
            pengguna = buat_pengguna(row)
            if pengguna.cek_password(password):
                session["user_id"] = pengguna.id
                return redirect(url_for("index"))
        flash("Username atau password salah.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ------------------------------------------------------------
# Politikus: READ (daftar + detail)
# ------------------------------------------------------------
@app.route("/")
@login_required
def index():
    q = request.args.get("q", "").strip()
    conn = get_db()
    if q:
        rows = conn.execute(
            "SELECT * FROM politikus WHERE nama LIKE ? OR partai LIKE ? ORDER BY nama",
            (f"%{q}%", f"%{q}%"),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM politikus ORDER BY nama").fetchall()
    conn.close()
    daftar = [Politikus.dari_row(r) for r in rows]
    return render_template("index.html", daftar=daftar, q=q)


@app.route("/politikus/<int:pid>")
@login_required
def detail(pid):
    conn = get_db()
    row = conn.execute("SELECT * FROM politikus WHERE id = ?", (pid,)).fetchone()
    if row is None:
        conn.close()
        abort(404)
    jabatan_rows = conn.execute(
        "SELECT * FROM jabatan WHERE politikus_id = ? ORDER BY tahun_mulai", (pid,)
    ).fetchall()
    berita_rows = conn.execute(
        "SELECT * FROM berita WHERE politikus_id = ? ORDER BY tanggal DESC", (pid,)
    ).fetchall()
    conn.close()
    politikus = Politikus.dari_row(row)
    jabatan = [Jabatan.dari_row(r) for r in jabatan_rows]
    berita = [buat_berita(r) for r in berita_rows]
    analisis = AnalisisRekamJejak(berita)
    return render_template("detail.html", p=politikus, jabatan=jabatan,
                           berita=berita, analisis=analisis)


# ------------------------------------------------------------
# Politikus: CREATE, UPDATE, DELETE (admin)
# ------------------------------------------------------------
@app.route("/politikus/tambah", methods=["GET", "POST"])
@admin_required
def tambah_politikus():
    if request.method == "POST":
        p = Politikus(
            request.form.get("nama"), request.form.get("partai"), request.form.get("bio"),
            hoaks=request.form.get("hoaks") == "1",
            link_cek_fakta=request.form.get("link_cek_fakta"),
        )
        errors = p.validasi()
        if not errors:
            nama_foto, err_foto = simpan_foto(request.files.get("foto"))
            if err_foto:
                errors.append(err_foto)
            elif nama_foto:
                p.foto = nama_foto
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("form_politikus.html", p=p, judul="Tambah Politikus")
        conn = get_db()
        conn.execute(
            "INSERT INTO politikus (nama, partai, bio, foto, hoaks, link_cek_fakta) "
            "VALUES (:nama, :partai, :bio, :foto, :hoaks, :link_cek_fakta)",
            p.to_dict(),
        )
        conn.commit()
        conn.close()
        flash("Politikus berhasil ditambahkan.", "ok")
        return redirect(url_for("index"))
    return render_template("form_politikus.html", p=Politikus(""), judul="Tambah Politikus")


@app.route("/politikus/<int:pid>/ubah", methods=["GET", "POST"])
@admin_required
def ubah_politikus(pid):
    conn = get_db()
    row = conn.execute("SELECT * FROM politikus WHERE id = ?", (pid,)).fetchone()
    if row is None:
        conn.close()
        abort(404)
    p = Politikus.dari_row(row)
    if request.method == "POST":
        foto_lama = p.foto
        p.nama = request.form.get("nama")
        p.partai = request.form.get("partai")
        p.bio = request.form.get("bio")
        p.hoaks = request.form.get("hoaks") == "1"
        p.link_cek_fakta = request.form.get("link_cek_fakta")
        errors = p.validasi()
        nama_foto = None
        if not errors:
            nama_foto, err_foto = simpan_foto(request.files.get("foto"))
            if err_foto:
                errors.append(err_foto)
        if errors:
            conn.close()
            for e in errors:
                flash(e, "error")
            return render_template("form_politikus.html", p=p, judul="Ubah Politikus")
        if nama_foto:
            p.foto = nama_foto
        conn.execute(
            "UPDATE politikus SET nama = :nama, partai = :partai, bio = :bio, "
            "foto = :foto, hoaks = :hoaks, link_cek_fakta = :link_cek_fakta WHERE id = :id",
            p.to_dict(),
        )
        conn.commit()
        conn.close()
        if nama_foto:
            hapus_file_foto(foto_lama)
        flash("Data politikus diperbarui.", "ok")
        return redirect(url_for("detail", pid=pid))
    conn.close()
    return render_template("form_politikus.html", p=p, judul="Ubah Politikus")


@app.route("/politikus/<int:pid>/hapus", methods=["POST"])
@admin_required
def hapus_politikus(pid):
    conn = get_db()
    row = conn.execute("SELECT foto FROM politikus WHERE id = ?", (pid,)).fetchone()
    conn.execute("DELETE FROM politikus WHERE id = ?", (pid,))
    conn.commit()
    conn.close()
    if row:
        hapus_file_foto(row["foto"])
    flash("Politikus (beserta jabatan dan beritanya) dihapus.", "ok")
    return redirect(url_for("index"))


# ------------------------------------------------------------
# Jabatan: tambah, hapus (admin)
# ------------------------------------------------------------
@app.route("/politikus/<int:pid>/jabatan/tambah", methods=["GET", "POST"])
@admin_required
def tambah_jabatan(pid):
    conn = get_db()
    row = conn.execute("SELECT * FROM politikus WHERE id = ?", (pid,)).fetchone()
    if row is None:
        conn.close()
        abort(404)
    p = Politikus.dari_row(row)
    if request.method == "POST":
        j = Jabatan(
            pid,
            request.form.get("nama_jabatan"),
            angka_atau_none(request.form.get("tahun_mulai")),
            angka_atau_none(request.form.get("tahun_selesai")),
        )
        errors = j.validasi()
        if errors:
            for e in errors:
                flash(e, "error")
        else:
            conn.execute(
                "INSERT INTO jabatan (politikus_id, nama_jabatan, tahun_mulai, tahun_selesai) "
                "VALUES (:politikus_id, :nama_jabatan, :tahun_mulai, :tahun_selesai)",
                j.to_dict(),
            )
            conn.commit()
            conn.close()
            flash("Jabatan ditambahkan.", "ok")
            return redirect(url_for("detail", pid=pid))
    conn.close()
    return render_template("form_jabatan.html", p=p)


@app.route("/jabatan/<int:jid>/hapus", methods=["POST"])
@admin_required
def hapus_jabatan(jid):
    conn = get_db()
    row = conn.execute("SELECT politikus_id FROM jabatan WHERE id = ?", (jid,)).fetchone()
    if row is None:
        conn.close()
        abort(404)
    pid = row["politikus_id"]
    conn.execute("DELETE FROM jabatan WHERE id = ?", (jid,))
    conn.commit()
    conn.close()
    flash("Jabatan dihapus.", "ok")
    return redirect(url_for("detail", pid=pid))


# ------------------------------------------------------------
# Berita: CREATE, UPDATE, DELETE (admin)
# ------------------------------------------------------------
def bentuk_berita_dari_form(pid, bid=None):
    f = request.form
    kelas = JENIS_BERITA.get(f.get("jenis", ""))
    if kelas is None:
        return None
    return kelas(f.get("judul"), f.get("media"), f.get("tanggal"), f.get("sentimen"),
                 pid, f.get("url"), f.get("ringkasan"), bid)


@app.route("/politikus/<int:pid>/berita/tambah", methods=["GET", "POST"])
@admin_required
def tambah_berita(pid):
    conn = get_db()
    row = conn.execute("SELECT * FROM politikus WHERE id = ?", (pid,)).fetchone()
    if row is None:
        conn.close()
        abort(404)
    p = Politikus.dari_row(row)
    if request.method == "POST":
        b = bentuk_berita_dari_form(pid)
        errors = ["Jenis berita tidak valid."] if b is None else b.validasi()
        if errors:
            for e in errors:
                flash(e, "error")
        else:
            conn.execute(
                "INSERT INTO berita (politikus_id, judul, media, tanggal, url, ringkasan, jenis, sentimen) "
                "VALUES (:politikus_id, :judul, :media, :tanggal, :url, :ringkasan, :jenis, :sentimen)",
                b.to_dict(),
            )
            conn.commit()
            conn.close()
            flash("Berita ditambahkan.", "ok")
            return redirect(url_for("detail", pid=pid))
    conn.close()
    return render_template("form_berita.html", p=p, b=None, jenis_list=JENIS_BERITA,
                           sentimen_list=SENTIMEN_VALID, judul="Tambah Berita")


@app.route("/berita/<int:bid>/ubah", methods=["GET", "POST"])
@admin_required
def ubah_berita(bid):
    conn = get_db()
    row = conn.execute("SELECT * FROM berita WHERE id = ?", (bid,)).fetchone()
    if row is None:
        conn.close()
        abort(404)
    pid = row["politikus_id"]
    prow = conn.execute("SELECT * FROM politikus WHERE id = ?", (pid,)).fetchone()
    p = Politikus.dari_row(prow)
    b = buat_berita(row)
    if request.method == "POST":
        baru = bentuk_berita_dari_form(pid, bid)
        errors = ["Jenis berita tidak valid."] if baru is None else baru.validasi()
        if errors:
            for e in errors:
                flash(e, "error")
        else:
            conn.execute(
                "UPDATE berita SET judul=:judul, media=:media, tanggal=:tanggal, url=:url, "
                "ringkasan=:ringkasan, jenis=:jenis, sentimen=:sentimen WHERE id=:id",
                baru.to_dict(),
            )
            conn.commit()
            conn.close()
            flash("Berita diperbarui.", "ok")
            return redirect(url_for("detail", pid=pid))
    conn.close()
    return render_template("form_berita.html", p=p, b=b, jenis_list=JENIS_BERITA,
                           sentimen_list=SENTIMEN_VALID, judul="Ubah Berita")


@app.route("/berita/<int:bid>/hapus", methods=["POST"])
@admin_required
def hapus_berita(bid):
    conn = get_db()
    row = conn.execute("SELECT politikus_id FROM berita WHERE id = ?", (bid,)).fetchone()
    if row is None:
        conn.close()
        abort(404)
    pid = row["politikus_id"]
    conn.execute("DELETE FROM berita WHERE id = ?", (bid,))
    conn.commit()
    conn.close()
    flash("Berita dihapus.", "ok")
    return redirect(url_for("detail", pid=pid))


# ------------------------------------------------------------
# Bandingkan 2-3 politikus
# ------------------------------------------------------------
@app.route("/bandingkan")
@login_required
def bandingkan():
    conn = get_db()
    semua = [Politikus.dari_row(r) for r in
             conn.execute("SELECT * FROM politikus ORDER BY nama").fetchall()]
    ids = request.args.getlist("id", type=int)[:3]
    hasil = []
    for pid in ids:
        row = conn.execute("SELECT * FROM politikus WHERE id = ?", (pid,)).fetchone()
        if row is None:
            continue
        berita = [buat_berita(r) for r in conn.execute(
            "SELECT * FROM berita WHERE politikus_id = ?", (pid,)).fetchall()]
        jabatan = [Jabatan.dari_row(r) for r in conn.execute(
            "SELECT * FROM jabatan WHERE politikus_id = ? ORDER BY tahun_mulai", (pid,)).fetchall()]
        hasil.append({"p": Politikus.dari_row(row), "jabatan": jabatan,
                      "analisis": AnalisisRekamJejak(berita)})
    conn.close()
    return render_template("bandingkan.html", semua=semua, ids=ids, hasil=hasil)


if __name__ == "__main__":
    init_db()
    app.run(debug=True)