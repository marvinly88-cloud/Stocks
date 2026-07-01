"""
stock_analysis.py
-----------------
Zieht Kursdaten fuer einen Ticker via yfinance, berechnet Returns und
Volatilitaet und speichert einen Plot als PNG.

Aufruf:
    python stock_analysis.py AAPL
    python stock_analysis.py SAP.DE --period 2y --interval 1d
"""

import argparse
import sys

import numpy as np
import pandas as pd
import matplotlib

# "Agg"-Backend: zeichnet nur in eine Datei, braucht kein Fenster/Display.
# Wichtig fuer Server oder wenn nur ein PNG gespeichert werden soll.
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import yfinance as yf


# Handelstage pro Jahr - Standardannahme zur Annualisierung der Volatilitaet.
TRADING_DAYS = 252

# Wird benutzt, wenn das Skript ohne Kommandozeilen-Argument laeuft (z.B. beim
# Run-Knopf in Spyder). Hier einfach den gewuenschten Ticker eintragen.
DEFAULT_TICKER = "AAPL"


def _fmt_geld(x) -> str:
    """Formatiert grosse Geldbetraege lesbar (Mio./Mrd./Bio.)."""
    if x is None:
        return "n/a"
    for einheit, schwelle in (("Bio.", 1e12), ("Mrd.", 1e9), ("Mio.", 1e6)):
        if abs(x) >= schwelle:
            return f"{x / schwelle:.2f} {einheit}"
    return f"{x:.0f}"


def _fmt_proz(x) -> str:
    """Formatiert einen Anteil (0.23) als Prozent (23.00%)."""
    return "n/a" if x is None else f"{x * 100:.2f}%"


def _fmt_zahl(x, nk: int = 2) -> str:
    """Formatiert eine Zahl mit fester Nachkommastellen-Zahl."""
    return "n/a" if x is None else f"{x:.{nk}f}"


def lade_kursdaten(ticker: str, period: str, interval: str) -> pd.DataFrame:
    """Laedt OHLCV-Daten von Yahoo Finance herunter."""
    df = yf.download(
        ticker,
        period=period,
        interval=interval,
        auto_adjust=True,   # Kurse um Splits/Dividenden bereinigt
        progress=False,
    )
    if df.empty:
        sys.exit(f"Keine Daten fuer '{ticker}' gefunden. Ticker korrekt?")

    # Bei einem einzelnen Ticker liefert yfinance teils MultiIndex-Spalten.
    # Wir glaetten das, damit "Close" eine einfache Spalte ist.
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    return df


def berechne_kennzahlen(df: pd.DataFrame) -> pd.DataFrame:
    """Berechnet taegliche Returns und rollierende Volatilitaet."""
    # Logarithmische Returns: ln(P_t / P_{t-1}).
    # Vorteil ggü. einfachen Returns: zeitlich additiv und symmetrischer.
    df["log_return"] = np.log(df["Close"] / df["Close"].shift(1))

    # Einfacher prozentualer Return zum Vergleich/Reporting.
    df["pct_return"] = df["Close"].pct_change()

    # Rollierende 21-Tage-Volatilitaet (~1 Handelsmonat), annualisiert.
    # Standardabweichung der Returns * sqrt(Handelstage).
    df["rolling_vol"] = df["log_return"].rolling(window=21).std() * np.sqrt(
        TRADING_DAYS
    )
    return df


def drucke_zusammenfassung(df: pd.DataFrame, ticker: str) -> None:
    """Gibt zentrale Kennzahlen in der Konsole aus."""
    mean_daily = df["log_return"].mean()
    vol_daily = df["log_return"].std()

    ann_return = mean_daily * TRADING_DAYS          # annualisierter Mittelwert
    ann_vol = vol_daily * np.sqrt(TRADING_DAYS)     # annualisierte Volatilitaet
    sharpe = ann_return / ann_vol if ann_vol else np.nan  # ohne risk-free rate

    print(f"\n=== Kennzahlen fuer {ticker} ===")
    print(f"Datenpunkte:              {len(df)}")
    print(f"Zeitraum:                 {df.index[0].date()} bis {df.index[-1].date()}")
    print(f"Annualisierter Return:    {ann_return:6.2%}")
    print(f"Annualisierte Volatilitaet:{ann_vol:6.2%}")
    print(f"Sharpe Ratio (rf=0):      {sharpe:6.2f}")


def operativer_gewinn(ticker_obj) -> float:
    """Liest den operativen Gewinn (Operating Income) aus der GuV - neuestes Jahr."""
    try:
        guv = ticker_obj.income_stmt  # DataFrame: Zeilen=Posten, Spalten=Jahre
        if guv is not None and "Operating Income" in guv.index:
            return float(guv.loc["Operating Income"].iloc[0])  # iloc[0] = jüngstes Jahr
    except Exception:
        pass
    return None


