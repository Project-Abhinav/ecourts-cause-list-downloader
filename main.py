# streamlit_app_improved.py
import streamlit as st
import httpx
from bs4 import BeautifulSoup
from urllib.parse import urljoin
from io import BytesIO
import zipfile
from datetime import datetime
import time

# ========== Config ==========
ECOURTS_ORIGIN = "https://services.ecourts.gov.in"
CAUSE_LIST_PAGE = ECOURTS_ORIGIN + "/ecourtindia_v6/?p=cause_list/"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/117 Safari/537.36"
)

# ========== Helpers ==========
def make_client():
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": CAUSE_LIST_PAGE,
    }
    return httpx.Client(timeout=25.0, headers=headers, follow_redirects=True)


def safe_text(el):
    return el.get_text(strip=True) if el else ""


def parse_select_options(html, select_name_or_id):
    """Return list of (value, label) from a <select> identified by name or id"""
    soup = BeautifulSoup(html, "lxml")
    sel = soup.find("select", {"name": select_name_or_id}) or soup.find("select", {"id": select_name_or_id})
    opts = []
    if sel:
        for o in sel.find_all("option"):
            val = o.get("value", "").strip()
            lbl = safe_text(o)
            if val:
                opts.append((val, lbl))
    return opts


def find_captcha_img(soup):
    # Heuristic: look for <img> with 'captcha' in src/id/alt/title
    for img in soup.find_all("img"):
        src = img.get("src", "") or ""
        indicators = (img.get("id", "") + img.get("alt", "") + img.get("title", "")).lower()
        if "captcha" in src.lower() or "captcha" in indicators:
            return src
    first = soup.find("img")
    return first.get("src") if first else None


def extract_pdf_links(html, base_url):
    soup = BeautifulSoup(html, "lxml")
    links = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if ".pdf" in href.lower():
            links.append(urljoin(base_url, href))
    return links


# ========== Streamlit app ==========
st.set_page_config(page_title="Fetch Cause Lists ", layout="wide")
st.title("eCourts Cause-list ")

st.markdown(
    """
**Notes:**  
- This app fetches selection lists live from the eCourts cause-list page.  
- You must enter the CAPTCHA each time the server asks (compliant).  
- For "All courts in complex" batch mode, you will be prompted to solve captcha once per court sequentially.
"""
)

# Initialize session state with defaults (including manual overrides)
for k, v in {
    "client": None,
    "page_html": None,
    "states": [],
    "districts": [],
    "complexes": [],
    "courts": [],
    "captcha_bytes": None,
    "batch_courts": [],
    "batch_index": 0,
    "downloaded_files": [],
    # persist selected values
    "state_value": "",
    "state_label": "",
    "district_value": "",
    "district_label": "",
    "complex_value": "",
    "complex_label": "",
    "court_value": "",
    "court_label": "",
    # manual overrides (persisted)
    "complex_manual": "",
    "court_manual": "",
    "date_str": "",
    "batch_mode": False,
}.items():
    if k not in st.session_state:
        st.session_state[k] = v

# ========== Top controls: load page / refresh selects ==========
col1, col2 = st.columns([3, 1])
with col1:
    if st.button("Load eCourts form (Refresh selects)"):
        st.info("Loading cause-list form from eCourts...")
        client = make_client()
        try:
            r = client.get(CAUSE_LIST_PAGE)
            st.session_state.client = client
            st.session_state.page_html = r.text
            # parse likely selects
            st.session_state.states = parse_select_options(r.text, "state") or parse_select_options(r.text, "State")
            st.session_state.districts = parse_select_options(r.text, "district") or parse_select_options(r.text, "District")

            # fallback: look at first select's options if we didn't find 'states'
            if not st.session_state.states:
                soup = BeautifulSoup(r.text, "lxml")
                selects = soup.find_all("select")
                if selects:
                    for s in selects[:3]:
                        opts = [(o.get("value", "").strip(), safe_text(o)) for o in s.find_all("option") if o.get("value", "").strip()]
                        if opts and len(opts) > 1:
                            st.session_state.states = opts
                            break

            st.success("Loaded cause-list form. Now pick State -> District -> Complex.")
        except Exception as e:
            st.error(f"Failed to load page: {e}")

with col2:
    # safer clear: separate callback so that we reinitialize known keys
    def clear_session_keep_page():
        preserved = {"page_html": st.session_state.get("page_html")}
        st.session_state.clear()
        for k, v in preserved.items():
            st.session_state[k] = v

    st.button("Clear session", on_click=clear_session_keep_page)

