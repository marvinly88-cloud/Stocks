# Aktien-Tools

Kleine Sammlung von Finanz-Tools auf Basis von [yfinance](https://github.com/ranaroussi/yfinance) und [Streamlit](https://streamlit.io/).

## Apps

| Datei | Beschreibung |
|-------|--------------|
| `dashboard.py` | Aktien-Vergleich mit Wisch-Messung (zwei Kurse, Performance ab Klickpunkt) |
| `screener.py` | Aktien-Screener mit Kennzahlen-Filtern und Bewertungs-Score |
| `dividenden_rechner.py` | Dividenden-Rechner: erwartete Ausschuettung pro Monat |
| `stock_analysis.py` | Kommandozeilen-Skript: Kennzahlen + Plot als PNG |

## Lokal starten

```bash
pip install -r requirements.txt
streamlit run screener.py
```

## Online (Streamlit Community Cloud)

Jede App laesst sich unter [share.streamlit.io](https://share.streamlit.io) deployen
(je App die passende `.py` als "Main file" waehlen).

> Hinweis: Alle Tools holen Live-Daten von Yahoo Finance und benoetigen eine
> Internetverbindung. Keine Anlageberatung.