def drucke_fundamentaldaten(ticker_obj, ticker: str) -> None:
    """Gibt Bewertungs-, Profitabilitaets- und Schaetz-Kennzahlen aus."""
    # .info ist ein grosser dict mit Stammdaten und Kennzahlen.
    # .get(key) liefert None statt eines Fehlers, falls ein Feld fehlt.
    info = ticker_obj.info
    g = info.get

    print(f"\n=== Fundamentaldaten {ticker} ===")
    print(f"Unternehmen:              {g('longName') or ticker}")
    print(f"Branche:                  {g('sector')} / {g('industry')}")
    print(f"Marktkapitalisierung:     {_fmt_geld(g('marketCap'))}")

    # --- Bewertung (teils zukunftsbezogen) ---
    print("\n-- Bewertung --")
    print(f"KGV (trailing, Ist):      {_fmt_zahl(g('trailingPE'))}")
    print(f"KGV (forward, Schaetzung):{_fmt_zahl(g('forwardPE'))}")
    print(f"PEG-Ratio (KGV/Wachstum): {_fmt_zahl(g('trailingPegRatio'))}")
    print(f"Kurs-Buchwert (KBV):      {_fmt_zahl(g('priceToBook'))}")
    print(f"Kurs-Umsatz (KUV):        {_fmt_zahl(g('priceToSalesTrailing12Months'))}")

    # --- Profitabilitaet (Ist-Daten) ---
    print("\n-- Profitabilitaet --")
    print(f"Operativer Gewinn:        {_fmt_geld(operativer_gewinn(ticker_obj))}")
    print(f"Operative Marge:          {_fmt_proz(g('operatingMargins'))}")
    print(f"Nettomarge:               {_fmt_proz(g('profitMargins'))}")
    print(f"Eigenkapitalrendite (ROE):{_fmt_proz(g('returnOnEquity'))}")

    # --- Wachstum & Erwartung (zukunftsbezogen) ---
    print("\n-- Wachstum & Erwartung --")
    print(f"Gewinnwachstum (erwartet):{_fmt_proz(g('earningsGrowth'))}")
    print(f"Umsatzwachstum:           {_fmt_proz(g('revenueGrowth'))}")
    # Achtung: neuere yfinance-Versionen liefern dividendYield bereits in Prozent
    # (0.37 = 0,37%), nicht als Anteil -> hier NICHT mit 100 multiplizieren.
    div = g("dividendYield")
    print(f"Dividendenrendite:        {_fmt_zahl(div) + '%' if div is not None else 'n/a'}")

    # --- Analystenmeinung (reine Schaetzung!) ---
    print("\n-- Analystenziele --")
    kurs = g("currentPrice")
    ziel = g("targetMeanPrice")
    print(f"Aktueller Kurs:           {_fmt_zahl(kurs)}")
    print(f"Kursziel (Mittel):        {_fmt_zahl(ziel)}")
    if kurs and ziel:
        potenzial = ziel / kurs - 1
        print(f"Impliziertes Potenzial:   {_fmt_proz(potenzial)}")
    print(f"Empfehlung:               {g('recommendationKey')}")
    print(f"Anzahl Analysten:         {g('numberOfAnalystOpinions')}")


def speichere_plot(df: pd.DataFrame, ticker: str, dateiname: str) -> None:
    """Zeichnet Kursverlauf und rollierende Volatilitaet und speichert als PNG."""
    # Zwei Subplots untereinander, geteilte x-Achse (Datum).
    fig, (ax_price, ax_vol) = plt.subplots(
        2, 1, figsize=(12, 8), sharex=True, gridspec_kw={"height_ratios": [2, 1]}
    )

    # Oben: Schlusskurs.
    ax_price.plot(df.index, df["Close"], color="steelblue", linewidth=1.2)
    ax_price.set_title(f"{ticker} - Kurs & rollierende Volatilitaet")
    ax_price.set_ylabel("Kurs (bereinigt)")
    ax_price.grid(True, alpha=0.3)

    # Unten: annualisierte 21-Tage-Volatilitaet.
    ax_vol.plot(df.index, df["rolling_vol"], color="indianred", linewidth=1.2)
    ax_vol.set_ylabel("Vol. (annualisiert)")
    ax_vol.set_xlabel("Datum")
    ax_vol.grid(True, alpha=0.3)

    fig.tight_layout()
    fig.savefig(dateiname, dpi=150)
    plt.close(fig)  # Speicher freigeben
    print(f"\nPlot gespeichert: {dateiname}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Kursanalyse mit yfinance")
    # "nargs='?'" + default macht den Ticker optional: ohne Argument (z.B. beim
    # Run-Knopf in Spyder) wird DEFAULT_TICKER benutzt; in der Kommandozeile
    # kann weiterhin ein Ticker uebergeben werden.
    parser.add_argument(
        "ticker", nargs="?", default=DEFAULT_TICKER,
        help="Ticker-Symbol, z.B. AAPL oder SAP.DE",
    )
    parser.add_argument("--period", default="1y", help="z.B. 6mo, 1y, 5y, max")
    parser.add_argument("--interval", default="1d", help="z.B. 1d, 1wk, 1mo")
    parser.add_argument("--out", default=None, help="Dateiname fuer den Plot")
    # parse_known_args ignoriert Extra-Argumente, die IDEs manchmal anhaengen.
    args, _ = parser.parse_known_args()

    out = args.out or f"{args.ticker}_analyse.png"

    df = lade_kursdaten(args.ticker, args.period, args.interval)
    df = berechne_kennzahlen(df)
    drucke_zusammenfassung(df, args.ticker)

    # Fundamentaldaten ueber ein Ticker-Objekt (eigener Yahoo-Endpunkt).
    ticker_obj = yf.Ticker(args.ticker)
    drucke_fundamentaldaten(ticker_obj, args.ticker)

    speichere_plot(df, args.ticker, out)


if __name__ == "__main__":
    main()
