"""
Restaurant Competitor Checker — Streamlit web UI.

Workflow:
  1. Upload an Excel (.xlsx) with at least a 'Company / Account' column.
  2. App generates Google search links for each of 4 platforms per restaurant.
  3. Click links in new tabs, check off the platforms where the restaurant is present.
  4. Download the updated Excel.

No automated scraping — search platforms aggressively block bots and/or render
client-side, so manual verification is the only reliable $0 approach.
"""
from __future__ import annotations

import io

import pandas as pd
import streamlit as st

from checker import prepare_dataframe, summary, NAME_COL

st.set_page_config(
    page_title="Restaurant Competitor Checker",
    page_icon="🍽️",
    layout="wide",
)

st.title("🍽️ Restaurant Competitor Checker")
st.caption(
    "Excel yükle → her restoran için 4 platformda (Trendyol Go, Getir, Migros Yemek, "
    "Yemeksepeti) arama linklerini al → elle kontrol et → güncel Excel'i indir."
)

# ── File upload ────────────────────────────────────────────────────────────────
uploaded = st.file_uploader("Excel yükle (.xlsx)", type=["xlsx"])

if uploaded is None:
    st.info(
        "👆 Excel dosyanı yükle. En az **`Company / Account`** kolonu olmalı. "
        "Varsa `Street` adres kolonu da aramayı iyileştirir."
    )
    with st.expander("Neden tam otomatik değil?"):
        st.markdown(
            """
- **Yemeksepeti**: PerimeterX bot koruması nedeniyle sunucu tarafı scraping imkansız.
- **Migros Yemek**: Sayfalar tamamen client-side render — sunucu boş HTML döner.
- **Trendyol Go**: Public web search endpoint'i yok; sadece mobil app.
- **Getir Yemek**: API auth/session zorunlu.

Bu araç sana her restoran için 4 platformda **hazır Google arama linki** üretir.
Tarayıcında 1-2 saniyede sonucu görür, checkbox'ı işaretlersin. Sonunda tek tıkla
güncel Excel'i indirirsin.
"""
        )
    st.stop()

# ── Load & prepare ─────────────────────────────────────────────────────────────
# Reset prepared DataFrame if a new file is uploaded (compare file signature)
file_sig = (uploaded.name, uploaded.size)
if st.session_state.get("file_sig") != file_sig:
    try:
        raw = pd.read_excel(uploaded)
    except Exception as e:
        st.error(f"Excel okunamadı: {e}")
        st.stop()

    try:
        st.session_state["df"] = prepare_dataframe(raw)
        st.session_state["file_sig"] = file_sig
    except ValueError as e:
        st.error(str(e))
        st.stop()

df: pd.DataFrame = st.session_state["df"]

n = len(df)
st.success(f"**{n}** restoran yüklendi: `{uploaded.name}`")

# ── Instructions ──────────────────────────────────────────────────────────────
with st.expander("Nasıl kullanılır?", expanded=(n < 5)):
    st.markdown(
        """
1. Aşağıdaki tabloda her satır bir restoran. 4 platform için ayrı arama linkleri var.
2. **🔍 linkine tıkla** → yeni sekmede Google arama açılır → restoran o platformda var mı gör.
3. **Checkbox'ı işaretle** (var) veya boş bırak (yok).
4. **Yemeksepeti**'nde marka var ama farklı şubede ise `Different_Branch_on_YS` sütununu işaretle.
5. İstersen `Notes` sütununa not yaz.
6. Üstteki **"Excel olarak indir"** butonuyla sonuçları al.
7. ⚠️ Tarayıcıyı kapatırsan işaretlediklerin gider — **düzenli olarak indir**.
"""
    )

# ── Data editor ────────────────────────────────────────────────────────────────
# Decide which columns to show and in what order
display_cols = []
if NAME_COL in df.columns:
    display_cols.append(NAME_COL)
if "Street" in df.columns:
    display_cols.append("Street")
if "Phone" in df.columns:
    display_cols.append("Phone")

link_cols = ["link_TrendyolGo", "link_Getir", "link_MigrosYemek", "link_Yemeksepeti"]
bool_cols = [
    "On_TrendyolGo",
    "On_Getir",
    "On_MigrosYemek",
    "On_Yemeksepeti",
    "Different_Branch_on_YS",
]

# Interleave link + checkbox for readability
paired = []
for link_col, bool_col in zip(
    ["link_TrendyolGo", "link_Getir", "link_MigrosYemek", "link_Yemeksepeti"],
    ["On_TrendyolGo", "On_Getir", "On_MigrosYemek", "On_Yemeksepeti"],
):
    paired += [link_col, bool_col]

view_cols = display_cols + paired + ["Different_Branch_on_YS", "Notes"]
view_cols = [c for c in view_cols if c in df.columns]

column_config = {
    "link_TrendyolGo": st.column_config.LinkColumn(
        "🔍 TY Go", help="Trendyol Go araması", display_text="aç",
    ),
    "link_Getir": st.column_config.LinkColumn(
        "🔍 Getir", help="Getir Yemek araması", display_text="aç",
    ),
    "link_MigrosYemek": st.column_config.LinkColumn(
        "🔍 Migros", help="Migros Yemek araması", display_text="aç",
    ),
    "link_Yemeksepeti": st.column_config.LinkColumn(
        "🔍 YS", help="Yemeksepeti araması", display_text="aç",
    ),
    "On_TrendyolGo": st.column_config.CheckboxColumn("TY Go ✓"),
    "On_Getir": st.column_config.CheckboxColumn("Getir ✓"),
    "On_MigrosYemek": st.column_config.CheckboxColumn("Migros ✓"),
    "On_Yemeksepeti": st.column_config.CheckboxColumn("YS ✓"),
    "Different_Branch_on_YS": st.column_config.CheckboxColumn(
        "YS farklı şube",
        help="Marka Yemeksepeti'nde var ama bu adresten değil, başka şubeden",
    ),
    "Notes": st.column_config.TextColumn("Not"),
}

disabled_cols = [c for c in view_cols if c not in bool_cols + ["Notes"]]

edited = st.data_editor(
    df[view_cols],
    column_config=column_config,
    disabled=disabled_cols,
    hide_index=True,
    use_container_width=True,
    height=min(600, 60 + 35 * n),
    key="editor",
)

# Persist edits back into session_state (merge editable columns)
for col in bool_cols + ["Notes"]:
    if col in edited.columns:
        st.session_state["df"][col] = edited[col].values

# ── Summary + download ────────────────────────────────────────────────────────
st.divider()

stats = summary(st.session_state["df"])
col1, col2, col3, col4, col5, col6 = st.columns(6)
col1.metric("Toplam", stats["total"])
col2.metric("TY Go'da", stats["On_TrendyolGo"])
col3.metric("Getir'de", stats["On_Getir"])
col4.metric("Migros'ta", stats["On_MigrosYemek"])
col5.metric("YS'de", stats["On_Yemeksepeti"])
col6.metric("YS farklı şube", stats["Different_Branch_on_YS"])

# Build the export DataFrame — drop link columns from the download
export_df = st.session_state["df"].drop(
    columns=[c for c in link_cols if c in st.session_state["df"].columns],
    errors="ignore",
)

buf = io.BytesIO()
with pd.ExcelWriter(buf, engine="openpyxl") as writer:
    export_df.to_excel(writer, index=False, sheet_name="Results")
buf.seek(0)

st.download_button(
    "📥 Excel olarak indir",
    data=buf.getvalue(),
    file_name=f"checked_{uploaded.name}",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    type="primary",
    use_container_width=True,
)
