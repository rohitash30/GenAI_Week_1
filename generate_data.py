"""Build transactions.csv and prices.csv from real historical prices (Yahoo Finance).

Only needed to rebuild or update the data:
    pip install yfinance
    python generate_data.py

The portfolio is hypothetical; the prices and exchange rates are real.
Edit the settings below to change the amount, companies or switches.
"""
from pathlib import Path

import pandas as pd
import yfinance as yf

HERE = Path(__file__).parent

AMOUNT_USD = 2000  # total per contribution, split equally over every holding
START = "2011-12-15"
EVERY_MONTHS = 2
YEARS = 15

# 10 large companies per country, roughly as they stood in 2011.
STARTING = {
    "USA": {"AAPL": "Apple", "XOM": "Exxon Mobil", "MSFT": "Microsoft", "IBM": "IBM",
            "CVX": "Chevron", "GE": "General Electric", "GOOGL": "Alphabet",
            "WMT": "Walmart", "JNJ": "Johnson & Johnson", "JPM": "JPMorgan Chase"},
    "Canada": {"RY.TO": "Royal Bank of Canada", "TD.TO": "TD Bank", "BNS.TO": "Scotiabank",
               "SU.TO": "Suncor Energy", "CNQ.TO": "Canadian Natural", "BMO.TO": "Bank of Montreal",
               "CNR.TO": "CN Rail", "ABX.TO": "Barrick", "ENB.TO": "Enbridge", "TRP.TO": "TC Energy"},
    "UK": {"HSBA.L": "HSBC", "BP.L": "BP", "SHEL.L": "Shell", "VOD.L": "Vodafone", "GSK.L": "GSK",
           "RIO.L": "Rio Tinto", "AZN.L": "AstraZeneca", "BATS.L": "British American Tobacco",
           "DGE.L": "Diageo", "ULVR.L": "Unilever"},
    "India": {"RELIANCE.NS": "Reliance Industries", "TCS.NS": "TCS", "ONGC.NS": "ONGC",
              "INFY.NS": "Infosys", "ITC.NS": "ITC", "SBIN.NS": "State Bank of India",
              "HDFCBANK.NS": "HDFC Bank", "ICICIBANK.NS": "ICICI Bank", "NTPC.NS": "NTPC",
              "BHARTIARTL.NS": "Bharti Airtel"},
    "Australia": {"BHP.AX": "BHP", "CBA.AX": "Commonwealth Bank", "WBC.AX": "Westpac", "ANZ.AX": "ANZ",
                  "NAB.AX": "NAB", "WOW.AX": "Woolworths Group", "TLS.AX": "Telstra",
                  "WES.AX": "Wesfarmers", "FMG.AX": "Fortescue", "CSL.AX": "CSL"},
}

# (year-month of a contribution, country, sell, buy, name of the new company)
SWITCHES = [
    ("2016-02", "USA", "GE", "AMZN", "Amazon"),
    ("2016-08", "Australia", "TLS.AX", "MQG.AX", "Macquarie Group"),
    ("2017-06", "Canada", "ABX.TO", "SHOP.TO", "Shopify"),
    ("2017-10", "India", "ONGC.NS", "BAJFINANCE.NS", "Bajaj Finance"),
    ("2018-08", "UK", "VOD.L", "REL.L", "RELX"),
    ("2019-02", "USA", "IBM", "NVDA", "NVIDIA"),
    ("2019-12", "India", "NTPC.NS", "LT.NS", "Larsen & Toubro"),
    ("2020-06", "Canada", "TRP.TO", "BCE.TO", "BCE"),
    ("2020-10", "UK", "BP.L", "LSEG.L", "London Stock Exchange Group"),
    ("2021-02", "Australia", "ANZ.AX", "GMG.AX", "Goodman Group"),
]

CURRENCY = {"USA": "USD", "Canada": "CAD", "UK": "GBP", "India": "INR", "Australia": "AUD"}


