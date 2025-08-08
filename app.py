
import streamlit as st
import io
import base64
import pandas as pd
from PIL import Image
import time

# ------------------
# App Config
# ------------------
st.set_page_config(page_title="Press Photo Title Generator", layout="wide")

st.title("📷 Vintage Press Photo — eBay Title Generator (Preview)")

with st.expander("🔑 OpenAI API setup", expanded=True):
    api_key = st.text_input("Enter your OpenAI API key (sk-...)", type="password")
    st.caption("Your key is used only for this session in your browser.")

st.markdown("---")

# ------------------
# Helper functions
# ------------------
def is_front_back_pair(name_a: str, name_b: str):
    """
    Return (is_pair, front_name, back_name) according to rules:
      - Odd number = front, consecutive even = back (e.g., 555.jpg, 556.jpg)
      - Suffix 'F' = front, 'B' = back with same numeric stem (e.g., 420F.jpg, 420B.jpg)
    """
    import re, os
    def stem_and_suffix(fname):
        stem = os.path.splitext(os.path.basename(fname))[0]
        # Try to capture an integer anywhere in the stem
        m = re.search(r'(\d+)([a-zA-Z]?)$', stem)
        if not m:
            return None, None, stem
        num = int(m.group(1))
        suf = m.group(2).upper() if m.group(2) else None
        return num, suf, stem

    n1, s1, _ = stem_and_suffix(name_a)
    n2, s2, _ = stem_and_suffix(name_b)

    if n1 is None or n2 is None:
        return False, None, None

    # F/B logic with same numeric stem
    if n1 == n2 and ((s1 == 'F' and s2 == 'B') or (s1 == 'B' and s2 == 'F')):
        front = name_a if s1 == 'F' else name_b
        back  = name_b if s1 == 'F' else name_a
        return True, front, back

    # Odd/Even consecutive logic
    if (n1 % 2 == 1 and n2 == n1 + 1) or (n2 % 2 == 1 and n1 == n2 + 1):
        # odd is front, the next even is back
        if n1 % 2 == 1 and n2 == n1 + 1:
            return True, name_a, name_b
        if n2 % 2 == 1 and n1 == n2 + 1:
            return True, name_b, name_a

    return False, None, None

def pair_files(files):
    # Build a map by filename for stable lookups
    names = [f.name for f in files]
    used = set()
    pairs = []
    # Sort by name to get deterministic pairing
    for i, fa in enumerate(sorted(names)):
        if fa in used: 
            continue
        for fb in sorted(names):
            if fb == fa or fb in used: 
                continue
            ok, front, back = is_front_back_pair(fa, fb)
            if ok:
                # pick actual file objects
                f_front = next(x for x in files if x.name == front)
                f_back = next(x for x in files if x.name == back)
                pairs.append((f_front, f_back))
                used.add(front); used.add(back)
                break
    # Unpaired are ignored for now
    return pairs

def to_base64(file_bytes):
    return base64.b64encode(file_bytes).decode("utf-8")

def generate_title_from_images(front_bytes, back_bytes, prompt_text, api_key):
    """
    Placeholder for OpenAI Vision call.
    We send both images and get back a single-line title (70–80 chars, includes 'Press Photo').
    """
    # NOTE: This function currently returns a mocked title if no API key is provided,
    # so you can test end-to-end without spending tokens.
    if not api_key:
        return "1937 Staten Island Building Collapse Press Photo 8 Dead NYC After Storm"
    try:
        # Deferred import so app runs without openai installed in some contexts
        from openai import OpenAI
        client = OpenAI(api_key=api_key)

        # Compose messages with base64 image data
        front_b64 = "data:image/jpeg;base64," + to_base64(front_bytes)
        back_b64  = "data:image/jpeg;base64," + to_base64(back_bytes)

        messages = [
            {"role": "system", "content": prompt_text},
            {"role": "user", "content": [
                {"type": "input_text", "text": "Front and back images of a vintage press photo."},
                {"type": "input_image", "image_url": front_b64},
                {"type": "input_image", "image_url": back_b64},
            ]}
        ]

        # Use responses.create for multimodal in newer SDKs
        resp = client.chat.completions.create(
            model="gpt-4o",
            messages=messages,
            temperature=0.2,
            max_tokens=80,
        )
        title = resp.choices[0].message.content.strip()
        # ensure single line
        return " ".join(title.splitlines()).strip()
    except Exception as e:
        # Return an obvious error marker but keep UI flowing
        return f"[ERROR generating title: {e}]"

