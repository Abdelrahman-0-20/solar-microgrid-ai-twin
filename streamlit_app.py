"""Streamlit mirror of the microgrid digital twin dashboard.

Run:  streamlit run streamlit_app.py   (backend on :8000 first)

Talks to the same FastAPI control plane as the Next.js dashboard:
state, events, simulate/start|pause|step, attack start|stop, forecast.
"""

import httpx
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Microgrid digital twin", layout="wide")

ATTACKS = {
    "mitm_spoof": "MITM spoof",
    "replay_stale": "Replay stale",
    "dos_flood": "DoS flood",
}


def _api(path: str, method: str = "GET"):
    base = st.session_state.get("api_base", "http://127.0.0.1:8000")
    try:
        r = httpx.request(method, f"{base}{path}", timeout=5.0)
        r.raise_for_status()
        return r.json()
    except Exception as e:  # backend down / network error
        st.error(f"Backend unreachable ({base}): {e}")
        return None


def _append_point(state: dict) -> None:
    st.session_state.history.append(
        {
            "t_s": state["t_s"],
            "pv_kw": state["pv_kw"],
            "soc_pct": state["soc_pct"],
            "v_pv_pu": (state.get("voltages_pu") or {}).get("pv", 0.0),
        }
    )
    st.session_state.history = st.session_state.history[-120:]


def _diagram(state: dict | None):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7, 4))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 5)
    ax.axis("off")
    v = (state or {}).get("voltages_pu") or {}
    boxes = [
        (2, 2.0, "PV", None if not state else f"{state['pv_kw']:.1f} kW"),
        (5, 2.0, "BATT", None if not state else f"{state['battery_kw']:.1f} kW · SOC {state['soc_pct']:.0f}%"),
        (8, 2.0, "LOAD", None if not state else f"{v.get('load', 0.0):.3f} p.u."),
    ]
    ax.add_patch(plt.Circle((5, 4.2), 0.6, fill=False, lw=2))
    ax.text(0.5, 0.86, "SLACK", ha="center", va="center", fontsize=9, fontweight="bold", transform=ax.transAxes)
    for x, y, title, value in boxes:
        ax.plot([5, x], [3.6, 2.7], color="gray", lw=2)
        rect = plt.Rectangle((x - 1.1, y - 0.62), 2.2, 1.24, fill=False, lw=1.5)
        ax.add_patch(rect)
        ax.text(x, y + 0.28, title, ha="center", fontsize=10, fontweight="bold")
        ax.text(x, y - 0.25, value or "—", ha="center", fontsize=9)
    return fig


@st.fragment(run_every=2)
def stream_panel():
    st.subheader("Live twin state")
    data = _api("/state")
    if not data:
        st.info("Start the backend (uvicorn on :8000), then step or run the simulation.")
        return
    state = data["state"]
    _append_point(state)
    with st.container(horizontal=True):
        st.metric("PV", f"{state['pv_kw']:.1f} kW", border=True)
        st.metric("Battery", f"{state['battery_kw']:.1f} kW", border=True)
        st.metric("SOC", f"{state['soc_pct']:.1f}%", border=True)
        st.metric("Solver", state["solver_status"], border=True)
    col1, col2 = st.columns([1, 1])
    with col1:
        with st.container(border=True):
            st.subheader("Single-line diagram")
            st.pyplot(_diagram(state), clear_figure=True)
    with col2:
        with st.container(border=True):
            st.subheader("History")
            hist = pd.DataFrame(st.session_state.history)
            if not hist.empty:
                st.line_chart(hist, x="t_s", y=["pv_kw", "soc_pct", "v_pv_pu"])
            else:
                st.caption("No steps yet.")
    with st.container(border=True):
        st.subheader("Security events")
        events = _api("/events") or []
        if events:
            st.dataframe(pd.DataFrame(events), hide_index=True)
        else:
            st.caption("No security events yet.")


def main() -> None:
    st.session_state.setdefault("history", [])
    st.session_state.setdefault("api_base", "http://127.0.0.1:8000")
    st.title("Microgrid digital twin")
    st.caption("pandapower physics · Modbus OT lab · live twin (Streamlit mirror)")

    with st.sidebar:
        st.subheader("Backend")
        st.text_input("API base", key="api_base")
        st.divider()
        st.subheader("Simulation")
        c1, c2, c3 = st.columns(3)
        if c1.button("Run"):
            _api("/simulate/start", "POST")
        if c2.button("Pause"):
            _api("/simulate/pause", "POST")
        if c3.button("Step"):
            _api("/simulate/step", "POST")
        st.divider()
        st.subheader("OT attacks (lab only)")
        active = set()
        for key, label in ATTACKS.items():
            if st.button(f"{label}: start"):
                _api(f"/attack/start?attack={key}", "POST")
            if st.button(f"{label}: stop"):
                _api(f"/attack/stop?attack={key}", "POST")
        st.divider()
        st.subheader("Forecast")
        if st.button("Fetch next 12-step forecast"):
            fc = _api("/forecast")
            if fc:
                st.session_state["forecast"] = fc
            else:
                st.session_state.pop("forecast", None)
    if "forecast" in st.session_state:
        fc = st.session_state["forecast"]
        with st.container(border=True):
            st.subheader("Forecast (12 steps)")
            df = pd.DataFrame({"pv_kw": fc["pv_kw"], "load_kw": fc["load_kw"]})
            st.line_chart(df)
            st.caption(f"MAE vs persistence — PV {fc['mae_pv_kw']:.2f} (base {fc['pv_baseline_mae_kw']:.2f}) · load {fc['mae_load_kw']:.2f} (base {fc['load_baseline_mae_kw']:.2f})")
    stream_panel()


main()
