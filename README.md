# ExamFlow — English Exam Platform

> O'quv markazlar uchun ingliz tili imtihon platformasi. O'quvchilar onlayn test topshiradi, o'qituvchilar natijalarni real vaqtda kuzatadi.

**Live demo:** [rgn-exam.uz](https://rgn-exam.uz)

<!-- lokal -> GitHub -> server zanjiri sinovi -->

---

## Loyiha haqida

ExamFlow — bu o'quv markazlar uchun maxsus qurilgan imtihon tizimi. Word hujjatlaridan testlar import qilinadi, AI yordamida baholanadi va o'quvchilar Telegram orqali ulanib, onlayn topshiradi. Admin panel orqali barcha jarayon boshqariladi.

## Imkoniyatlar

**O'quvchi uchun**
- Daraja bo'yicha testlar: Beginner → Elementary → Pre-Intermediate → Intermediate → Advanced (IELTS)
- Mid-course va End-course imtihonlari
- Har bir savol turini qo'llab-quvvatlash: ko'p tanlovli, gap to'ldirish, audio topshiriqlar, idiom matching
- Natijalar tarixi va statistika
- Saqlab qo'yilgan savollar
- O'qituvchi baholash panel

**Admin uchun**
- Word (.docx) fayllardan test import qilish
- Import pipeline: ZIP/RAR arxiv → DOC konvertatsiya → parsing → confidence score → NEEDS_REVIEW
- AI grading (ai_grading service)
- Testlarni tahrirlash, variant yaratish, nashr qilish
- Barcha o'quvchilar, urinishlar va audit log ko'rish
- Alembic migratsiyalar

**Telegram bot**
- O'quvchi akkauntini Telegram orqali ulash
- Kontakt orqali raqam tekshiruvi (typed number ishonilmaydi)
- Sign In via Telegram: botdagi Start → 1 soat amal qiladigan shaxsiy havola → avtomatik kirish.
  Avval ulanmagan hisob uchun bot o'quvchining o'z kontaktini so'raydi. Hisob topilmasa,
  Telegram profilidagi nom bilan avtomatik STUDENT hisobi yaratadi. Parolni tiklash uchun mavjud OTP oqimi saqlangan.

Botdagi `/resetaccount` buyrug'i faqat o'z STUDENT hisobini va uning test natijalarini
2 daqiqalik tasdiqlash tugmasidan so'ng o'chiradi. Bekor qilish hisobni saqlaydi;
o'chirishdan keyin kontaktni qayta ulash orqali yangi hisob yaratish mumkin.

### Telegram orqali havola bilan kirishni sozlash

`.env` ichida `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME` va `FRONTEND_URL` ni to'ldiring.
Tokenni Git'ga qo'shmang. `FRONTEND_URL` havolani ochadigan qurilmadan kirish mumkin bo'lgan
manzil bo'lishi kerak: telefonda sinash uchun kompyuterning LAN manzili, production uchun
saytning HTTPS manzili. Backend, PostgreSQL, Redis va bot birga ishlashi kerak.

Saytdagi Telegram tugmasi raqam kiritishni talab qilmaydi. Tasodifiy kirish tokenining
hashi Redis'da 1 soat saqlanadi. Birinchi kirishda havola atomar ravishda o'sha
brauzerning HttpOnly cookie'siga bog'lanadi; boshqa brauzer yoki boshqa hisob uni
qayta ishlata olmaydi. Shu brauzer havolani qayta ochishi mumkin va sessiya birinchi
kirishdan 1 soat saqlanadi. Qayta kirish yoki refresh muddatni uzaytirmaydi.
Sign Out eslab qolish cookie'sini o'chiradi; undan keyin yangi havola kerak.
O'quvchi dashboardga, o'qituvchi monitor paneliga, admin o'z paneliga kiradi.

## Tech Stack

**Backend**
- Python · FastAPI (async)
- PostgreSQL · SQLAlchemy · Alembic
- Redis · Celery (import worker)
- JWT autentifikatsiya

**Frontend**
- Next.js 14 (App Router)
- React 18 · TypeScript
- Tailwind CSS · shadcn/ui

**Bot**
- Python · aiogram 3

**Infra**
- Docker · Docker Compose
- Nginx (reverse proxy)
- Cloudflare Tunnel

## Loyiha tuzilmasi

```
examflow/
├── backend/
│   ├── app/
│   │   ├── api/v1/          # auth, catalog, attempts, admin
│   │   ├── core/            # config, database, security, deps
│   │   ├── models/          # SQLAlchemy domain models
│   │   ├── schemas/         # Pydantic API contracts
│   │   ├── services/        # grading, audit, AI, docx import, telegram, admin_* (thin-router qatlami)
│   │   └── tasks/           # Celery: async DOCX/javob-kaliti import
│   ├── alembic/             # DB migratsiyalar
│   ├── seed/                # Bootstrap: admin, levellar, exam turlari
│   ├── scripts/             # mass import, dedupe, backup, readiness report
│   ├── tests/               # pytest
│   └── requirements.txt
├── frontend/
│   ├── app/
│   │   ├── (auth)/          # sign-in, create-account, forgot-password
│   │   ├── (student)/       # dashboard, exam, saved, settings
│   │   ├── (admin)/         # admin panel, test builder, submissions
│   │   └── (exam)/          # exam runner
│   ├── components/
│   │   ├── exam/            # ExamRunner, AudioPlayer
│   │   ├── admin/           # TestBuilder, ExerciseBuilder, QuestionEditor
│   │   └── dashboard/       # LevelCard, StatCard
│   └── lib/                 # api.ts, types.ts, question-types.ts
├── bot/
│   └── main.py              # aiogram Telegram bot
├── launcher/Windows Run/    # Windows uchun .bat launcher
├── docker-compose.yml
└── docker-compose.prod.yml
```

## API endpointlar

```
Auth
  POST   /api/v1/auth/register
  POST   /api/v1/auth/login
  GET    /api/v1/auth/me

Catalog
  GET    /api/v1/catalog/levels
  GET    /api/v1/catalog/levels/{level}/exam-types
  GET    /api/v1/catalog/variants/{variantId}

Attempts
  POST   /api/v1/attempts
  GET    /api/v1/attempts/{attemptId}
  PATCH  /api/v1/attempts/{attemptId}
  GET    /api/v1/attempts/me

Admin
  GET    /api/v1/admin/students
  GET    /api/v1/admin/submissions
  GET    /api/v1/admin/audit-log
  POST   /api/v1/admin/tests/{variantId}/import-docx   # Celery navbatiga qo'yiladi (202 + job_id)
  GET    /api/v1/admin/import-jobs/{jobId}              # import holatini so'rash (polling)
  PATCH  /api/v1/admin/variants/{id}
```

## Local ishga tushirish

### Docker (eng oson)

```bash
git clone https://github.com/dil5hodbek/rgn-exam.uz.git
cd rgn-exam.uz
cp .env.example .env
# .env ichida TELEGRAM_BOT_TOKEN ni to'ldiring (ixtiyoriy)
docker compose up --build
```

Frontend: http://localhost:13000  
Backend API: http://localhost:18000/docs  
Admin login:  dagi  va 

### Windows lokal xizmatlar (tayyorlangan muhit)

`powershell -ExecutionPolicy Bypass -File "launcher/Start Local.ps1"` tayyorlangan
lokal muhitdagi bazani, Redis-mos Memurai Developer xizmatini, backendni, frontendni
va Telegram polling botini fon rejimida ishga tushiradi. Bu launcher `.local/` dagi
oldindan tayyorlangan runtimelarni ishlatadi; `.local/`, `.venv/` va `.env` Git'ga kirmaydi.
Loglar `.local/*.log` ichida. Telefon va noutbuk bir tarmoqda bo'lishi, `.env` dagi
`FRONTEND_URL` esa noutbukning tarmoq manziliga mos kelishi kerak.

### Windows launcher

```bat
launcher\Windows Run\Clean Rebuild.bat
```

Docker Desktop avtomatik ishga tushadi, build qiladi va brauzer ochadi.

### Qo'lda (development)

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 18000

# Frontend (yangi terminal)
cd frontend
npm install
npm run dev
```

## Content import

Testlar Word hujjatlaridan import qilinadi:

```bash
# Road Map arxivini import qilish
docker compose run --rm backend python -m app.importer.roadmap_import

# Metadata yangilash (attempt'larni o'chirmasdan)
docker compose exec backend python -m seed.enrich_interactions
```

Import pipeline bosqichlari:
1. ZIP/RAR arxiv ochiladi (hajm va chuqurlik limiti bilan)
2. Eski DOC format DOCX ga o'tkaziladi
3. Savollar, variantlar va javob kalitlari parse qilinadi
4. Har bir savol uchun confidence score hisoblanadi
5.  statusida qoladi — admin ko'rib nashr qiladi

## Testlar

```bash
# Backend (unit + router-darajasidagi smoke testlar; smoke testlar Postgres/Redis
# topilmasa avtomatik "skip" bo'ladi — docker compose up postgres redis bilan ishga tushiriladi)
cd backend
pytest tests/

# Frontend (pure helper funksiyalar uchun unit testlar)
cd frontend
npm run test
```

Test qamrovi: question classifier, docx import, grading logic, Telegram linking, question templates,
auth/catalog/attempts/admin router smoke testlari, exam-helpers va question-alternatives unit testlari.

## Production deploy

```bash
# Secretlarni almashtiring
cp .env.example .env
# JWT_SECRET, CSRF_SECRET, ADMIN_PASSWORD, DB kredensiallar, TELEGRAM_BOT_TOKEN sozlang
# ENVIRONMENT=production bo'lsa, ushbu qiymatlar default holatda qolganida ilova
# ishga tushishni rad etadi (app/core/config.py validatori)

# HTTPS sozlangan bo'lsa (production uchun majburiy)
COOKIE_SECURE=true

docker compose -f docker-compose.prod.yml up --build -d
```

CI (`.github/workflows/deploy.yml`) har push/PR'da backend pytest, frontend typecheck/lint/test/build'ni
ishga tushiradi; `main`ga push bo'lganda ular o'tgandan keyingina deploy job'i ishga tushadi.

## Xavfsizlik

- JWT (HttpOnly cookie + Bearer token)
- Telegram linking: faqat native contact-share, typed number ishonilmaydi
- Rate limiting asosiy endpointlarda
- Upload: hajm va tip tekshiruvi
- Audit log: barcha admin harakatlar qayd etiladi

---

Muallif: [dil5hodbek](https://github.com/dil5hodbek)
