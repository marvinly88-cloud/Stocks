"""
screener.py
-----------
Aktien-Screener: Gib eine Liste von Tickern vor (oder nimm eine Voreinstellung).
Das Tool laedt die Fundamentaldaten einmal und du filterst dann blitzschnell
nach KGV, Dividendenrendite, Marktkapitalisierung, Umsatzwachstum und Sektor.

Hinweis: yfinance hat keinen Massen-Screener - die Daten werden pro Aktie
geladen. Erstes Laden dauert etwas, danach ist alles gecacht.

STARTEN (nicht mit F5 in Spyder!):
    Im Anaconda Prompt:  streamlit run screener.py
"""

import pandas as pd
import streamlit as st
import yfinance as yf

# Voreingestellte Aktien-Universen (Indizes Stand 2026-06, per Wikipedia/Yahoo).
# Bei Listen aendert sich die Zusammensetzung gelegentlich - du kannst die Ticker
# im Textfeld jederzeit anpassen.
UNIVERSEN = {
    "US Big & Dividenden (Mix)": (
        "AAPL MSFT GOOGL AMZN NVDA META JNJ KO PEP PG JPM V MA XOM CVX "
        "O MCD HD ABBV PFE T VZ"
    ),
    "DAX (40)": (
        "ADS.DE AIR.PA ALV.DE BAS.DE BAYN.DE BEI.DE BMW.DE BNR.DE CBK.DE CON.DE "
        "DTG.DE DBK.DE DB1.DE DHL.DE DTE.DE EOAN.DE FRE.DE FME.DE G1A.DE HNR1.DE "
        "HEI.DE HEN3.DE IFX.DE MBG.DE MRK.DE MTX.DE MUV2.DE PAH3.DE QIA.DE RHM.DE "
        "RWE.DE SAP.DE G24.DE SIE.DE ENR.DE SHL.DE SY1.DE VOW3.DE VNA.DE ZAL.DE"
    ),
    "MDAX (50)": (
        "AIXA.DE AT1.DE NDA.DE BC8.DE BFSA.DE GBF.DE AFX.DE EVD.DE DHER.DE LHA.DE "
        "ECV.DE EVK.DE EVT.DE FRA.DE FNTN.DE FRE.DE FPE3.DE G1A.DE GXI.DE HLE.DE "
        "HFG.DE HAG.DE HOT.DE BOSS.DE JEN.DE JUN3.DE SDF.DE KGX.DE KBX.DE KRN.DE "
        "LXS.DE LEG.DE NEM.DE NDX1.DE PUM.DE RAA.DE RDC.DE RRTL.DE G24.DE WAF.DE "
        "STM.DE SAX.DE TEG.DE TLX.DE TMV.DE TKA.DE 8TRA.DE TUI1.DE UTDI.DE WCH.DE"
    ),
    "SDAX (~67)": (
        "1U1.DE ADV.DE ACT.DE 1AST.DE AOF.DE BSL.DE BFSA.DE COK.DE CWC.DE DMP.DE "
        "DBAN.DE DEQ.DE PBB.DE EUZ.DE EIN.DE EKT.DE EVT.DE FIE.DE GFT.DE GYC.DE "
        "GLJ.DE HABA.DE HDD.DE HFG.DE HBH.DE HYQ.DE INH.DE IXX.DE JST.DE JUN3.DE "
        "KTN.DE KSB.DE KWS.DE MBB.DE ILM1.DE MLP.DE MUX.DE NA9.DE NOEJ.DE OBCK.DE "
        "PAT.DE PNE3.DE TPE.DE RDC.DE SFQ.DE 1SXP.DE YSN.DE F3C.DE SLYG.DE S92.DE "
        "SPG.DE STO3.DE SBS.DE TMV.DE TNIE.DE VBK.DE V1NC.DE VOS.DE WAC.DE DOU.DE "
        "DRW3.DE DUE.DE VH2.DE KCO.DE SAX.DE SZU.DE SIX3.DE"
    ),
    "Dividenden-Fokus (US)": (
        "O KO PEP PG JNJ ABBV MCD XOM CVX T VZ MMM MO PM"
    ),
}


