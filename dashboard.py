"""
dashboard.py
------------
Aktien-Vergleich mit "Wisch-Messung": Maustaste in einem Chart druecken,
gedrueckt halten und nach rechts ziehen. Das Kurs-Stueck vom Startpunkt bis
zur Maus wird live eingefaerbt - gruen = hoeher als am Start (Gewinn),
rot = tiefer (Verlust). Beides passiert parallel in beiden Charts ab dem
selben Datum, so dass man die Entwicklung beider Aktien direkt vergleicht.

Die Interaktion laeuft als eigenes Plotly+JavaScript-Widget im Browser
(ueber st.components.html), damit das Ziehen in Echtzeit funktioniert.

STARTEN (nicht mit F5 in Spyder!):
    Im Anaconda Prompt:  streamlit run dashboard.py
"""

import json

import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import yfinance as yf

TRADING_DAYS = 252


@st.cache_data(ttl=3600)
def lade_kursdaten(ticker: str, period: str, interval: str) -> pd.DataFrame:
    df = yf.download(
        ticker, period=period, interval=interval,
        auto_adjust=True, progress=False,
    )
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df


@st.cache_data(ttl=3600)
def hole_waehrung(ticker: str) -> str:
    """Liest die Notierungs-Waehrung (z.B. USD, EUR) - schnell ueber fast_info."""
    try:
        fi = yf.Ticker(ticker).fast_info
        cur = fi.get("currency") if hasattr(fi, "get") else getattr(fi, "currency", None)
        return cur or ""
    except Exception:
        return ""


def kennzahlen(close: pd.Series) -> dict:
    r = np.log(close / close.shift(1))
    ann_vol = r.std() * np.sqrt(TRADING_DAYS)
    ann_ret = r.mean() * TRADING_DAYS
    return {"ret": ann_ret, "vol": ann_vol,
            "sharpe": ann_ret / ann_vol if ann_vol else float("nan")}


# ---------------------------------------------------------------------------
# Das interaktive Widget (HTML + JavaScript)
# ---------------------------------------------------------------------------
# JS-Teil als normaler String (KEIN f-string!), damit die geschweiften Klammern
# von JavaScript/CSS nicht mit Python kollidieren. Die Daten kommen als
# PAYLOAD-Variable per json.dumps hinein.
JS_BODY = """
const D   = PAYLOAD.dates;
const Dms = D.map(function(s){ return Date.parse(s); });  // Datum -> Millisekunden
const S1  = PAYLOAD.s1,  S2  = PAYLOAD.s2;
const N1  = PAYLOAD.n1,  N2  = PAYLOAD.n2;
const GREEN = "#1a9850", RED = "#d73027";

function gd(id){ return document.getElementById(id); }

function baseTrace(y, cur){
  // Tooltip beim Hovern: Datum (TT.MM.JJJJ) + Kurs mit korrekter Waehrung.
  return {x:D, y:y, mode:"lines", line:{color:"#c2c2c2", width:1.5},
          hovertemplate:"%{x|%d.%m.%Y}<br><b>%{y:.2f} "+cur+"</b><extra></extra>"};
}
function hlTrace(){
  return {x:[], y:[], mode:"lines", line:{color:GREEN, width:3}, hoverinfo:"skip"};
}
function makeLayout(title){
  return {title:{text:title, font:{size:14}}, height:320, showlegend:false,
          margin:{l:55, r:15, t:34, b:24}, hovermode:"x", dragmode:false,
          paper_bgcolor:"#ffffff", plot_bgcolor:"#ffffff",
          // showspikes = senkrechte Hilfslinie, die der Maus folgt.
          xaxis:{fixedrange:true, showspikes:true, spikemode:"across",
                 spikethickness:1, spikecolor:"#888", spikedash:"dot"},
          yaxis:{fixedrange:true}};
}
const cfg = {displayModeBar:false, scrollZoom:false, staticPlot:false};

let startIdx = null, dragging = false, activeId = null;

// Mausposition -> naechstgelegener Datenpunkt (ueber die Pixel-Achse von Plotly).
function idxFromEvent(id, e){
  const g  = gd(id);
  const xa = g._fullLayout.xaxis;
  const bb = g.getBoundingClientRect();
  let px = e.clientX - bb.left - xa._offset;          // Pixel ab Achsen-Nullpunkt
  px = Math.max(0, Math.min(px, xa._length));         // auf Plotbreite begrenzen
  const xval = xa.p2d(px);                            // Pixel -> Datum
  const t = (typeof xval === "number") ? xval : Date.parse(xval);
  let best = 0, bestd = Infinity;                     // naechsten Tag suchen
  for(let i=0; i<Dms.length; i++){
    const dd = Math.abs(Dms[i] - t);
    if(dd < bestd){ bestd = dd; best = i; }
  }
  return best;
}

function paint(id, y, sIdx, eIdx){
  const lo = Math.min(sIdx,eIdx), hi = Math.max(sIdx,eIdx);
  const xs = D.slice(lo, hi+1), ys = y.slice(lo, hi+1);
  const perf  = y[eIdx]/y[sIdx] - 1;           // Start -> aktuelle Mausposition
  const color = perf >= 0 ? GREEN : RED;
  Plotly.restyle(id, {x:[xs], y:[ys], "line.color":color}, [1]);
  Plotly.relayout(id, {shapes:[{type:"line", x0:D[sIdx], x1:D[sIdx],
    y0:0, y1:1, yref:"paper", line:{color:"#888", width:1, dash:"dot"}}]});
}
function readout(id, name, y, sIdx, eIdx){
  const perf = (y[eIdx]/y[sIdx] - 1) * 100;
  const col  = perf >= 0 ? GREEN : RED;
  const sign = perf >= 0 ? "+" : "";
  document.getElementById(id).innerHTML =
    "<b>"+name+"</b> &nbsp; "+D[sIdx]+" → "+D[eIdx]+
    " &nbsp; <span style='color:"+col+";font-weight:700'>"+sign+perf.toFixed(2)+"%</span>";
}
function update(sIdx, eIdx){
  if(sIdx===null || eIdx===null) return;
  paint("chart1", S1, sIdx, eIdx);  paint("chart2", S2, sIdx, eIdx);
  readout("ro1", N1, S1, sIdx, eIdx); readout("ro2", N2, S2, sIdx, eIdx);
}

function initInteractions(){
  ["chart1","chart2"].forEach(function(id){
    gd(id).addEventListener("mousedown", function(e){
      e.preventDefault();
      dragging = true; activeId = id;
      startIdx = idxFromEvent(id, e);
      update(startIdx, startIdx);
    });
  });
  // mousemove/mouseup am ganzen Dokument: funktioniert auch bei gedrueckter
  // Taste und wenn man ueber den Chartrand hinauszieht. capture=true stellt
  // sicher, dass wir das Event vor Plotly bekommen.
  document.addEventListener("mousemove", function(e){
    if(!dragging || !activeId) return;
    update(startIdx, idxFromEvent(activeId, e));
  }, true);
  document.addEventListener("mouseup", function(){ dragging = false; });
}

Promise.all([
  Plotly.newPlot("chart1", [baseTrace(S1, PAYLOAD.c1), hlTrace()], makeLayout(N1), cfg),
  Plotly.newPlot("chart2", [baseTrace(S2, PAYLOAD.c2), hlTrace()], makeLayout(N2), cfg),
]).then(initInteractions);   // erst nach dem Zeichnen Events anhaengen
"""


