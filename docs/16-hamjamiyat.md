# 16. Hamjamiyat: kuzatish, talabalar o'rtasida xabarlar, odam qidirish va menyuni ixchamlash

2026-12-01. Foydalanuvchi so'rovi (careerup.uz, /talaba/hamjamiyat skrinshoti bilan):
- Hamjamiyatda birorta talaba bilan bog'lanib bo'lmaydi, qidirsa ham topilmaydi.
- Platformaning o'zida kuzatish (follow) bo'lsin, kuzatuvchilar soni ko'rinsin.
- Post joylansa, kuzatuvchilarga borsin.
- Talabalar platformaning ichida bir-biriga yoza olsin.
- Chap menyudagi bo'limlar juda ko'p: eng keraklilari qolsin, qolganlari birlashtirilsin.
- "O'zing tahlil qilib, ideal holatda qil".

## 1. Hozirgi holat (tahlil)

| Joy | Nima bor | Muammo |
|---|---|---|
| Hamjamiyat → Tengdoshlar (`Peers.tsx`, `GET /peers`) | Bir xil yo'l yoki kasb yo'nalishidagi 100 talaba, Telegram tugmasi, telefon | Qidiruv faqat maqsad yoki ko'nikma so'zining **aniq** mosligi (`goals.contains([q])`). Ism, universitet yoki fakultet bo'yicha topib bo'lmaydi. |
| Bog'lanish | `username` faqat `show_telegram` yoqilgan bo'lsa chiqadi | Deyarli hammada «Telegram yopiq», ya'ni bog'lanish yo'li yo'q. Telefon kartada hammaga ochiq (o'zi yoqqan bo'lsa ham kartada turishi ortiqcha). |
| Xabarlar (`chat.py`, `DirectChat.tsx`) | Faqat korxona ↔ talaba | Talaba ↔ talaba yozishmasi umuman yo'q. |
| Profil | O'z profili bor, `/people/{id}/posts` API bor | Boshqa talabaning profil sahifasi yo'q: post muallifini bossa hech narsa ochilmaydi. |
| Kuzatish | yo'q | Kuzatuvchilar, kuzatilayotganlar, «kuzatganlarim postlari» yo'q. |
| Menyu | 9 bo'lim + Sozlamalar | Arizalarim (Vakansiyalarning davomi), Tadbirlar (hamjamiyat hayoti) alohida turibdi. Reyting ham Hamjamiyatda, ham Topshiriqlarda bor (takror). |

## 2. Qarorlar (foydalanuvchi "o'zing hal qil" dedi; o'zgartirish mumkin)

1. **Kuzatish bir tomonlama**, tasdiqsiz (Instagram/LinkedIn follow). Ikkalasi bir-birini kuzatsa «Bir-biringizni kuzatasiz».
   Kartada «Sizni kuzatadi» belgisi bor. Hozircha talaba faqat talabani kuzatadi. Korxona va universitetni kuzatish 2-bosqichda.
2. **Kuzatuvchilar va kuzatilayotganlar soni** profil sahifasida, kartalarda va o'z profilida ko'rinadi. Ro'yxatlari ochiladi.
3. **Yangi post kuzatuvchilarga boradi**, faqat qo'ng'iroqchaga (Telegram'ga emas, aks holda spam bo'ladi). Bitta muallifning postlari bitta qatorga yig'iladi: «Ali yangi post joyladi · 3 ta yangi post».
   «Faqat universitetim» posti faqat shu universitetning tasdiqlangan kuzatuvchilariga boradi.
   Lentada **«Kuzatuvlarim»** filtri bor.