st.markdown("---")

# ========== Select chain UI ==========
col_left, col_right = st.columns(2)

with col_left:
    st.header("Choose court")

    # State select
    if st.session_state.states:
        st_state_options = {lbl: val for val, lbl in st.session_state.states}
        state_label = st.selectbox("State", options=list(st_state_options.keys()))
        state_value = st_state_options[state_label]
    else:
        state_value = st.text_input("State (type if not loaded)")
        state_label = state_value

    # persist
    st.session_state.state_value = state_value
    st.session_state.state_label = state_label

    # District
    if st.session_state.districts:
        st_dist_options = {lbl: val for val, lbl in st.session_state.districts}
        district_label = st.selectbox("District", options=list(st_dist_options.keys()))
        district_value = st_dist_options[district_label]
    else:
        district_value = st.text_input("District")
        district_label = district_value

    st.session_state.district_value = district_value
    st.session_state.district_label = district_label

    # Court Complex and Court name (manual fallback)
    complex_manual = st.text_input("Court Complex", value=st.session_state.get("complex_manual", ""))
    court_manual = st.text_input("Court Name", value=st.session_state.get("court_manual", ""))

    # persist manual overrides so submit logic can access them after reruns
    st.session_state.complex_manual = complex_manual
    st.session_state.court_manual = court_manual

with col_right:
    st.header("Date & mode")
    date = st.date_input("Cause-list date")
    date_str = date.strftime("%d-%m-%Y")
    st.write("Selected date:", date_str)
    batch_mode = st.checkbox("Download ALL courts in the selected Complex (interactive CAPTCHA per court)")
    st.markdown("Tip: In batch mode you will be shown captcha for each court sequentially.")

    # persist
    st.session_state.date_str = date_str
    st.session_state.batch_mode = batch_mode

st.markdown("---")

# ========== Captcha flow & download logic ==========
def fetch_captcha_and_store():
    """Fetch cause-list page and captcha bytes using st.session_state.client (or creating one)."""
    client = st.session_state.client or make_client()
    st.session_state.client = client
    resp = client.get(CAUSE_LIST_PAGE)
    st.session_state.page_html = resp.text
    soup = BeautifulSoup(resp.text, "lxml")
    src = find_captcha_img(soup)
    if not src:
        return None, "Captcha image not found in the page HTML. Preview returned page to debug."
    captcha_url = urljoin(str(resp.url), src)
    img_resp = client.get(captcha_url)
    if img_resp.status_code != 200:
        return None, f"Failed to fetch captcha image: status {img_resp.status_code}. Response snippet: {img_resp.text[:300]}"
    return img_resp.content, None


def submit_and_download_for_court(court_val, court_lbl, captcha_text):
    """Submit form for one court and return list of (filename, bytes) for downloaded PDFs (may be empty)."""
    client = st.session_state.client or make_client()
    st.session_state.client = client

    # Read selecting values from session_state to be robust to reruns
    state_val = st.session_state.get("state_value") or st.session_state.get("state_label") or ""
    dist_val = st.session_state.get("district_value") or st.session_state.get("district_label") or ""
    complex_val = (
        st.session_state.get("complex_value")
        or st.session_state.get("complex_label")
        or st.session_state.get("complex_manual")
        or ""
    )
    chosen_date = st.session_state.get("date_str", "")

    form_data = {
        # NOTE: these names are heuristics. Inspect the returned page HTML for real input names if this fails.
        "State": state_val,
        "District": dist_val,
        "CourtComplex": complex_val,
        "Court": court_val or st.session_state.get("court_value") or st.session_state.get("court_label") or st.session_state.get("court_manual"),
        "CauseListDate": chosen_date,
        "captcha": captcha_text,
    }

    submit_url = CAUSE_LIST_PAGE
    resp = client.post(submit_url, data=form_data, timeout=30.0)
    files = []
    content_type = resp.headers.get("content-type", "")
    if "application/pdf" in content_type:
        name = f"{st.session_state.get('complex_label','')}_{court_lbl or 'court'}_{chosen_date}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf".replace(" ", "_")
        files.append((name, resp.content))
        return files, None
    # else parse for links
    pdf_links = extract_pdf_links(resp.text, str(resp.url))
    if pdf_links:
        for idx, link in enumerate(pdf_links):
            rpdf = client.get(link, timeout=60.0)
            if rpdf.status_code == 200:
                fname = f"{st.session_state.get('complex_label','')}_{court_lbl or 'court'}_{chosen_date}_{idx+1}.pdf".replace(" ", "_")
                files.append((fname, rpdf.content))
        return files, None
    # no pdf => return html preview for debugging
    return [], resp.text[:3000]
