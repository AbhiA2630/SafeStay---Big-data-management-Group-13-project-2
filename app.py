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
def render_map():
    # a function, so a missing file or service ends only this tab (st.stop() would end the whole app)
    c1, c2 = st.columns(2)
    month = c1.selectbox("Month", range(1, 13), format_func=lambda m: MONTHS[m - 1], index=6)
    budget = c2.number_input("Nightly budget (USD)", min_value=50, max_value=2000, value=200, step=10)

    if not (OUT_DIR / "t4_hotels.csv").exists():
        st.warning(
            "Hotel data is not available yet. "
            "Run Task 4 before viewing the map."
        )
        return

    if not (OUT_DIR / "neighbourhood_month.parquet").exists():
        st.warning(
            "NYPD monthly data is not available yet. "
            "Run Task 1 before viewing recommendations."
        )
        return

    hotels = load_hotels()
    try:
        top10, top5 = load_places(month, budget)
    except Exception as e:   # e.g. Overpass down and nothing cached: keep the rest of the app working
        st.error(f"Places could not be loaded: {e}")
        return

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


with map_tab:
    render_map()

# ---------- Scripted demo steps (T2, T4 live vs cached, nearby, T6, T3) ----------
with demo_tab:
    from datetime import date, timedelta
    st.caption("One section per step of the scripted demo, in the order the TAs ask for them.")

    # ---- Step 1: Task 2 monthly outlook ----
    st.subheader("1. Monthly outlook (Task 2)")
    m2 = st.selectbox("Month", range(1, 13), format_func=lambda m: MONTHS[m - 1], index=6, key="demo_t2_month")
    if st.button("Show outlook", key="demo_t2_go"):
        from tasks.t2_outlook import outlook, summarise
        with st.spinner("Building the outlook..."):
            rows = outlook(m2)
        st.dataframe(rows.round(2), use_container_width=True)
        try:
            with st.spinner("Writing the summary..."):
                text, ok, bad = summarise(rows, m2)
            if ok:
                st.markdown(text)
            else:
                st.warning(f"Summary failed the number check ({bad}); showing the table only.")
        except Exception as e:
            st.warning(f"LLM unavailable ({e}); showing the table only.")
        st.caption("Source: NYPD complaint data 2022-2024 (NYC Open Data), our Task 1 and Task 2 code.")

    # ---- Step 2: Task 4 hotel search, live then cached ----
    st.subheader("2. Hotel search (Task 4): live, then from the cache")
    c1, c2, c3, c4, c5 = st.columns(5)
    ci = c1.date_input("Check-in", value=date.today() + timedelta(days=30), key="demo_ci")
    nights = c2.number_input("Nights", 1, 30, 2, key="demo_nights")
    guests = c3.number_input("Guests", 1, 8, 2, key="demo_guests")
    maxp = c4.number_input("Max $/night", 50, 2000, 200, step=10, key="demo_maxp")
    limit = c5.number_input("Hotels", 10, 60, 20, key="demo_limit")
    m4 = st.selectbox("Avoid the Task 2 top-5 precincts for month", range(1, 13),
                      format_func=lambda m: MONTHS[m - 1], index=ci.month - 1, key="demo_t4_month")
    live = st.toggle("Live API calls (off = answer from the cache)", value=True, key="demo_live")
    if st.button("Search hotels", key="demo_t4_go"):
        import time
        from tasks.t4_hotels import search_hotels, cheapest_options, busy_precincts_from_t2, describe
        t0 = time.time()
        with st.spinner("Searching hotels..." + (" (live, about 1 s per hotel)" if live else "")):
            df, meta = search_hotels(ci, int(nights), int(guests), float(maxp), limit=int(limit), live=live)
        st.session_state.demo_hotels = df
        st.write(f"{len(df)} hotels with prices in {time.time() - t0:.1f} s. "
                 f"Source: Xotelo, **{meta.get('source')}**; oldest price retrieved {meta.get('retrieved_at')} "
                 f"({meta.get('age_hours')} h old).")
        if meta.get("warning"):
            st.warning(meta["warning"])
        if not df.empty:
            try:
                busy = busy_precincts_from_t2(m4)
            except FileNotFoundError:
                from tasks.t2_outlook import outlook
                busy = set(outlook(m4).query("list == 'most'")["precinct"])
            best, calm = cheapest_options(df, float(maxp), busy)
            st.write("Cheapest within budget:", describe(best))
            st.write(f"Cheapest within budget outside the top-5 precincts for {MONTHS[m4 - 1]} {sorted(busy)}:",
                     describe(calm))
            st.dataframe(df, use_container_width=True)

    # ---- Step 3: nearby alternatives ----
    st.subheader("3. Nearby alternatives within 2 km (Task 4)")
    from tasks.t4_nearby import nearby
    hotels_now = st.session_state.get("demo_hotels")
    if hotels_now is None or hotels_now.empty:
        hotels_now = load_hotels()
        st.caption("Using outputs/t4_hotels.csv (run step 2 to use a fresh search).")
    pick = st.selectbox("Hotel the TAs pick", sorted(hotels_now["name"].unique()), key="demo_pick")
    if st.button("Find nearby hotels", key="demo_near_go"):
        key = hotels_now.loc[hotels_now["name"] == pick, "hotel_key"].iloc[0]
        st.dataframe(nearby(hotels_now, key).round(3), use_container_width=True)
        st.caption("Distances computed with our haversine function; precincts from our ray-casting code.")

    # ---- Step 4: best months and one Task 3 comparison ----
    st.subheader("4. Best months (Task 6) and an LLM-vs-data comparison (Task 3)")
    if st.button("Show best months", key="demo_t6_go"):
        from tasks.t6_best_months import best_months
        st.dataframe(best_months().round(2), use_container_width=True)
        st.caption("Source: city_temperature.csv (2020-2024) and our NYPD monthly totals (2022-2024).")
    comp_path = OUT_DIR / "t3_comparison.csv"
    if comp_path.exists():
        comp = pd.read_csv(comp_path)
        labels = comp.drop_duplicates("precinct").sort_values("precinct")
        names = {int(r.precinct): f"{int(r.precinct)} ({r.precinct_name})" for r in labels.itertuples()}
        pc = st.selectbox("Precinct", list(names), format_func=names.get, key="demo_t3_pc")
        one = comp[comp["precinct"] == pc][["experiment", "rating", "est_incidents_per_month", "real_avg"]]
        one = one.rename(columns={"est_incidents_per_month": "LLM estimate (per month)",
                                  "real_avg": "real monthly average"})
        st.dataframe(one.round(1), use_container_width=True, hide_index=True)
        st.caption("LLM estimates are labelled as such; the real average comes from our Task 1 data. "
                   "Full metrics: outputs/t3_metrics.txt.")
    else:
        st.info("Run python -m tasks.t3_llm_compare first.")

    st.subheader("5. Places and neighbourhoods (Task 8)")
    st.write("Use the **Map** tab: pick the month and budget the TAs name.")