4. **Yangi kuzatuvchi** haqida xabar keladi (yig'iladi: «Ali va yana 4 kishi sizni kuzata boshladi»), Telegram'ga ko'pi bilan 30 daqiqada bir marta.
5. **Talaba ↔ talaba xabarlari** platforma ichida:
   - Har kim istalgan talabaga (rozilik bergan, bloklanmagan) yoza oladi.
   - Qabul qiluvchi yozuvchini kuzatmasa, suhbat unda **«So'rovlar»** ga tushadi. U «Qabul qilish», «Rad etish» yoki «Bloklash» ni tanlaydi. Javob yozsa ham qabul qilingan hisoblanadi.
   - Qabul qilinmaguncha yozuvchi **3 tagacha** xabar yuboradi (spamga qarshi).
   - Kuniga ko'pi bilan 20 ta yangi suhbat ochiladi, daqiqasiga 30 ta xabar.
   - Rad etilgan suhbatga yozuvchi boshqa yoza olmaydi (unga «hozircha xabar qabul qilmayapti» deb chiqadi).
   - **Bloklash** ikki tomonlama: kuzatish o'chadi, yozib bo'lmaydi, suhbat bloklagan odamdan yashiriladi.
6. **Xabarlar bo'limi bitta ro'yxat**: talabalar va korxonalar suhbatlari vaqt bo'yicha aralash.
   - Filtrlar: Hammasi · Talabalar · Korxonalar · So'rovlar (n).
   - Badge = korxona o'qilmaganlari + talaba o'qilmaganlari + yangi so'rovlar.
7. **Odamlar** (Hamjamiyat → Odamlar):
   - Qidiruv ism, sarlavha, fakultet, ko'nikma va maqsad bo'yicha, lotin ↔ kirill (Alimova = Алимова), qisman moslik bilan.
   - Filtrlar: universitet (mening / hammasi), kurs, kasb yo'nalishi.
   - Qidiruvsiz ochilganda **«Siz uchun»** tartibi: bir universitet va fakultet, keyin bir universitet, keyin bir xil kasb yo'nalishi, keyin kuzatganlaringiz kuzatayotganlar, keyin ball.
   - Kartada: rasm, ism, sarlavha yoki o'qish joyi, kuzatuvchilar soni, «Sizni kuzatadi», tugmalar **Kuzatish** va **Yozish**. Kartani bossa profil ochiladi.
   - Telefon kartadan olinadi va faqat profil sahifasida turadi (`show_phone` bo'lsa), Telegram ham (`show_telegram` bo'lsa).
8. **Talaba profil sahifasi** `/talaba/hamjamiyat/odam/<id>`:
   - Muqova, rasm, ism, tasdiq belgisi, sarlavha, o'qish joyi.
   - Kuzatuvchilar · Kuzatilmoqda · Ball.
   - Kuzatish va Xabar yozish tugmalari; «…» menyusida Bloklash.
   - O'zi haqida, ko'nikmalar, kasb yo'nalishlari, portfolio loyihalari, sertifikatlar, tajriba (CV'ning ommaviy ko'rinishi: fayllarsiz).
   - Postlar («Faoliyat»).
   - Lentadagi post muallifi va izoh muallifi (talaba bo'lsa) shu sahifaga olib boradi.
9. **Menyu 9 dan 7 ga**:
   - Bosh sahifa
   - Vakansiyalar (ichida: Vakansiyalar · Saqlanganlar · Arizalarim)
   - Topshiriqlar
   - Xabarlar
   - Hamjamiyat (ichida: Lenta · Odamlar · Guruhlar · Tadbirlar)
   - Universitetim
   - Profil va portfolio
   - Sozlamalar pastda qoladi.
   - Hamjamiyatdagi Reyting olib tashlanadi: u Topshiriqlar → Reytingda bor.
   - Eski manzillar ishlashda davom etadi, chunki bildirishnomalar va Telegram ularga ishora qiladi: `/talaba/arizalar` → Vakansiyalar › Arizalarim, `/talaba/tadbirlar` → Hamjamiyat › Tadbirlar.
   - Telefon pastki paneli: Bosh sahifa · Topshiriqlar · Hamjamiyat · Xabarlar (+ Ko'proq).
10. **Bosh sahifada «Tanishing»** kartasi: 3–4 tavsiya etilgan talaba va Kuzatish tugmasi.

2-bosqichga qoldi (hozir qilinmaydi): korxona va universitetni kuzatish, xabarga rasm yoki fayl, xabar ustidan shikoyat, «kim menga yoza oladi» sozlamasi, guruh chatlarini Xabarlarga ko'chirish.

## 3. Backend

Yangi jadvallar (startup'da `create_all` yaratadi, ALTER kerak emas):
- `follows(id, follower_id → users CASCADE, followee_id → users CASCADE, created_at)`: (follower_id, followee_id) unique, o'ziga kuzatish yo'q.
- `user_blocks(id, blocker_id → users CASCADE, blocked_id → users CASCADE, created_at)`: unique juftlik.
- `dm_threads(id, user_a_id < user_b_id → users CASCADE, started_by_id, accepted bool, declined bool, a_unread, b_unread, last_message_at, created_at)`: unique (a, b).
- `dm_messages(id, thread_id → dm_threads CASCADE, sender_id → users SET NULL, text, created_at)`.

Kim foydalanadi: `account_type == "student"`, `consent_at` bor, bloklanmagan (ikkala tomon ham).

### API (`/api/v1`, frontend shartnomasi: `frontend/src/socialApi.ts`)

Odamlar va kuzatish (`api/social.py`):
- `GET /people?q=&university=mine|all&course=&field=&limit=20&offset=0` → `PersonCard[]` (qidiruv yoki «Siz uchun»)
- `GET /people/suggestions?limit=8` → `PersonCard[]`: hali kuzatilmaganlar
- `GET /people/{id}` → `PersonProfile`
- `POST /people/{id}/follow` va `DELETE /people/{id}/follow` → `{following, followers_n}`
- `GET /people/{id}/followers?offset=` va `GET /people/{id}/following?offset=` → `PersonCard[]`
- `POST /people/{id}/block` va `DELETE /people/{id}/block` → `{blocked}`
- `GET /me/blocks` → `PersonCard[]`

Lenta: `GET /feed?scope=following`.

Xabarlar (`api/dm.py`):
- `GET /me/dms?box=main|requests` → `DmThread[]`
- `GET /me/dms/unread` → `{unread, requests}`
- `POST /me/dms {user_id}` → `DmView`: suhbatni ochadi yoki mavjudini qaytaradi
- `GET /me/dms/{id}` → `DmView` (o'qilgan deb belgilaydi)
- `POST /me/dms/{id}/messages {text}` → `DmMessage`
- `POST /me/dms/{id}/accept` va `POST /me/dms/{id}/decline` → `DmView` yoki `{ok}`

Bildirishnoma turlari:
- `follow_new` {name}: guruh `follow:<me>`
- `follow_post` {name, text}: guruh `fpost:<author>`, faqat qo'ng'iroqcha
- `dm_message` {name, text}: guruh `dm:<thread>`, kategoriya chat
- `dm_request` {name, text}: guruh `dm:<thread>`, kategoriya chat

Havolalar:
- `/talaba/hamjamiyat/odam/<id>`
- `/talaba/xabarlar?dm=<id>`
- `/talaba/hamjamiyat?post=<id>`

## 4. Frontend

- `socialApi.ts`: turlar va chaqiriqlar.
- `screens/student/social/`:
  - `People.tsx` (Odamlar)
  - `PersonPage.tsx` (profil)
  - `FollowList.tsx` (ro'yxatlar sheet)
  - `PersonCard.tsx`
  - `FollowButton.tsx`
  - `SuggestCard.tsx` (bosh sahifa)
  - `social.css` (`sc-*`)
- `screens/student/Messages.tsx`: birlashgan Xabarlar. Talaba suhbati `?dm=`, korxona suhbati `?c=` (eski havolalar).
- Lokalizatsiya: `locales/parts/social.ts` (uz/ru/en).
- O'zgaradi:
  - `Community.tsx`: tablar Lenta · Odamlar · Guruhlar · Tadbirlar, va `odam/<id>` sahifasi
  - `Feed.tsx`: «Kuzatuvlarim» filtri
  - `PostCard.tsx` va `PostComments.tsx`: muallif havolasi
  - `App.tsx`: menyu, taxalluslar, badge
  - `StudentHome.tsx`: «Tanishing»
  - `StudentProfile.tsx`: o'z kuzatuvchilar soni
  - `JobsScreen`: Arizalarim tab

## 5. Tekshiruv

- `backend/tests/test_social.py`:
  - kuzatish va qaytarish, o'zini kuzatib bo'lmaydi, sonlar
  - blok kuzatishni o'chiradi va yozishni yopadi
  - so'rov: 3 xabar chegarasi, javob yoki qabul qilish
  - rad etish
  - qidiruv: ism, kirill ↔ lotin, filtrlar
  - roziliksiz talaba ko'rinmaydi
  - korxona akkaunti 403
  - yangi post kuzatuvchiga bildirishnoma, «universitetim» posti begona universitetga bormaydi
  - `/feed?scope=following`
- Brauzerda: ikki talaba bilan kuzatish → post → bildirishnoma → yozish → so'rov → qabul qilish. Kompyuter va telefon kengligida.
