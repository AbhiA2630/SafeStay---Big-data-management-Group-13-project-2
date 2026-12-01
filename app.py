"""SafeStay web app (Task 5). Owner: D.   Run: streamlit run app.py

Keys are read server-side from .env (common/env.py) - never shown or typed in the app.
"""
import pandas as pd
import streamlit as st

from common.config import MONTHS, OUT_DIR
from tasks.t5_assistant import new_state, handle_message

st.set_page_config(page_title="SafeStay NYC", layout="wide")
st.title("SafeStay NYC")
st.caption("Reported incidents are not the same as risk to a visitor. "
           "Data: NYPD complaints 2022-2024 (NYC Open Data), Xotelo hotel prices, © OpenStreetMap contributors.")


# ---------- cached loaders: no repeat work on every rerun ----------
@st.cache_data
def load_monthly():
    return pd.read_parquet(OUT_DIR / "neighbourhood_month.parquet")


@st.cache_data
def load_hotels():
    return pd.read_csv(OUT_DIR / "t4_hotels.csv")


@st.cache_data
def load_places(month: int, max_price: float):
    from tasks.t8_places import places
    return places(month, max_price)


def source_line(s):
    """One readable line per source: name, type, and for prices when and whether live or cached."""
    if not isinstance(s, dict):
        return f"Source: {s}"
    parts = [f"Source: {s.get('name', 'unknown')}",
             "our processed data" if s.get("kind") == "data" else "API response"]
    if s.get("retrieved_at"):
        when = f"retrieved {str(s['retrieved_at'])[:16].replace('T', ' ')} UTC"
        if s.get("cache_status") == "cached" and s.get("age_hours") is not None:
            when += f" (cached, {s['age_hours']:.1f} h old)"
        elif s.get("cache_status"):
            when += f" ({s['cache_status']})"
        parts.append(when)
    return " · ".join(parts)


chat_tab, map_tab, demo_tab = st.tabs(["Chat", "Map", "Demo steps"])

# ---------- Chat page ----------
with chat_tab:
    if "state" not in st.session_state:
        st.session_state.state = new_state()
        st.session_state.sources = {}   # message index -> sources list

    if st.button("New conversation"):
        st.session_state.state = new_state()
        st.session_state.sources = {}
        st.rerun()

    for i, m in enumerate(st.session_state.state["history"]):
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            for s in st.session_state.sources.get(i, []):
                st.caption(source_line(s))

    if prompt := st.chat_input("Ask about hotels, reported incidents, best months or places to visit in New York"):
        with st.spinner("Working..."):
            reply, state, sources = handle_message(prompt, st.session_state.state)
        st.session_state.state = state
        st.session_state.sources[len(state["history"]) - 1] = sources
        st.rerun()

    with st.expander("Details collected so far"):
        st.json(st.session_state.state["fields"])

# ---------- Map page ----------
with map_tab:
    c1, c2 = st.columns(2)
    month = c1.selectbox("Month", range(1, 13), format_func=lambda m: MONTHS[m - 1], index=6)
    budget = c2.number_input("Nightly budget (USD)", min_value=50, max_value=2000, value=200, step=10)

    if not (OUT_DIR / "t4_hotels.csv").exists():
        st.warning(
            "Hotel data is not available yet. "
            "Run Task 4 before viewing the map."
        )
        st.stop()

    if not (OUT_DIR / "neighbourhood_month.parquet").exists():
        st.warning(
            "NYPD monthly data is not available yet. "
            "Run Task 1 before viewing recommendations."
        )
        st.stop()

    hotels = load_hotels()
    top10, top5 = load_places(month, budget)

    # st.map accepts a color column: hotels and attractions in different colours
    h = hotels.assign(color="#1f77b4", size=40)[["lat", "lon", "color", "size"]]
    a = top10.assign(color="#d62728", size=80)[["lat", "lon", "color", "size"]]
    st.map(pd.concat([h, a]), latitude="lat", longitude="lon", color="color", size="size")
    st.caption("Blue: hotels · Red: top 10 places. Map data © OpenStreetMap contributors.")
    st.caption(f"Hotel prices retrieved: {hotels['retrieved_at'].min()} to {hotels['retrieved_at'].max()}")

    st.subheader(f"Top 10 places to visit in {MONTHS[month - 1]}")
    st.dataframe(top10, use_container_width=True)
    st.subheader("Top 5 precincts to stay in or explore")
    st.dataframe(top5, use_container_width=True)
    st.caption("Source: our Task 8 scoring over OpenStreetMap attractions, Task 2 incident averages, Task 4 hotels.")

# ---------- Scripted demo steps (T2, T4 live vs cached, nearby, T6, T3) ----------
with demo_tab:
    st.info("TODO(D): one section per scripted demo step so the TAs' requests run with one click.")