def baue_widget(preise: pd.DataFrame, t1: str, t2: str, cur1: str, cur2: str) -> str:
    payload = {
        "dates": [d.strftime("%Y-%m-%d") for d in preise.index],
        "s1": [round(float(x), 4) for x in preise[t1]],
        "s2": [round(float(x), 4) for x in preise[t2]],
        "n1": t1, "n2": t2,
        "c1": cur1, "c2": cur2,
    }
    head = """
<div style="background:#fff;border-radius:10px;padding:10px 12px;
            font-family:sans-serif;color:#222;user-select:none">
  <div style="font-size:13px;color:#555;margin-bottom:6px">
    Maustaste auf einem Punkt druecken, halten und nach rechts ziehen.
  </div>
  <div id="ro1" style="font-size:14px;margin:4px 0">""" + t1 + """</div>
  <div id="chart1"></div>
  <div id="ro2" style="font-size:14px;margin:10px 0 4px">""" + t2 + """</div>
  <div id="chart2"></div>
</div>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<script>
var PAYLOAD = """ + json.dumps(payload) + ";\n"
    return head + JS_BODY + "\n</script>"


# ---------------------------------------------------------------------------
# Streamlit-Layout
# ---------------------------------------------------------------------------
st.set_page_config(page_title="Aktien-Vergleich", page_icon="📈", layout="wide")
st.title("📈 Aktien-Vergleich mit Wisch-Messung")

with st.sidebar:
    st.header("Einstellungen")
    t1 = st.text_input("Aktie 1", value="AAPL").upper().strip()
    t2 = st.text_input("Aktie 2", value="MSFT").upper().strip()
    period = st.selectbox("Zeitraum", ["6mo", "1y", "2y", "5y", "max"], index=1)
    interval = st.selectbox("Intervall", ["1d", "1wk", "1mo"], index=0)

if not t1 or not t2:
    st.info("Bitte links zwei Ticker eingeben.")
    st.stop()

d1 = lade_kursdaten(t1, period, interval)
d2 = lade_kursdaten(t2, period, interval)
if d1.empty or d2.empty:
    fehlend = t1 if d1.empty else t2
    st.error(f"Keine Daten fuer '{fehlend}' gefunden. Ticker korrekt?")
    st.stop()

# Beide auf gemeinsame Handelstage bringen -> selber Index = selber Wischpunkt.
preise = pd.concat([d1["Close"], d2["Close"]], axis=1, keys=[t1, t2]).dropna()

# Kennzahlen-Zeile (ganzer Zeitraum).
c1, c2 = st.columns(2)
for col, t in ((c1, t1), (c2, t2)):
    kz = kennzahlen(preise[t])
    col.markdown(f"### {t}")
    a, b = col.columns(2)
    a.metric("Annual. Volatilitaet", f"{kz['vol']:.2%}")
    b.metric("Sharpe (rf=0)", f"{kz['sharpe']:.2f}")

# Das interaktive Wisch-Widget (mit korrekter Notierungs-Waehrung).
cur1, cur2 = hole_waehrung(t1), hole_waehrung(t2)
components.html(baue_widget(preise, t1, t2, cur1, cur2), height=820, scrolling=False)