# UI area: single or batch flow
st.header("Fetch Captcha & Download)")
col_a, col_b = st.columns([2, 1])
with col_a:
    if st.session_state.get("batch_mode"):
        st.info("Batch mode: you will be prompted to solve captcha for each court in selected complex.")
        if not (st.session_state.get("complex_label") or st.session_state.get("complex_manual")):
            st.warning("Pick or enter a Court Complex first for batch mode.")
    else:
        st.write("Single-court mode: fetch one court's cause-list (or first match).")

with col_b:
    if st.button("Start (Get CAPTCHA)"):
        # Ensure court name is present for single-court mode
        if not st.session_state.get("batch_mode"):
            chosen_court_for_check = (
                st.session_state.get("court_value")
                or st.session_state.get("court_label")
                or st.session_state.get("court_manual")
            )
            if not chosen_court_for_check:
                st.error("Court Name is required before fetching CAPTCHA. Please select or type the Court Name.")
            else:
                # Reset previous captcha state
                st.session_state.captcha_bytes = None
                st.session_state.batch_courts = []
                st.session_state.batch_index = 0
                st.session_state.downloaded_files = []

                # If batch mode, determine courts to iterate
                if st.session_state.get("batch_mode"):
                    if st.session_state.courts:
                        st.session_state.batch_courts = st.session_state.courts.copy()
                    else:
                        # Best-effort fallback: try to parse selects on the page (but manual input is preferred)
                        client = st.session_state.client or make_client()
                        r = client.get(CAUSE_LIST_PAGE)
                        soup = BeautifulSoup(r.text, "lxml")
                        selects = soup.find_all("select")
                        found = False
                        for s in selects:
                            opts = [(o.get("value", "").strip(), safe_text(o)) for o in s.find_all("option") if o.get("value", "").strip()]
                            if len(opts) > 2:
                                st.session_state.batch_courts = opts
                                found = True
                                break
                        if not found:
                            # fallback to the manual court value if user supplied
                            manual_court = st.session_state.get("court_manual") or st.session_state.get("court_label") or st.session_state.get("court_value")
                            if manual_court:
                                st.session_state.batch_courts = [(manual_court, manual_court)]
                            else:
                                st.error("No courts found for batch. Provide a manual court name or load detects first.")
                                # don't proceed if we can't determine any courts
                                st.stop()

                captcha_content, err = fetch_captcha_and_store()
                if err:
                    st.error(err)
                else:
                    st.session_state.captcha_bytes = captcha_content
                    st.success("CAPTCHA fetched. Enter text below and click 'Submit for this Court'.")
        else:
            # batch mode path: allow Start to continue even if court_manual empty
            st.session_state.captcha_bytes = None
            st.session_state.batch_courts = []
            st.session_state.batch_index = 0
            st.session_state.downloaded_files = []

            if st.session_state.courts:
                st.session_state.batch_courts = st.session_state.courts.copy()
            else:
                client = st.session_state.client or make_client()
                r = client.get(CAUSE_LIST_PAGE)
                soup = BeautifulSoup(r.text, "lxml")
                selects = soup.find_all("select")
                found = False
                for s in selects:
                    opts = [(o.get("value", "").strip(), safe_text(o)) for o in s.find_all("option") if o.get("value", "").strip()]
                    if len(opts) > 2:
                        st.session_state.batch_courts = opts
                        found = True
                        break
                if not found:
                    manual_court = st.session_state.get("court_manual") or st.session_state.get("court_label") or st.session_state.get("court_value")
                    if manual_court:
                        st.session_state.batch_courts = [(manual_court, manual_court)]
                    else:
                        st.error("No courts found for batch. Provide a manual court name or load detects first.")
                        st.stop()

            captcha_content, err = fetch_captcha_and_store()
            if err:
                st.error(err)
            else:
                st.session_state.captcha_bytes = captcha_content
                st.success("CAPTCHA fetched. Enter text below and click 'Submit for this Court'.")