@st.cache_data(ttl=86400, show_spinner=False)
def hole_screener_daten(ticker: str) -> dict:
    """Laedt die Kennzahlen einer Aktie. Wird pro Ticker gecacht (24h)."""
    leer = {"Ticker": ticker, "Name": None, "Sektor": None, "Kurs": None,
            "Marktkap (Mrd)": None, "KGV (fwd)": None, "KGV (akt)": None,
            "Div-Rendite (%)": None, "Op-Marge (%)": None, "Umsatzwachstum (%)": None}
    try:
        tk = yf.Ticker(ticker)
        info = tk.info
        price = info.get("currentPrice") or getattr(tk.fast_info, "last_price", None)
        dr = info.get("dividendRate")
        mcap = info.get("marketCap")
        opm = info.get("operatingMargins")
        rev = info.get("revenueGrowth")
        return {
            "Ticker": ticker,
            "Name": info.get("shortName") or info.get("longName"),
            "Sektor": info.get("sector"),
            "Kurs": price,
            "Marktkap (Mrd)": mcap / 1e9 if mcap else None,
            "KGV (fwd)": info.get("forwardPE"),
            "KGV (akt)": info.get("trailingPE"),
            "Div-Rendite (%)": (dr / price * 100) if (dr and price) else None,
            "Op-Marge (%)": opm * 100 if opm is not None else None,
            "Umsatzwachstum (%)": rev * 100 if rev is not None else None,
        }
    except Exception:
        return leer


def parse_ticker(text: str) -> list:
    """Zerlegt freien Text (Komma/Leerzeichen/Zeilen) in eine Ticker-Liste."""
    roh = text.replace(",", " ").replace("\n", " ").split()
    gesehen, ergebnis = set(), []
    for t in roh:
        t = t.upper().strip()
        if t and t not in gesehen:
            gesehen.add(t)
            ergebnis.append(t)
    return ergebnis


def baue_dataframe(tickers: list) -> pd.DataFrame:
    rows = []
    prog = st.progress(0.0, text="Lade Fundamentaldaten ...")
    for i, t in enumerate(tickers):
        rows.append(hole_screener_daten(t))
        prog.progress((i + 1) / len(tickers), text=f"Lade {t} ({i + 1}/{len(tickers)})")
    prog.empty()
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Bewertung / Scoring (mechanische Heuristik, KEINE Anlageberatung!)
# ---------------------------------------------------------------------------
# Jede Kennzahl wird in einen Teil-Score 0..1 uebersetzt und gewichtet
# gemittelt. Fehlende Kennzahlen werden uebersprungen (Gewicht faellt weg).
GEWICHTE = {"kgv": 0.30, "div": 0.20, "marge": 0.25, "wachstum": 0.25}


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def bewerte_zeile(r) -> pd.Series:
    teil, gew = [], []
    # Guenstiges KGV ist besser: KGV 10 -> 1.0, KGV 40 -> 0.0.
    k = r["KGV (fwd)"]
    if pd.notna(k) and k > 0:
        teil.append(_clamp((40 - k) / 30)); gew.append(GEWICHTE["kgv"])
    # Hoehere Dividende besser: 0% -> 0.0, >=5% -> 1.0.
    d = r["Div-Rendite (%)"]
    if pd.notna(d):
        teil.append(_clamp(d / 5)); gew.append(GEWICHTE["div"])
    # Hoehere operative Marge besser: 0% -> 0.0, >=30% -> 1.0.
    m = r["Op-Marge (%)"]
    if pd.notna(m):
        teil.append(_clamp(m / 30)); gew.append(GEWICHTE["marge"])
    # Hoeheres Wachstum besser: -10% -> 0.0, 0% -> 0.33, >=20% -> 1.0.
    g = r["Umsatzwachstum (%)"]
    if pd.notna(g):
        teil.append(_clamp((g + 10) / 30)); gew.append(GEWICHTE["wachstum"])

    if not gew:
        return pd.Series({"Score": None, "Empfehlung": "keine Daten"})
    score = sum(t * w for t, w in zip(teil, gew)) / sum(gew) * 100
    if score >= 66:
        label = "🟢 Kaufen"
    elif score >= 45:
        label = "🟡 Halten"
    else:
        label = "🔴 Meiden"
    return pd.Series({"Score": round(score, 1), "Empfehlung": label})


