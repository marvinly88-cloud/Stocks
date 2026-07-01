"""
dividenden_rechner.py
---------------------
Dividenden-Rechner: Du traegst deine Positionen ein (Ticker + investierter
Betrag). Das Tool schaetzt anhand der Dividenden der letzten 12 Monate, wie
viel Dividende du pro Jahr erwarten kannst - aufgeteilt auf die Monate.

Grundlage ist die echte Ausschuettungs-Historie (Ticker.dividends), nicht die
oft ungenaue Kennzahl 'dividendYield'.

STARTEN (nicht mit F5 in Spyder!):
    Im Anaconda Prompt:  streamlit run dividenden_rechner.py
"""

import os
from datetime import datetime

import pandas as pd
import streamlit as st
import yfinance as yf
import plotly.graph_objects as go

MONATE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun",
          "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]

# Portfolio wird neben diesem Skript als CSV gespeichert.
PORTFOLIO_PFAD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "portfolio.csv")


def lade_portfolio() -> pd.DataFrame:
    """Liest das gespeicherte Portfolio - oder Beispielwerte, wenn keins da ist."""
    if os.path.exists(PORTFOLIO_PFAD):
        try:
            return pd.read_csv(PORTFOLIO_PFAD)
        except Exception:
            pass
    return pd.DataFrame({"Ticker": ["KO", "O", "AAPL"],
                         "Betrag": [2000.0, 2000.0, 2000.0]})


# ---------------------------------------------------------------------------
# Datenbeschaffung
# ---------------------------------------------------------------------------
@st.cache_data(ttl=3600)
def hole_dividenden_info(ticker: str) -> dict:
    """Kurs, Waehrung und Dividenden der letzten 12 Monate (pro Aktie, je Monat)."""
    tk = yf.Ticker(ticker)
    fi = tk.fast_info
    price = getattr(fi, "last_price", None)
    cur = getattr(fi, "currency", None) or ""

    monatlich_ps = [0.0] * 12  # Dividende pro Aktie je Kalendermonat
    annual_ps = 0.0
    div = tk.dividends
    if div is not None and len(div) > 0:
        # Nur Zahlungen der letzten 12 Monate als Schaetzung fuers naechste Jahr.
        cutoff = pd.Timestamp.now(tz=div.index.tz) - pd.DateOffset(months=12)
        letzte = div[div.index > cutoff]
        for ts, betrag in letzte.items():
            monatlich_ps[ts.month - 1] += float(betrag)
            annual_ps += float(betrag)

    return {"price": price, "currency": cur,
            "annual_ps": annual_ps, "monatlich_ps": monatlich_ps}


@st.cache_data(ttl=3600)
def hole_wechselkurs(von: str, nach: str) -> float:
    """Wechselkurs von -> nach (z.B. USD->EUR). 1.0 wenn gleich, None wenn unbekannt."""
    if not von or not nach or von == nach:
        return 1.0
    # Erst direktes Paar, dann inverses Paar als Fallback.
    for paar, invertieren in ((f"{von}{nach}=X", False), (f"{nach}{von}=X", True)):
        try:
            r = getattr(yf.Ticker(paar).fast_info, "last_price", None)
            if r:
                return 1.0 / r if invertieren else r
        except Exception:
            pass
    return None


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------
st.set_page_config(page_title="Dividenden-Rechner", page_icon="💰", layout="wide")
st.title("💰 Dividenden-Rechner")
st.caption("Schaetzung auf Basis der Dividenden der letzten 12 Monate. "
           "Keine Garantie fuer die Zukunft - Unternehmen koennen Dividenden "
           "kuerzen oder erhoehen.")

ziel = st.selectbox(
    "Zielwaehrung (alle Dividenden werden hierin umgerechnet)",
    ["EUR", "USD", "GBP", "CHF"], index=0,
)

st.subheader("1) Deine Positionen")
st.write("Trage Ticker und investierten Betrag **in der Heimatwaehrung der "
         "jeweiligen Aktie** ein (also USD bei US-Aktien). Zeilen unten per "
         "**+** hinzufuegen oder mit der Maus loeschen.")

# Editierbare Tabelle als Eingabe - vorbelegt mit dem gespeicherten Portfolio.
eingabe = st.data_editor(
    lade_portfolio(), num_rows="dynamic", use_container_width=True, hide_index=True,
    column_config={
        "Ticker": st.column_config.TextColumn("Ticker", help="z.B. KO, O, SAP.DE"),
        "Betrag": st.column_config.NumberColumn("Betrag", min_value=0.0,
                                                format="%.2f", help="investierte Summe"),
    },
)

