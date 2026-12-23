from abc import ABC, abstractmethod
from werkzeug.security import check_password_hash


# ============================================================
# ABSTRACTION: class abstrak yang mewajibkan method tertentu
# ============================================================
class Entitas(ABC):
    @abstractmethod
    def to_dict(self):
        """Ubah objek menjadi dictionary (untuk disimpan ke database)."""

    @abstractmethod
    def validasi(self):
        """Kembalikan daftar pesan error (list kosong = data valid)."""


# ============================================================
# PENGGUNA  (ENCAPSULATION + INHERITANCE)
# ============================================================
class Pengguna(Entitas):
    peran = "pengunjung"

    def __init__(self, username, password_hash, id=None):
        self.id = id
        self.username = username
        self.__password_hash = password_hash  # private

    def cek_password(self, password):
        return check_password_hash(self.__password_hash, password)

    def bisa_kelola_data(self):
        return False

    def to_dict(self):
        return {"id": self.id, "username": self.username, "peran": self.peran}

    def validasi(self):
        errors = []
        if len(self.username.strip()) < 3:
            errors.append("Username minimal 3 karakter.")
        return errors


class Admin(Pengguna):
    peran = "admin"

    def bisa_kelola_data(self):
        return True


def buat_pengguna(row):
    kelas = Admin if row["peran"] == "admin" else Pengguna
    return kelas(row["username"], row["password_hash"], row["id"])


# ============================================================
# POLITIKUS (ENCAPSULATION: atribut private + property)
# ============================================================
class Politikus(Entitas):
    def __init__(self, nama, partai="", bio="", id=None,
                 foto="", hoaks=False, link_cek_fakta=""):
        self.id = id
        self.nama = nama
        self.partai = partai
        self.bio = bio
        self.foto = foto
        self.hoaks = hoaks
        self.link_cek_fakta = link_cek_fakta

    @property
    def nama(self):
        return self.__nama

    @nama.setter
    def nama(self, nilai):
        self.__nama = (nilai or "").strip()

    @property
    def partai(self):
        return self.__partai

    @partai.setter
    def partai(self, nilai):
        self.__partai = (nilai or "").strip()

    @property
    def bio(self):
        return self.__bio

    @bio.setter
    def bio(self, nilai):
        self.__bio = (nilai or "").strip()

    @property
    def foto(self):
        return self.__foto

    @foto.setter
    def foto(self, nilai):
        self.__foto = (nilai or "").strip()

    @property
    def hoaks(self):
        return self.__hoaks

    @hoaks.setter
    def hoaks(self, nilai):
        self.__hoaks = bool(nilai)

    @property
    def link_cek_fakta(self):
        return self.__link_cek_fakta

    @link_cek_fakta.setter
    def link_cek_fakta(self, nilai):
        self.__link_cek_fakta = (nilai or "").strip()

    def to_dict(self):
        return {
            "id": self.id,
            "nama": self.nama,
            "partai": self.partai,
            "bio": self.bio,
            "foto": self.foto,
            "hoaks": int(self.hoaks),
            "link_cek_fakta": self.link_cek_fakta,
        }

    def validasi(self):
        errors = []
        if not self.nama:
            errors.append("Nama politikus wajib diisi.")
        if self.hoaks and not self.link_cek_fakta.lower().startswith(("http://", "https://")):
            errors.append("Untuk menandai HOAKS, isi link cek fakta (diawali http:// atau https://).")
        return errors

    @staticmethod
    def dari_row(row):
        return Politikus(row["nama"], row["partai"], row["bio"], row["id"],
                         row["foto"], row["hoaks"], row["link_cek_fakta"])

# ============================================================
# JABATAN
# ============================================================
class Jabatan(Entitas):
    def __init__(self, politikus_id, nama_jabatan, tahun_mulai, tahun_selesai=None, id=None):
        self.id = id
        self.politikus_id = politikus_id
        self.nama_jabatan = (nama_jabatan or "").strip()
        self.tahun_mulai = tahun_mulai
        self.tahun_selesai = tahun_selesai

    def periode(self):
        akhir = self.tahun_selesai if self.tahun_selesai else "sekarang"
        return f"{self.tahun_mulai} - {akhir}"

    def to_dict(self):
        return {
            "politikus_id": self.politikus_id,
            "nama_jabatan": self.nama_jabatan,
            "tahun_mulai": self.tahun_mulai,
            "tahun_selesai": self.tahun_selesai,
        }

    def validasi(self):
        errors = []
        if not self.nama_jabatan:
            errors.append("Nama jabatan wajib diisi.")
        if not self.tahun_mulai:
            errors.append("Tahun mulai wajib diisi (angka).")
        elif self.tahun_selesai and self.tahun_selesai < self.tahun_mulai:
            errors.append("Tahun selesai tidak boleh lebih kecil dari tahun mulai.")
        return errors

    @staticmethod
    def dari_row(row):
        return Jabatan(
            row["politikus_id"], row["nama_jabatan"],
            row["tahun_mulai"], row["tahun_selesai"], row["id"],
        )