# ------------------
# Sidebar: Prompt editor
# ------------------
default_prompt = """You generate eBay listing titles for vintage press photos.
Inputs: two images per item — FRONT (the photo) and BACK (typed/stamped caption).
Rules:
- Output a single-line title 70–80 characters long.
- Always include the phrase "Press Photo".
- Prioritize: date (full year), subject, event, location, photo context.
- Prefer caption-coded dates over stamped filing dates when they conflict.
- Use 'US' instead of 'U.S.' and avoid hyphens to save characters.
- Do not hallucinate names or subjects not explicitly in caption or image.
- If multiple dates appear, select the event date; if ambiguity remains, omit day/month and keep year.
- If rescue/ongoing scene, reflect that context (e.g., 'Rescue Underway').
Return ONLY the title text, no quotes or extra commentary.
"""

with st.sidebar:
    st.header("🧠 Prompt")
    prompt_text = st.text_area("Edit the system prompt", value=default_prompt, height=300)
    st.caption("Changes apply immediately.")

# ------------------
# Upload & session state
# ------------------
st.subheader("1) Upload image files (front/back)")
uploaded = st.file_uploader(
    "Upload JPEG/PNG files — order does not matter. Pairing uses filename rules.",
    type=["jpg","jpeg","png"],
    accept_multiple_files=True
)

# Session state for results
if "results" not in st.session_state:
    st.session_state.results = []  # list of dicts

if "pairs_cache" not in st.session_state:
    st.session_state.pairs_cache = []

if uploaded:
    pairs = pair_files(uploaded)
    st.session_state.pairs_cache = pairs
    st.success(f"Found {len(pairs)} front/back pairs.")
else:
    pairs = st.session_state.pairs_cache

st.markdown("---")
st.subheader("2) Review pairs and generate titles")

# preview grid + controls
if pairs:
    # Controls
    colA, colB = st.columns([1,1])
    with colA:
        start_btn = st.button("🚀 Generate Titles (sequential)")
    with colB:
        clear_btn = st.button("🧹 Clear Results")
        if clear_btn:
            st.session_state.results = []

    # Show previews and editable rows
    # Ensure results list covers all current pairs
    if len(st.session_state.results) < len(pairs):
        # initialize rows
        for i in range(len(st.session_state.results), len(pairs)):
            st.session_state.results.append({
                "front_image": pairs[i][0].name,
                "back_image": pairs[i][1].name,
                "title": "",
                "edited_title": "",
                "marked_for_review": False
            })

    # Generate titles when clicked
    if start_btn:
        progress = st.progress(0.0, text="Starting...")
        for i, (front, back) in enumerate(pairs):
            # Read bytes for both
            front_bytes = front.read()
            back_bytes = back.read()

            # Generate using current prompt
            title = generate_title_from_images(front_bytes, back_bytes, prompt_text, api_key)

            # Set both original and edited to same initially
            st.session_state.results[i]["title"] = title
            if not st.session_state.results[i]["edited_title"]:
                st.session_state.results[i]["edited_title"] = title

            # update progress
            progress.progress((i+1)/len(pairs), text=f"Generated {i+1}/{len(pairs)}")

            # Small sleep to keep UI responsive
            time.sleep(0.05)
        progress.empty()
        st.success("Done generating titles. You can edit below and then export CSV.")

    # Display editable table with side-by-side previews
    for i, (front, back) in enumerate(pairs):
        st.markdown(f"**Pair {i+1}** — `{front.name}` + `{back.name}`")
        img_col1, img_col2 = st.columns(2)
        with img_col1:
            try:
                st.image(Image.open(front), caption="Front", use_column_width=True)
            except Exception:
                st.write("Front image preview unavailable.")
        with img_col2:
            try:
                st.image(Image.open(back), caption="Back", use_column_width=True)
            except Exception:
                st.write("Back image preview unavailable.")

        # Editable fields
        row = st.session_state.results[i]
        ed = st.text_input("Edited title", value=row["edited_title"], key=f"edit_{i}")
        st.session_state.results[i]["edited_title"] = ed
        mr = st.checkbox("Mark for review", value=row["marked_for_review"], key=f"mfr_{i}")
        st.session_state.results[i]["marked_for_review"] = mr
        st.divider()

    # Export CSV
    st.subheader("3) Export CSV")
    if st.session_state.results:
        df = pd.DataFrame(st.session_state.results)
        csv_bytes = df.to_csv(index=False).encode("utf-8")
        st.download_button(
            "💾 Download CSV",
            data=csv_bytes,
            file_name="titles.csv",
            mime="text/csv"
        )

else:
    st.info("Upload files to begin. The app will auto-detect front/back pairs.")