def bewerte_df(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df[["Score", "Empfehlung"]] = df.apply(bewerte_zeile, axis=1)
    # Bewertungsspalten nach vorne ziehen.
    vorne = ["Ticker", "Name", "Empfehlung", "Score"]
    rest = [c for c in df.columns if c not in vorne]
    return df[vorne + rest]


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------
st.set_page_config(page_title="Aktien-Screener", page_icon="🔎", layout="wide")
st.title("🔎 Aktien-Screener")

st.subheader("1) Aktien-Universum")
preset = st.selectbox("Voreinstellung", list(UNIVERSEN.keys()))
text = st.text_area("Ticker (durch Leerzeichen/Komma getrennt, beliebig ergaenzbar)",
                    value=UNIVERSEN[preset], height=80)
tickers = parse_ticker(text)
hinweis = " · erstes Laden kann ~1 Minute dauern" if len(tickers) > 40 else ""
st.caption(f"{len(tickers)} Ticker erkannt{hinweis}.")

if st.button("📥 Daten laden / aktualisieren", type="primary"):
    if tickers:
        st.session_state["screener_df"] = baue_dataframe(tickers)

df = st.session_state.get("screener_df")
if df is None or df.empty:
    st.info("Ticker eingeben und auf **Daten laden** klicken.")
    st.stop()

df = bewerte_df(df)   # Score + Empfehlung berechnen

# ---------------------------------------------------------------------------
# Filter
# ---------------------------------------------------------------------------
st.subheader("2) Filter")
with st.sidebar:
    st.header("Filter-Kriterien")
    empf_wahl = st.multiselect("Empfehlung (leer = alle)",
                               ["🟢 Kaufen", "🟡 Halten", "🔴 Meiden"])
    max_kgv = st.number_input("Max. KGV (forward)", value=1000.0, step=1.0)
    min_div = st.number_input("Min. Dividendenrendite (%)", value=0.0, step=0.5)
    min_mcap = st.number_input("Min. Marktkap (Mrd)", value=0.0, step=10.0)
    min_growth = st.number_input("Min. Umsatzwachstum (%)", value=-1000.0, step=1.0)
    sektoren_alle = sorted([s for s in df["Sektor"].dropna().unique()])
    sektoren = st.multiselect("Sektoren (leer = alle)", sektoren_alle)

f = df.copy()
if empf_wahl:
    f = f[f["Empfehlung"].isin(empf_wahl)]
if max_kgv < 1000:
    f = f[f["KGV (fwd)"].notna() & (f["KGV (fwd)"] <= max_kgv)]
if min_div > 0:
    f = f[f["Div-Rendite (%)"].notna() & (f["Div-Rendite (%)"] >= min_div)]
if min_mcap > 0:
    f = f[f["Marktkap (Mrd)"].notna() & (f["Marktkap (Mrd)"] >= min_mcap)]
if min_growth > -1000:
    f = f[f["Umsatzwachstum (%)"].notna() & (f["Umsatzwachstum (%)"] >= min_growth)]
if sektoren:
    f = f[f["Sektor"].isin(sektoren)]

# ---------------------------------------------------------------------------
# Ergebnis
# ---------------------------------------------------------------------------
st.subheader("3) Ergebnis")
st.metric("Treffer", f"{len(f)} von {len(df)}")

# Standardmaessig nach Score absteigend sortieren (beste zuerst).
f = f.sort_values("Score", ascending=False, na_position="last")

st.dataframe(
    f, use_container_width=True, hide_index=True,
    column_config={
        "Score": st.column_config.ProgressColumn(
            "Score", min_value=0, max_value=100, format="%.0f"),
        "Kurs": st.column_config.NumberColumn(format="%.2f"),
        "Marktkap (Mrd)": st.column_config.NumberColumn(format="%.1f"),
        "KGV (fwd)": st.column_config.NumberColumn(format="%.1f"),
        "KGV (akt)": st.column_config.NumberColumn(format="%.1f"),
        "Div-Rendite (%)": st.column_config.NumberColumn(format="%.2f"),
        "Op-Marge (%)": st.column_config.NumberColumn(format="%.1f"),
        "Umsatzwachstum (%)": st.column_config.NumberColumn(format="%.1f"),
    },
)
st.caption("Tipp: Auf eine Spaltenueberschrift klicken sortiert die Tabelle.")

with st.expander("ℹ️ Wie kommt die Empfehlung zustande?"):
    st.markdown(
        """
Der **Score (0–100)** ist ein gewichteter Mittelwert aus vier Kennzahlen:

| Kennzahl | Gewicht | „gut" = |
|----------|:------:|---------|
| KGV (forward) | 30 % | niedrig (≤ 10 top, ≥ 40 schwach) |
| Dividendenrendite | 20 % | hoch (≥ 5 % top) |
| Operative Marge | 25 % | hoch (≥ 30 % top) |
| Umsatzwachstum | 25 % | hoch (≥ 20 % top) |

Daraus die **Empfehlung**: 🟢 Kaufen ≥ 66 · 🟡 Halten 45–66 · 🔴 Meiden < 45.
Fehlt eine Kennzahl, zählt sie nicht mit.
"""
    )

st.warning(
    "⚠️ **Keine Anlageberatung.** Der Score ist eine rein mechanische "
    "Kennzahlen-Heuristik. Er ignoriert Verschuldung, Geschaeftsmodell, "
    "Wettbewerb, Bewertungskontext und Zukunft. Nutze ihn nur zur Vorsortierung "
    "und triff Anlageentscheidungen niemals allein auf dieser Basis."
)

st.download_button("⬇️ Als CSV speichern", f.to_csv(index=False).encode("utf-8"),
                   file_name="screener_ergebnis.csv", mime="text/csv")
