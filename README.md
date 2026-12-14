# 📈 Investment Tracker

An interactive **Streamlit** dashboard for tracking a multi-country share portfolio in US dollars. It shows portfolio value against money invested, gains by country and by company, yearly money-weighted returns (XIRR), and whether switching from one company to another paid off.

It ships with a **hypothetical sample portfolio built on real market prices**: 15 years of regular contributions into 50 large companies across the USA, Canada, the UK, India and Australia. You can also upload your own transactions.

> Dividends, fees and taxes are not included. This is an analysis tool, not financial advice.

---

## Contents

- [Features](#features)
- [Project structure](#project-structure)
- [Quick start](#quick-start)
- [Using your own data](#using-your-own-data)
- [The sample portfolio](#the-sample-portfolio)
- [How the numbers are calculated](#how-the-numbers-are-calculated)
- [Refreshing the data](#refreshing-the-data)
- [Data validation](#data-validation)
- [Limitations](#limitations)

---

## Features

The dashboard has five tabs, plus a **country filter** at the top that applies to all of them.

| Tab | What it shows |
|---|---|
| **Overview** | KPI cards (current value, money invested, total gain, yearly return, realised gain); portfolio value vs money invested over time; stacked value by country; invested vs current value per country; "value of each $1 invested" per country; gain or loss each calendar year; country summary table |
| **By country** | The same KPIs for one country, its value trend, current holdings ranked by value, yearly gain or loss, and a table of every company, including those already sold |
| **Companies** | Top and bottom companies by total gain, a value-over-time chart for any company, and a full table of positions |
| **Switches** | Each "sell X to buy Y" switch, comparing what the new holding is worth now with what the old one would be worth if it had been kept |
| **Transactions** | All transactions for the selected countries, with a CSV download |

Other details:
- **Light and dark themes**: the colours follow Streamlit's theme, and each country keeps the same colour throughout the app.
- **Your own data**: upload a transactions CSV (and optionally a prices CSV) from the sidebar, which also offers an example file to download.
- **Warnings for suspicious data**: the app flags companies with no market prices and trades whose price is far from the market price (often an unadjusted stock split).

---

## Project structure

```
GenAI_Week_1/
├── app.py               # Streamlit dashboard
├── generate_data.py     # Rebuilds the two CSV files from Yahoo Finance
├── requirements.txt     # Python dependencies
├── transactions.csv     # Sample portfolio transactions (4,520 rows)
└── prices.csv           # Month-end prices in USD (10,819 rows, 60 tickers)
```

---

## Quick start

Requires **Python 3.10+**.

```bash
git clone https://github.com/rohitash30/GenAI_Week_1.git
cd GenAI_Week_1

python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate

pip install -r requirements.txt
streamlit run app.py
```

The app opens at `http://localhost:8501`.

`transactions.csv` and `prices.csv` must be in the same folder as `app.py`. If they are missing, the app tells you to run `python generate_data.py`.

### Dependencies

| Package | Used for |
|---|---|
| `streamlit >= 1.51` | Web app and widgets (uses `st.context.theme`) |
| `pandas >= 2.2` | Data handling and calculations |
| `plotly >= 6.0` | Charts |
| `yfinance` | Only needed by `generate_data.py` to download prices |

---

## Using your own data

Open the sidebar and upload your files.

### Transactions file (required)

| Column | Required | Example | Notes |
|---|---|---|---|
| `date` | ✅ | `2024-03-15` | Format `YYYY-MM-DD`; no future dates |
| `type` | ✅ | `BUY` / `SELL` | Not case-sensitive |
| `country` | ✅ | `Australia` | Each ticker must belong to one country only |
| `company` | ✅ | `BHP` | Display name |
| `ticker` | ✅ | `BHP.AX` | Yahoo Finance format (`AAPL`, `RY.TO`, `HSBA.L`, `TCS.NS`, `BHP.AX`) |
| `shares` | ✅ | `12.5` | Must be above 0; use the count **after** any stock splits |
| `amount_usd` | ✅* | `540.25` | Must be above 0. *Can be left out if `price_usd` is given; it is then calculated as `shares × price_usd` |
| `reason` | Optional | `Switch` | Put `Switch` on **both** the SELL and the BUY when you sell one company to buy another |

Column names are tidied automatically: spaces are trimmed, letters lower-cased, and spaces turned into underscores, so `Amount USD` works too.

**How `reason` is treated:**
- `BUY` with no reason → **Contribution** (new money added)
- `SELL` with no reason → **Withdrawal** (money taken out)
- `Switch` → money moved inside the portfolio, so it does not count as money added or taken out

### Prices file (optional)

Only needed for companies that are not in the sample data.

| Column | Example |
|---|---|
| `date` | `2024-03-31` |
| `ticker` | `BHP.AX` |
| `price_usd` | `29.85` |

Your prices are merged with the sample prices, and yours take priority. For any ticker with no market price at all, the app uses the price of your own trades and shows a warning.

### Countries and colours

The five sample countries have fixed colours. One extra country gets the sixth colour, and any further countries are shown in grey.

---

## The sample portfolio

Built by `generate_data.py`. The portfolio is **hypothetical**, but the prices and exchange rates are **real** (Yahoo Finance).

| Setting | Value |
|---|---|
| Start date | 15 Dec 2011 |
| Contribution | US$2,000 every 2 months, split equally across all 50 holdings (US$40 each) |
| Period | Up to 15 years (90 contributions); the latest is 15 Oct 2026 |
| Countries | USA, Canada, UK, India, Australia, with 10 large companies each, roughly as they stood in 2011 |
| Transactions | 4,520 (4,500 contribution buys, 10 switch sells, 10 switch buys) |
| Prices | Month-end USD prices for 60 tickers, Dec 2011 to Dec 2026 |

### Starting holdings

| Country | Companies |
|---|---|
| **USA** | Apple, Exxon Mobil, Microsoft, IBM, Chevron, General Electric, Alphabet, Walmart, Johnson & Johnson, JPMorgan Chase |
| **Canada** | Royal Bank of Canada, TD Bank, Scotiabank, Suncor Energy, Canadian Natural, Bank of Montreal, CN Rail, Barrick, Enbridge, TC Energy |
| **UK** | HSBC, BP, Shell, Vodafone, GSK, Rio Tinto, AstraZeneca, British American Tobacco, Diageo, Unilever |
| **India** | Reliance Industries, TCS, ONGC, Infosys, ITC, State Bank of India, HDFC Bank, ICICI Bank, NTPC, Bharti Airtel |
| **Australia** | BHP, Commonwealth Bank, Westpac, ANZ, NAB, Woolworths Group, Telstra, Wesfarmers, Fortescue, CSL |

### Switches

At each switch, the whole holding is sold and the proceeds buy the new company on the same day. From then on, contributions go to the new company.

| Month | Country | Sold | Bought |
|---|---|---|---|
| 2016-02 | USA | General Electric | Amazon |
| 2016-08 | Australia | Telstra | Macquarie Group |
| 2017-06 | Canada | Barrick | Shopify |
| 2017-10 | India | ONGC | Bajaj Finance |
| 2018-08 | UK | Vodafone | RELX |
| 2019-02 | USA | IBM | NVIDIA |
| 2019-12 | India | NTPC | Larsen & Toubro |
| 2020-06 | Canada | TC Energy | BCE |
| 2020-10 | UK | BP | London Stock Exchange Group |
| 2021-02 | Australia | ANZ | Goodman Group |

---

## How the numbers are calculated

| Measure | Method |
|---|---|
| **Money invested** | Contributions minus withdrawals. Switches count as zero because the money stays in the portfolio. |
| **Current value** | Shares held × latest price |
| **Cost and realised gain** | **Average-cost method.** A sale removes a share of the cost equal to the share of the holding sold; realised gain is the sale amount minus that cost. |
| **Unrealised gain** | Current value − remaining cost |
| **Total gain** | Unrealised gain + realised gain (= value − money invested at portfolio level) |
| **Return %** (company) | (Value + sales − purchases) ÷ purchases |
| **Total gain %** (KPI) | Total gain ÷ total money paid in |
| **Yearly return** | **Money-weighted return (XIRR)**, solved by bisection between −99% and +1,000% a year. It accounts for each contribution being invested for a different length of time, and is shown as "n/a" if the history is under 6 months. |
| **Value of each $1 invested** | 1 + (value − invested) ÷ total paid in |
| **Gain or loss each year** | Change in (value − invested) from one year-end to the next, so new money added that year is excluded |
| **Switch result** | Shares bought × today's price, compared with shares sold × today's price |

All values are in **US dollars**. For uploaded data, months before the first market price are filled with month-end points so the charts start at your first trade.

---

## Refreshing the data

To update prices to the latest date, or change the portfolio:

```bash
pip install yfinance
python generate_data.py
```

You can edit these settings at the top of `generate_data.py`:

| Setting | Meaning |
|---|---|
| `AMOUNT_USD` | Total per contribution, split equally over every holding |
| `START` | First contribution date |
| `EVERY_MONTHS` | Months between contributions |
| `YEARS` | How many years to simulate |
| `STARTING` | Companies per country (Yahoo Finance tickers) |
| `SWITCHES` | `(year-month, country, sell ticker, buy ticker, new company name)`; the month must be a contribution month |

What the script does:
1. Downloads daily closing prices for every ticker, plus the CAD, GBP, INR and AUD exchange rates to USD.
2. Converts London prices from pence to pounds, then converts everything to USD.
3. For each contribution date, uses the first trading day on or after it when every needed stock traded, and stops with an error if there is none within 10 days.
4. Applies the switches, then the regular buys.
5. Writes `transactions.csv`, which also records currency, local price and exchange rate, and `prices.csv` (month-end USD prices, with the final row being the latest trading day).

The app reloads the CSV files automatically when they change.

---

## Data validation

Uploaded transactions are checked before use. If a check fails, you get a clear error with the line number:

- File can't be read as a CSV, is empty, or is missing required columns
- Dates not in `YYYY-MM-DD` format, or dated in the future
- `shares`, `amount_usd` or `price_usd` blank, not a number, or not above 0
- Blank `type`, `country`, `company` or `ticker`
- `type` not `BUY` or `SELL`
- The same ticker listed under two countries
- More shares sold than were owned at that point in time

You will see a **warning**, but the app still runs, if:
- A ticker has no market price, so it is valued at your last traded price
- A traded price is more than 1.8× or less than 0.55× the market price, which usually means an unadjusted stock split or an amount not in USD

---

## Limitations

- Dividends, fees, taxes and franking credits are not included.
- Everything is in USD, so returns include currency movements.
- The built-in prices are month-end, so charts are monthly, not daily.
- In the Switches tab, each SELL is paired with a BUY on the same day, in the same country, in file order.
- Sample prices come from Yahoo Finance and may contain occasional gaps or adjustments.

---

## Disclaimer

The sample portfolio is hypothetical and is for learning and demonstration only. Nothing in this project is financial advice.