def main():
    names = {t: n for c in STARTING.values() for t, n in c.items()}
    country_of = {t: c for c, ts in STARTING.items() for t in ts}
    for _, country, _, new, name in SWITCHES:
        names[new], country_of[new] = name, country
    fx_tickers = [f"{c}USD=X" for c in CURRENCY.values() if c != "USD"]

    raw = yf.download(list(names) + fx_tickers, start="2011-12-01",
                      auto_adjust=False, progress=False)["Close"]
    missing = [t for t in list(names) + fx_tickers if t not in raw or raw[t].dropna().empty]
    if missing:
        raise SystemExit(f"No price data for: {missing}. Try again later or fix the ticker.")

    fx = raw[fx_tickers].ffill().bfill()
    fx.columns = [c[:3] for c in fx.columns]
    fx["USD"] = 1.0
    local = raw[list(names)].copy()
    uk = [t for t in names if country_of[t] == "UK"]
    local[uk] = local[uk] / 100  # London prices are quoted in pence

    last_day = raw.index.max()
    start = pd.Timestamp(START)
    planned = [start + pd.DateOffset(months=m) for m in range(0, YEARS * 12, EVERY_MONTHS)]
    planned = [d for d in planned if d <= last_day]
    per_holding = AMOUNT_USD / sum(len(v) for v in STARTING.values())

    switches = {}
    for month, country, old, new, _ in SWITCHES:
        switches.setdefault((month, country), []).append((old, new))
    applied = 0

    rows, shares_held = [], {}

    def record(day, kind, reason, ticker, shares):
        cur = CURRENCY[country_of[ticker]]
        price, rate = local.at[day, ticker], fx.at[day, cur]
        sign = 1 if kind == "BUY" else -1
        shares_held[ticker] = shares_held.get(ticker, 0) + sign * shares
        rows.append({
            "date": day.date(), "type": kind, "reason": reason, "country": country_of[ticker],
            "company": names[ticker], "ticker": ticker, "shares": round(shares, 8),
            "currency": cur, "price_local": round(price, 6), "fx_to_usd": round(rate, 8),
            "price_usd": round(price * rate, 8), "amount_usd": round(shares * price * rate, 4),
        })

    def price_usd(day, ticker):
        return local.at[day, ticker] * fx.at[day, CURRENCY[country_of[ticker]]]

    for country, start_list in STARTING.items():
        holdings = list(start_list)
        for planned_day in planned:
            swaps = switches.get((planned_day.strftime("%Y-%m"), country), [])
            needed = list(dict.fromkeys(holdings + [new for _, new in swaps]))
            # first day on/after the planned date when every needed stock traded
            traded = local.loc[planned_day:, needed].dropna()
            if traded.empty or (traded.index[0] - planned_day).days > 10:
                raise SystemExit(f"No prices near {planned_day.date()} for {country}: {needed}")
            day = traded.index[0]
            for old, new in swaps:
                proceeds = shares_held[old] * price_usd(day, old)
                record(day, "SELL", "Switch", old, shares_held[old])
                record(day, "BUY", "Switch", new, proceeds / price_usd(day, new))
                holdings[holdings.index(old)] = new
                applied += 1
            for t in holdings:
                record(day, "BUY", "Contribution", t, per_holding / price_usd(day, t))

    if applied != len(SWITCHES):
        raise SystemExit("A switch month does not match a contribution month; check SWITCHES.")

    tx = pd.DataFrame(rows).sort_values(["date", "country"], kind="stable")
    tx.to_csv(HERE / "transactions.csv", index=False)

    # month-end prices in USD; the final row is the latest available day
    filled = local.ffill()
    usd = pd.DataFrame({t: filled[t] * fx[CURRENCY[country_of[t]]] for t in names})
    monthly = usd.groupby(usd.index.to_period("M")).tail(1)
    long = monthly.rename_axis("date").reset_index().melt("date", var_name="ticker", value_name="price_usd")
    long = long.dropna().round({"price_usd": 8})
    long.to_csv(HERE / "prices.csv", index=False, date_format="%Y-%m-%d")

    print(f"transactions.csv: {len(tx)} rows, {tx.date.min()} to {tx.date.max()}")
    print(f"prices.csv: {len(long)} rows, latest {last_day.date()}")


if __name__ == "__main__":
    main()