# Speichern / Status.
b1, b2 = st.columns([1, 4])
if b1.button("💾 Speichern"):
    # Leere Zeilen vor dem Speichern entfernen.
    sauber = eingabe[eingabe["Ticker"].notna()
                     & (eingabe["Ticker"].astype(str).str.strip() != "")]
    sauber.to_csv(PORTFOLIO_PFAD, index=False)
    st.success(f"{len(sauber)} Positionen gespeichert.")
if os.path.exists(PORTFOLIO_PFAD):
    stand = datetime.fromtimestamp(os.path.getmtime(PORTFOLIO_PFAD)).strftime("%d.%m.%Y %H:%M")
    b2.caption(f"📁 Gespeichert: {PORTFOLIO_PFAD}  ·  Stand: {stand}")

# ---------------------------------------------------------------------------
# Berechnung
# ---------------------------------------------------------------------------
monats_summe = [0.0] * 12
zeilen = []
gesamt_invest = 0.0   # in Zielwaehrung

for _, row in eingabe.iterrows():
    tk = str(row["Ticker"] or "").upper().strip()
    betrag = row["Betrag"]
    if not tk or betrag is None or pd.isna(betrag) or float(betrag) <= 0:
        continue
    betrag = float(betrag)

    info = hole_dividenden_info(tk)
    if not info["price"]:
        zeilen.append({"Ticker": tk, "Betrag": betrag, "Status": "kein Kurs gefunden"})
        continue

    # Wechselkurs von der Heimatwaehrung der Aktie in die Zielwaehrung.
    kurs = hole_wechselkurs(info["currency"], ziel)
    if kurs is None:
        zeilen.append({"Ticker": tk, "Betrag": betrag,
                       "Status": f"kein Wechselkurs {info['currency']}→{ziel}"})
        continue

    anteile = betrag / info["price"]
    # Dividende in Heimatwaehrung * Wechselkurs = Dividende in Zielwaehrung.
    jahres = anteile * info["annual_ps"] * kurs
    for i in range(12):
        monats_summe[i] += anteile * info["monatlich_ps"][i] * kurs

    gesamt_invest += betrag * kurs   # investierten Betrag ebenfalls umrechnen
    rendite = info["annual_ps"] / info["price"] if info["price"] else 0.0
    zeilen.append({
        "Ticker": tk, "Betrag": betrag, "Whg": info["currency"],
        "Kurs": info["price"], "Wechselkurs": kurs,
        "Anteile": anteile, "Div-Rendite": rendite * 100,  # Prozent, waehrungsneutral
        f"Jahresdiv ({ziel})": jahres,
    })

jahres_gesamt = sum(monats_summe)
einheit = ziel

# ---------------------------------------------------------------------------
# Ausgabe
# ---------------------------------------------------------------------------
st.subheader("2) Ergebnis")
st.caption(f"Alle Betraege in {ziel}, umgerechnet zum aktuellen Wechselkurs.")

k1, k2, k3 = st.columns(3)
k1.metric("Dividende / Jahr", f"{jahres_gesamt:,.2f} {einheit}")
k2.metric("Ø pro Monat", f"{jahres_gesamt / 12:,.2f} {einheit}")
rendite_gesamt = jahres_gesamt / gesamt_invest if gesamt_invest else 0.0
k3.metric("Portfolio-Dividendenrendite", f"{rendite_gesamt:.2%}")

# Monats-Balkendiagramm.
st.markdown("**Erwartete Dividende pro Monat**")
fig = go.Figure(go.Bar(
    x=MONATE, y=monats_summe,
    marker_color="#1a9850",
    text=[f"{v:,.0f}" for v in monats_summe], textposition="outside",
    hovertemplate="%{x}: %{y:,.2f} " + einheit + "<extra></extra>",
))
fig.update_layout(height=360, margin=dict(l=10, r=10, t=10, b=10),
                  yaxis_title=f"Dividende ({einheit})", xaxis=dict(fixedrange=True),
                  yaxis=dict(fixedrange=True))
st.plotly_chart(fig, use_container_width=True)

# Aufschluesselung pro Position.
st.markdown("**Aufschluesselung pro Position**")
if zeilen:
    tab = pd.DataFrame(zeilen)
    st.dataframe(
        tab, use_container_width=True, hide_index=True,
        column_config={
            "Betrag": st.column_config.NumberColumn(format="%.2f"),
            "Kurs": st.column_config.NumberColumn(format="%.2f"),
            "Wechselkurs": st.column_config.NumberColumn(format="%.4f"),
            "Anteile": st.column_config.NumberColumn(format="%.3f"),
            "Div-Rendite": st.column_config.NumberColumn(format="%.2f%%"),
            f"Jahresdiv ({ziel})": st.column_config.NumberColumn(format="%.2f"),
        },
    )
else:
    st.info("Trage oben mindestens eine Position mit Betrag ein.")
