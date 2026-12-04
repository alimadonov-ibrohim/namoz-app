# Namoz — qo'llanma + backend

Namoz o'qishni o'rganish uchun to'liq qo'llanma: tahorat, namoz tartibi, suralar,
duolar, namoz vaqtlari, qibla, zakot, Ramazon taqvimi, 99 ism, tasbeh, lug'at,
testlar va kunlik kuzatuv. Endi loyiha **FastAPI + SQLite** backend bilan ishlaydi:
kontent bazadan olinadi, foydalanuvchi progressi sinxronlanadi, admin panel mavjud.

## Tarkib

```
app/                 FastAPI backend
  routers/           auth, content, prayer, tracker, admin, misc
  services/          namoz vaqti, hijriy kalendar, masjid, oltin narxi
  models.py          SQLAlchemy modellari
  seed.py            bazani kontent bilan to'ldirish
  main.py            ilova kirish nuqtasi
static/
  index.html         asosiy ilova (1.html + API integratsiya)
  app.js             backend bilan ishlash qatlami
  admin.html         admin panel
  api.css            auth/o'lchov stillari
data/
  seed_content.json  HTML'dan ajratib olingan kontent
  namoz.db           SQLite baza (ishga tushganda yaratiladi)
tools/
  extract_content.mjs  HTML'dan kontentni qayta ajratish
```

## Ishga tushirish (Windows)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py
```

Yoki venvni aktivlashtirmasdan:

```powershell
.\.venv\Scripts\python.exe run.py
```

So'ngra:

- Ilova: <http://localhost:8000>
- Admin panel: <http://localhost:8000/admin>
- API hujjatlari (Swagger): <http://localhost:8000/docs>

Birinchi ishga tushishda `data/namoz.db` yaratiladi, 193 ta kontent elementi va
admin foydalanuvchi qo'shiladi.

## Admin

Standart hisob (`.env` orqali o'zgartiring):

```
ADMIN_EMAIL=admin@namoz.uz
ADMIN_PASSWORD=admin12345
```

`.env.example` faylini `.env` ga nusxalab, kamida `JWT_SECRET` va admin parolini
o'zgartiring:

```powershell
Copy-Item .env.example .env
```

Admin panelda: statistika, kontent CRUD (JSON), foydalanuvchilarni boshqarish,
oltin narxi va sozlamalar.

## API

| Metod | Yo'l | Tavsif |
| --- | --- | --- |
| POST | `/api/auth/register` | Ro'yxatdan o'tish (JWT qaytaradi) |
| POST | `/api/auth/login` | Kirish |
| GET | `/api/auth/me` | Joriy foydalanuvchi |
| PATCH | `/api/auth/me` | Ism/parolni yangilash |
| GET | `/api/prayer-times?latitude=&longitude=&date=&tz=&method=&asr=` | Namoz vaqtlari |
| GET | `/api/qibla?latitude=&longitude=` | Qibla yo'nalishi va Ka'bagacha masofa |
| GET | `/api/ramadan?latitude=&longitude=&tz=&method=&asr=` | Ramazon taqvimi |
| GET | `/api/content` | Barcha kontent turlari bo'yicha |
| GET | `/api/content/{kind}` | Bitta tur (meta bilan) |
| GET | `/api/mosques?latitude=&longitude=&radius_km=` | Yaqin masjidlar (OpenStreetMap) |
| GET | `/api/gold-price?refresh=true` | 1 g oltin narxi (so'm) |
| GET | `/api/tracker?date=` | Kunlik kuzatuv (auth) |
| PUT | `/api/tracker/{date}` | Kuzatuvni yangilash (auth) |
| GET | `/api/tracker/stats?days=30` | Statistika va streak (auth) |
| GET/PUT | `/api/tasbeh?date=` | Tasbeh soni (auth) |
| GET | `/api/admin/stats` | Admin statistika |
| GET | `/api/admin/users` | Foydalanuvchilar |
| PATCH | `/api/admin/users/{id}` | Rol/holatni o'zgartirish |
| GET/POST | `/api/admin/content` | Kontent ro'yxati/yaratish |
| PATCH/DELETE | `/api/admin/content/{id}` | Kontentni tahrirlash/o'chirish |
| PUT | `/api/admin/gold-price` | Oltin narxini qo'lda saqlash |
| GET/PUT/DELETE | `/api/admin/settings[/{key}]` | Sozlamalar |

Namoz vaqti usullari: `MWL`, `DIYANET`, `ISNA`, `KARACHI`, `EGYPT`, `MAKKAH`.
`asr=1` (Hanafiy) yoki `asr=2` (Shofeiy/Molikiy/Hanbaliy).

## Kontentni qayta seed qilish

Agar `1.html` dagi ma'lumotlar o'zgartirilsa:

```powershell
node tools/extract_content.mjs
.\.venv\Scripts\python.exe -m app.seed --force
```

`--force` mavjud kontentni o'chirib, JSON'dan qayta yuklaydi. Admin panelda
kiritilgan o'zgarishlar ham o'chishini unutmang.

## Muhim eslatmalar

- Ilova backend bo'lmasa ham ishlaydi: `index.html` ichidagi ma'lumotlar va
  hisob-kitoblar zaxira variant sifatida saqlanadi.
- Foydalanuvchi kuzatuvi va tasbeh serverga faqat hisobga kirilganda yuboriladi.
- Masjidlar OpenStreetMap Overpass API orqali olinadi; internet kerak.
- Oltin narxi `gold-api.com` va USD/UZS kursidan olinadi; olinmasa admin panelda
  qo'lda kiritilgan qiymat ishlatiladi.
- Ramazon sanalari jadval (tabular) hijriy hisobiga asoslangan — ±1–2 kun farq
  bo'lishi mumkin. Rasmiy e'lon bilan solishtiring.

## Production

```powershell
$env:JWT_SECRET="uzun-tasodifiy-kalit"
$env:ADMIN_PASSWORD="kuchli-parol"
$env:DEBUG="false"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

Oldiga Nginx/Caddy qo'yish tavsiya etiladi. SQLite bitta worker uchun qulay;
ko'p yozuvli yuklamada PostgreSQL'ga o'tish mumkin (`DATABASE_URL`).
