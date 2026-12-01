# News Notifier (GitHub Actions + Firebase)

Har 10 minute mein myuttarakhandnews.com check karta hai aur nayi khabar milne pe
app users ko push notification bhejta hai:

- English khabar → `news_en` topic
- Hindi khabar → `news_hi` topic

App user ki chuni hui bhasha ke topic ko khud subscribe karta hai. Ye bilkul free hai:
FCM free hai, aur public repo pe GitHub Actions bhi free hain.

---

## Setup (ek baar, ~10 minute)

### Step 1: Firebase se Service Account key nikaalein
1. https://console.firebase.google.com → project **news-app-7d8b4** kholein.
2. ⚙️ **Project settings** → **Service accounts** tab.
3. **Generate new private key** → **Generate key**. Ek `.json` file download hogi.
4. ⚠️ Ye file password jaisi hai. Ise kabhi repo mein commit mat karna, aur kisi ko mat bhejna.

### Step 2: Check karein ki Cloud Messaging API ON hai
1. Firebase → ⚙️ Project settings → **Cloud Messaging** tab.
2. **Firebase Cloud Messaging API (V1)** ke saamne **Enabled** likha hona chahiye.
   Agar Disabled hai, to ⋮ menu → *Manage API in Google Cloud Console* → **Enable**.

### Step 3: GitHub pe nayi repo banayein
1. https://github.com/new
2. Naam, jaise `news-notifier`.
3. **Public** chunein. Public repo pe Actions unlimited free hain.
   Private repo pe sirf 2000 min/mahina free milte hain, aur har 10 minute ke run ke liye wo kam padenge.
   Isme koi secret nahi hai; key GitHub Secrets mein rahegi, jo kisi ko nahi dikhti.
4. **Create repository**.

### Step 4: Is folder ki files upload karein
Is `news-notifier` folder ka saara content repo ke **root** mein hona chahiye:

```
notify.py
requirements.txt
README.md
.github/workflows/notify.yml
```

**Terminal se (aasaan):**
```bash
cd news-notifier
git init
git add .
git commit -m "News notifier"
git branch -M main
git remote add origin https://github.com/<aapka-username>/news-notifier.git
git push -u origin main
```
(Website pe "Upload files" se `.github` folder aksar upload nahi hota, isliye terminal behtar hai.)

### Step 5: Service Account ko Secret mein daalein
1. Repo → **Settings** → **Secrets and variables** → **Actions**.
2. **New repository secret**.
3. Name: `FIREBASE_SERVICE_ACCOUNT`
4. Secret: Step 1 wali `.json` file kholein aur **poora content** (`{` se `}` tak) paste karein.
5. **Add secret**.

### Step 6: Pehla run (manual)
1. Repo → **Actions** tab. Agar workflows enable karne ko bole, to enable kar dein.
2. Left mein **News notifications** → **Run workflow** → **Run workflow**.
3. Pehla run koi notification **nahi** bhejta. Ye sirf abhi ki khabrein yaad karta hai
   (taaki users ko 20 purani khabron ke notification na jaayein) aur `state.json` commit karta hai.
4. Uske baad har 10 minute mein khud chalega. Nayi khabar aayi to notification jaayega.

### Step 7: Test karein
1. Naya APK phone pe install karein, khol kar bhasha chunein, aur notification permission **Allow** karein.
   Topic subscribe hone mein 1-2 minute lag sakte hain.
2. WordPress pe ek test post publish karein (English ya Hindi category mein).
3. 10-15 minute mein notification aana chahiye. Usko tap karne pe app mein wahi khabar khulegi.

Turant test karna ho to: Firebase Console → **Messaging** → **New campaign** → *Notifications* →
title/text likhein → Target: **Topic** = `news_en` → Publish.

---

## Kaise kaam karta hai
- `notify.py` dono category ki latest 20 khabrein laata hai.
- Jo post id `state.json` mein nahi hai aur 24 ghante se purani nahi hai, wo nayi maani jaati hai.
- Ek run mein ek bhasha ki zyada se zyada 3 notification jaati hain (spam se bachne ke liye).
- Notification ke saath `post_id` aur `lang` jaata hai, jisse app wahi khabar kholta hai.

## Settings badalni hon
| Kya | Kahan |
|---|---|
| Kitni der mein check kare | `.github/workflows/notify.yml` → `cron: "*/10 * * * *"` (`*/5` = 5 min) |
| Ek baar mein max notification | `notify.py` → `MAX_PER_RUN` |
| Category id | `notify.py` → `FEEDS` |

## Dhyan rakhein
- GitHub ka schedule kabhi-kabhi 5-15 minute late chalta hai. Ye normal hai.
- Agar repo mein 60 din tak koi commit na ho, to GitHub schedule band kar deta hai.
  Har nayi khabar pe `state.json` commit hota hai, isliye ye apne aap active rehta hai.
  Agar kabhi band ho jaaye, to Actions tab mein jaakar dobara **Enable** kar dein.
- Run fail ho to: Actions tab → us run pe click → logs dekhein.
  Sabse common galti hai secret ka galat paste hona.

## Local test (optional)
```bash
DRY_RUN=1 python3 notify.py   # sirf print karega, bhejega nahi
```
