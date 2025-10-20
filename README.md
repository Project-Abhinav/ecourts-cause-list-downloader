# 🏛️ eCourts Cause List Downloader 

This is a **Streamlit-based automation tool** that simplifies downloading cause lists from the [eCourts India](https://services.ecourts.gov.in) website.
It allows users to manually enter case details, fetch CAPTCHA images, and download cause lists in PDF format easily — all from one simple interface.

---

## 🚀 Features

* **Manual input of all required fields** (State, District, Complex, Court, Date, Case Type)
* **Live CAPTCHA fetching and display**
* **Mandatory Court Name validation**
* **Downloadable cause list PDFs**
* **User-friendly step-by-step interface**

---

## 🧩 Tech Stack

* [Python 3.9+](https://www.python.org/)
* [Streamlit](https://streamlit.io/)
* [httpx](https://www.python-httpx.org/)
* [BeautifulSoup4](https://www.crummy.com/software/BeautifulSoup/)
* [urllib.parse](https://docs.python.org/3/library/urllib.parse.html)

---



### 2️⃣ Create and activate a virtual environment

```bash
python -m venv .venv
# Activate
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
```

### 3️⃣ Install dependencies

```bash
pip install -r requirements.txt
```

### 4️⃣ Run the app

```bash
streamlit run main.py
```

---

## 📋 Example Usage

1. Select **State** and **District**
2. Enter **Court Complex** and **Court Name** (required)
3. Choose **Date** and **Case Type**
4. Click **Get CAPTCHA**
   → CAPTCHA image will appear
5. Enter CAPTCHA text
6. Click **Submit** to download your cause list PDF

---





**Developed by:** Abhinav Bisht
🕊️ For educational and automation purposes only.