# ============================================================
# BERITA  (INHERITANCE + POLYMORPHISM + ABSTRACTION)
# ============================================================
SENTIMEN_VALID = ("positif", "netral", "negatif")
NILAI_SENTIMEN = {"positif": 1, "netral": 0, "negatif": -1}


class Berita(Entitas):
    """Class induk (abstrak). bobot() dan deskripsi() WAJIB diisi oleh turunan."""

    jenis = "umum"

    def __init__(self, judul, media, tanggal, sentimen, politikus_id,
                 url="", ringkasan="", id=None):
        self.id = id
        self.politikus_id = politikus_id
        self.judul = (judul or "").strip()
        self.media = (media or "").strip()
        self.tanggal = (tanggal or "").strip()
        self.url = (url or "").strip()
        self.ringkasan = (ringkasan or "").strip()
        self.sentimen = sentimen  # lewat setter

    @property
    def sentimen(self):
        return self.__sentimen

    @sentimen.setter
    def sentimen(self, nilai):
        self.__sentimen = (nilai or "").strip().lower()

    @abstractmethod
    def bobot(self):
        """Seberapa berat jenis berita ini (beda tiap turunan)."""

    @abstractmethod
    def deskripsi(self):
        """Kalimat singkat pembuka (beda tiap turunan)."""

    def skor(self):
        return NILAI_SENTIMEN.get(self.sentimen, 0) * self.bobot()

    def to_dict(self):
        return {
            "id": self.id,
            "politikus_id": self.politikus_id,
            "judul": self.judul,
            "media": self.media,
            "tanggal": self.tanggal,
            "url": self.url,
            "ringkasan": self.ringkasan,
            "jenis": self.jenis,
            "sentimen": self.sentimen,
        }

    def validasi(self):
        errors = []
        if not self.judul:
            errors.append("Judul berita wajib diisi.")
        if not self.media:
            errors.append("Nama media wajib diisi.")
        if not self.tanggal:
            errors.append("Tanggal berita wajib diisi.")
        if self.sentimen not in SENTIMEN_VALID:
            errors.append("Sentimen harus positif, netral, atau negatif.")
        return errors


class BeritaPrestasi(Berita):
    jenis = "prestasi"

    def bobot(self):
        return 2

    def deskripsi(self):
        return f"Prestasi / capaian: {self.judul}"


class BeritaKebijakan(Berita):
    jenis = "kebijakan"

    def bobot(self):
        return 1

    def deskripsi(self):
        return f"Kebijakan / program: {self.judul}"


class BeritaKontroversi(Berita):
    jenis = "kontroversi"

    def bobot(self):
        return 2

    def deskripsi(self):
        return f"Kontroversi: {self.judul}"


class BeritaHukum(Berita):
    jenis = "hukum"

    def bobot(self):
        return 3

    def deskripsi(self):
        return f"Perkara hukum: {self.judul}"

class BeritaHoaks(Berita):
    jenis = "hoaks"

    def bobot(self):
        return 0

    def deskripsi(self):
        return f"Cek fakta / klarifikasi: {self.judul}"

JENIS_BERITA = {
    "prestasi": BeritaPrestasi,
    "kebijakan": BeritaKebijakan,
    "kontroversi": BeritaKontroversi,
    "hukum": BeritaHukum,
    "hoaks": BeritaHoaks,
}


def buat_berita(row):
    kelas = JENIS_BERITA.get(row["jenis"], BeritaKebijakan)
    return kelas(
        row["judul"], row["media"], row["tanggal"], row["sentimen"],
        row["politikus_id"], row["url"], row["ringkasan"], row["id"],
    )


# ============================================================
# ANALISIS REKAM JEJAK
# ============================================================
class AnalisisRekamJejak:
    def __init__(self, daftar_berita):
        self.__daftar = list(daftar_berita)

    def total(self):
        return len(self.__daftar)

    def jumlah_per_sentimen(self):
        hasil = {s: 0 for s in SENTIMEN_VALID}
        for b in self.__daftar:
            if b.sentimen in hasil:
                hasil[b.sentimen] += 1
        return hasil

    def jumlah_per_jenis(self):
        hasil = {}
        for b in self.__daftar:
            hasil[b.jenis] = hasil.get(b.jenis, 0) + 1
        return hasil

    def jumlah_per_media(self):
        hasil = {}
        for b in self.__daftar:
            nama = b.media.strip().title()
            hasil[b.media] = hasil.get(b.media, 0) + 1
        return hasil

    def total_skor(self):
        # POLYMORPHISM: skor() memanggil bobot() yang berbeda tiap jenis berita
        return sum(b.skor() for b in self.__daftar)

    def ringkasan_teks(self):
        if not self.__daftar:
            return "Belum ada berita yang tercatat."
        s = self.jumlah_per_sentimen()
        return (
            f"Dari {self.total()} berita tercatat: "
            f"{s['positif']} positif, {s['netral']} netral, {s['negatif']} negatif."
        )