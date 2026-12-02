# Student Kerek V10 — AI kotib

V9.1 arxivining sozlamalari va ma'lumotlar bazasi tuzilishi tekshirilib, V10 soddalashtirilgan mustaqil dastur sifatida yozildi. Maqsad: egasi javob bermaganida Telegram Business shaxsiy chatlaridagi buyurtmalarni yig'ish. AI Studio, fayl generatorlari, shablonlar, majburiy tugmali shakllar va MTProto papka sinxronizatsiyasi bu versiyada yo'q. Bot mijozga fayl yubormaydi.

## Ishga tushirish (Railway)
1. Hozirgi GitHub loyihasi va Railway volume ma'lumotlarini zaxiralang. Eski repozitoriyni o'chirmang: GitHub ichidagi Railway ulanishi buzilishi mumkin. Yangi `v10` branch yoki mavjud repo fayllarini toza almashtirish tavsiya etiladi. `.git` papkasi, Railway Variables, volume va eski bazalarni o'chirmang.
2. ZIP faylni arxivdan chiqaring. Arxiv ichidagi fayllar repozitoriy ildiziga joylanadi. Eski `secretary/`, `hosting/`, `scripts/`, `webtest/`, `tests/` va eski `uv.lock` kabi kod fayllarini saqlangan zaxira asosida olib tashlab, V10 fayllarini joylashtiring. Maxfiy `.env` va DB fayllarini GitHub'ga yuklamang.
3. Railway Variables: `TG_BOT_TOKEN`, `OWNER_USER_ID`, `DB_PATH` (avvalgi volume yo'li, masalan `/data/secretary.db`). `AI_PROVIDER=openrouter`, mavjud `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` bilan ishlatish mumkin. OpenAI tanlansa `AI_PROVIDER=openai`, `OPENAI_API_KEY`, `CHAT_AI_MODEL` (platformangizda ishlaydigan rasm va matn qabul qiluvchi chat-completions model ID) kiritiladi. Avvalgi `DOCUMENT_AI_MODEL` ishlatilmaydi. Model nomini o'ylab topmang; hisobingizdagi mavjud modelni tanlang. Bitta provider ishlaydi. API kalitini hech kimga bermang.
4. Railway Dockerfile build va Start Command: `python -m secretary.miniapp`. Railway config fayli ham arxivda mavjud. Eski `uv run --with ...` buyrug'i ishlatilmaydi. Railway servisida persistent volume bo'lishi va `DB_PATH` uning ichidagi yo'lga ishora qilishi kerak. Faqat bitta instance ishlating; eski bot va yangi bot bir token bilan parallel ishlamasin.
5. Telegram Business sozlamalarida botga shaxsiy chatlarni o'qish va javob berish ruxsatini bering. Faqat mijozlarga tegishli chatlarni tanlang; shaxsiy, oilaviy va ishdagi chatlarni chetda qoldiring. Mini App URL o'zgarmasa BotFather'dagi eski havola ishlaydi. Zarur bo'lsa `MINIAPP_URL=https://...` o'rnating. Botga shaxsiy chatda `/start` yuboring, Mini App tugmasini oching. Eski webhook ishlatilayotgan bo'lsa avval qo'lda o'chirish kerak; V10 polling ishlatadi.
6. Mini App -> Sozlamalar -> API sinovi. Bu kichik pullik so'rov. Yangi V10 dastlab Tasdiqlash rejimida ishlaydi: AI qoralama tayyorlaydi, egasi tekshirib yuboradi. Avval faqat sinov akkauntini Telegram Business doirasiga qo'shing. Testlar qoniqarli bo'lsa, Sozlamalar -> Avtomatik -> Saqlash. Hali barcha mijozlarga ochmang.

## Mijoz bilan ishlash
- Kutish: so'nggi xabardan keyin 15 soniya. Ketma-ket xabarlar birga tahlil qilinadi. AI tahlil va Telegram jo'natish vaqti bunga qo'shiladi. Telegram haqiqiy online/offline holatini botga bildirmaydi: egasining yuborgan javobi orqali navbat bekor qilinadi. Jo'natish paytidagi tarmoq poygasini mutlaq bartaraf etish mumkin emas.
- Suhbat tili (qoraqalpoq lotin/kirill, o'zbek, rus va boshqa til) hujjat tilidan ajratiladi. AI uslubni misollar orqali oladi. Mini App egasiga o'zbekcha. Erkin model javoblarining har doim mukammal til va mazmun berishi kafolatlanmaydi.
- Narxlar serverda hisoblanadi. Qo'shimcha ustama: asosiy narxning 20% va 5000 so'mdan kichigi. Eski narxlar mavjud bo'lsa import qilinadi. Qo'shimcha ustamalar V10 da alohida boshqariladi. Mijozdan narx va talablar aniq kelishilgandagina avtomatik buyurtma yaratiladi. Noaniq rozilik, shikoyat, eskisini tuzatish, noma'lum narx administratorga yo'naltiriladi.
- To'lovni faqat egasi tasdiqlaydi. Buyurtmalar: yangi, jarayonda, tayyor, yakunlangan, bekor qilingan. Yakunlanganlarni arxivlash mumkin. Avvalgi buyurtmalar V10 arxivida ko'rinadi, qayta bajarilmaydi.
- Photo vision: oxirgi mijoz xabarlaridan 3 tagacha JPEG surat, har biri 4 MB gacha, tanlangan modelga yuboriladi. PDF/Word/Excel/PPT/ovoz mazmuni bu versiyada avtomatik o'qilmaydi; biriktirma kelgani qayd etiladi. Suratni ko'rishga model ruxsati zarur. Chek to'lov tasdig'i emas.
- API xatosida mijozga tasodifiy avtomatik javob yuborilmaydi. Sabab Mini App'da va egaga bildirishnomada ko'rinadi. AI javoblarni takrorlamaslik uchun aniq bir xil normallashtirilgan matn bloklanadi; ma'nodosh takrorlarni to'liq bloklash kafolati yo'q.
- Sozlamalarda kunlik AI so'rovlari soni chegarasi mavjud (UTC bo'yicha, API sinovi bundan tashqari). Bu dollar bo'yicha qattiq xarajat limiti emas. Provider balansini alohida kuzating.
- Sozlamalar -> Yozish uslubingiz: shaxsiy ma'lumotlarisiz 20-30 haqiqiy savol/javob namunasini kiritish mumkin. Model qayta o'qitilmaydi, misollar prompt orqali beriladi.
- Suhbatlar bo'limida bir chatni alohida o'chirish yoki nazorat rejimiga o'tkazish mumkin. Mijozning Telegram username'i bo'lsa chat havolasi ishlaydi. Username bo'lmasa Telegram ilovasida qo'lda ochiladi.

## Ma'lumotlar
V10 `DB_PATH` ning ota papkasiga `student_kerek_v10.db` yaratadi. Shu papkada avvalgi `student_kerek.db` mavjud bo'lsa narxlar va buyurtmalarni o'qish rejimida import qiladi. Eski buyurtmalar faqat arxivda ko'rinadi; eski yozishmalar va sozlamalar import qilinmaydi. Import holati Sozlamalar sahifasida ko'rsatiladi. Agar volume yoki eski baza bo'lmasa eski yozuvlar ko'chmaydi. SQLite fayllarda shaxsiy ma'lumotlar ochiq saqlanadi: volume himoyasi, zaxira va saqlash muddatini o'zingiz nazorat qiling. Xabarlar tanlangan AI provayderiga tahlil uchun uzatiladi; mijozlarni xabardor qiling. Mini App egasi Telegram initData HMAC orqali tekshiriladi. Bir nechta Railway replikalarini ishga tushirmang.

## Mahalliy sinov
```
python -m pip install -r requirements.txt pytest
python -m pytest -q
python -m secretary.miniapp
```
Testlarda Telegram va AI xizmatlari taqlid qilinadi, haqiqiy API/Telegram/Railway ulanishi yoki qoraqalpoqcha suhbat sifati jonli tekshirilmagan. Avval test rejimida ishlating.