# Show captcha image (if present) and input
if st.session_state.captcha_bytes:
    st.image(st.session_state.captcha_bytes, caption="CAPTCHA (type it exactly)", width=250)
    captcha_input = st.text_input("Enter CAPTCHA text here")
    # Buttons for submit per-court or for single-court
    c1, c2 = st.columns([2, 1])
    with c1:
        if st.button("Submit for this Court"):
            # Ensure court name is present for single-court submit
            if not st.session_state.get("batch_mode"):
                chosen_court_for_check2 = (
                    st.session_state.get("court_value")
                    or st.session_state.get("court_label")
                    or st.session_state.get("court_manual")
                )
                if not chosen_court_for_check2:
                    st.error("Court Name is required before submission. Please select or type the Court Name.")
                    # don't proceed
                else:
                    if not captcha_input:
                        st.error("Type the CAPTCHA exactly then click submit.")
                    else:
                        if st.session_state.get("batch_mode"):
                            # won't happen because we checked above, but keep logic consistent
                            pass
                        else:
                            court_val_to_use = (
                                st.session_state.get("court_value")
                                or st.session_state.get("court_label")
                                or st.session_state.get("court_manual")
                            )
                            court_lbl_to_use = (
                                st.session_state.get("court_label")
                                or st.session_state.get("court_manual")
                                or court_val_to_use
                            )
                            files, preview = submit_and_download_for_court(court_val_to_use, court_lbl_to_use, captcha_input)
                            if files:
                                for fname, content in files:
                                    st.session_state.downloaded_files.append((fname, content))
                                    st.success(f"Downloaded: {fname}")
                                    st.download_button("Download " + fname, content, file_name=fname, mime="application/pdf")
                            else:
                                st.warning("No PDF found. Preview (truncated):")
                                st.text_area("Preview", preview, height=300)
                            st.session_state.captcha_bytes = None
            else:
                # Batch-mode submission logic (allowed without single court specified)
                if not captcha_input:
                    st.error("Type the CAPTCHA exactly then click submit.")
                else:
                    if not st.session_state.batch_courts:
                        st.error("No courts detected to proceed with batch. Try refreshing selects or choose single mode.")
                    else:
                        idx = st.session_state.batch_index
                        if idx >= len(st.session_state.batch_courts):
                            st.warning("Batch already completed.")
                        else:
                            court_val, court_lbl = st.session_state.batch_courts[idx]
                            st.info(f"Submitting for court: {court_lbl} (index {idx+1}/{len(st.session_state.batch_courts)})")
                            files, preview = submit_and_download_for_court(court_val, court_lbl, captcha_input)
                            if files:
                                for fname, content in files:
                                    st.session_state.downloaded_files.append((fname, content))
                                    st.success(f"Downloaded: {fname}")
                            else:
                                st.warning("No PDF found for this court. Preview (truncated):")
                                st.text_area("Preview", preview, height=200)
                            st.session_state.batch_index += 1
                            if st.session_state.batch_index < len(st.session_state.batch_courts):
                                st.info("Fetching next CAPTCHA for the next court...")
                                time.sleep(0.5)
                                cap_bytes, err = fetch_captcha_and_store()
                                if err:
                                    st.error("Failed to fetch next captcha: " + err)
                                    st.session_state.captcha_bytes = None
                                else:
                                    st.session_state.captcha_bytes = cap_bytes
                                    st.rerun()
                            else:
                                st.success("Batch completed. Use 'Download ZIP' below to get all files.")
                                st.session_state.captcha_bytes = None

    with c2:
        if st.button("Cancel / Clear Captcha"):
            st.session_state.captcha_bytes = None
            st.info("Captcha cleared. You can start again.")

# ========== Show downloaded files / ZIP ==========
st.markdown("---")
st.header("Downloaded files / ZIP")

if st.session_state.downloaded_files:
    st.write(f"Files downloaded in this session: {len(st.session_state.downloaded_files)}")
    for idx, (fname, content) in enumerate(st.session_state.downloaded_files, 1):
        st.write(f"{idx}. {fname}")
        st.download_button(f"Download {fname}", content, file_name=fname, mime="application/pdf")
    if len(st.session_state.downloaded_files) > 1:
        buf = BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for fname, content in st.session_state.downloaded_files:
                z.writestr(fname, content)
        buf.seek(0)
        zip_name = f"ecourts_causelists_{st.session_state.get('date_str','')}.zip"
        st.download_button("Download ZIP of all PDFs", buf, file_name=zip_name, mime="application/zip")
else:
    st.write("No files downloaded yet in this session.")

   