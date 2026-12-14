"""Investment tracker. Run with:  streamlit run app.py"""
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

HERE = Path(__file__).parent
SAMPLE_COUNTRIES = ["USA", "Canada", "UK", "India", "Australia"]

st.set_page_config(page_title="Investment Tracker", page_icon="📈", layout="wide")

# ---------- colours (each country keeps its colour everywhere) ----------
DARK = st.context.theme.type == "dark"
if DARK:
    HUES = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23"]
    VALUE, INVESTED, LOSS = "#9887ef", "#9c9c9c", "#eb6263"
    INK, INK2, GRID, AXIS, SURFACE = "#efefef", "#9c9c9c", "#303030", "#474747", "#0e1117"
else:
    HUES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]
    VALUE, INVESTED, LOSS = "#6a4ce2", "#8a8a8a", "#ec4647"
    INK, INK2, GRID, AXIS, SURFACE = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#ffffff"


# ---------- data ----------
@st.cache_data
def load(_stamp):
    tx = pd.read_csv(HERE / "transactions.csv", parse_dates=["date"])
    prices = pd.read_csv(HERE / "prices.csv", parse_dates=["date"])
    return tx, prices.pivot(index="date", columns="ticker", values="price_usd").ffill()


def read_upload(file, required):
    """Read an uploaded CSV, tidy the headers and check the required columns are there."""
    try:
        df = pd.read_csv(file)
    except Exception as e:
        raise ValueError(f"This file could not be read as a CSV ({e}).")
    df.columns = df.columns.astype(str).str.strip().str.lower().str.replace(" ", "_")
    if "amount_usd" in required and "amount_usd" not in df and {"price_usd", "shares"} <= set(df):
        df["amount_usd"] = pd.to_numeric(df["shares"], errors="coerce") * pd.to_numeric(df["price_usd"], errors="coerce")
    missing = [c for c in required if c not in df]
    if missing:
        raise ValueError(f"Missing column(s): {', '.join(missing)}.")
    if df.empty:
        raise ValueError("The file has no rows.")
    df["date"] = pd.to_datetime(df["date"], errors="coerce", format="%Y-%m-%d")
    for c in {"shares", "amount_usd", "price_usd"} & set(required):
        df[c] = pd.to_numeric(df[c], errors="coerce")
        df.loc[~df[c].between(0, float("inf"), inclusive="neither"), c] = float("nan")
    for c in {"type", "country", "company", "ticker"} & set(required):
        df[c] = df[c].astype("string").str.strip().replace("", pd.NA)
    for c in required:
        bad = df.index[df[c].isna()]
        if len(bad):
            hint = {"date": "use dates like 2024-03-15", "shares": "must be a number above 0",
                    "amount_usd": "must be a number above 0", "price_usd": "must be a number above 0"}
            raise ValueError(f"Problem in column '{c}' on line {bad[0] + 2}: {hint.get(c, 'it is blank')}. "
                             f"{len(bad)} line(s) affected.")
    df["ticker"] = df["ticker"].str.upper().astype(object)
    return df


def read_transactions(file):
    df = read_upload(file, ["date", "type", "country", "company", "ticker", "shares", "amount_usd"])
    df["type"] = df["type"].str.upper().astype(object)
    df["country"], df["company"] = df["country"].astype(object), df["company"].astype(object)
    bad = df.index[~df["type"].isin(["BUY", "SELL"])]
    if len(bad):
        raise ValueError(f"Line {bad[0] + 2}: type must be BUY or SELL.")
    if (df["date"] > pd.Timestamp.today()).any():
        raise ValueError("Some transactions are dated in the future.")
    if (df.groupby("ticker")["country"].nunique() > 1).any():
        raise ValueError("The same ticker is listed under more than one country.")
    # "Switch" = money moved between companies. Anything else is money added or taken out.
    reason = df["reason"].astype("string").str.strip().str.lower() if "reason" in df else pd.Series("", df.index)
    df["reason"] = df["type"].map({"BUY": "Contribution", "SELL": "Withdrawal"})
    df.loc[(reason == "switch").fillna(False).astype(bool), "reason"] = "Switch"
    df = df.sort_values(["date", "type"], kind="stable").reset_index(drop=True)
    net = df["shares"].where(df["type"] == "BUY", -df["shares"]).groupby(df["ticker"]).cumsum()
    over = df[net < -1e-6]
    if len(over):
        x = over.iloc[0]
        raise ValueError(f"{x['company']} on {x['date']:%Y-%m-%d}: more shares sold than were owned.")
    return df


def complete_prices(tx, prices):
    """Cover every ticker and date in tx, using the traded price where no market price exists."""
    traded = tx.groupby(["date", "ticker"])[["amount_usd", "shares"]].sum()
    traded = (traded["amount_usd"] / traded["shares"]).unstack()
    market = prices.reindex(columns=traded.columns)
    first, last = tx["date"].min(), max(tx["date"].max(), prices.index[-1])
    months = pd.date_range(first, prices.index[0], freq="ME")
    index = prices.index.union(months[months < prices.index[0]]).union([last])
    index = index[index >= first]
    every_day = index.union(traded.index)
    market = market.reindex(every_day.union(prices.index)).ffill().reindex(every_day)
    # A big gap between paid and market price usually means shares were not adjusted for a split.
    ratio = traded / market.reindex(traded.index)
    odd = [c for c in ratio if ((ratio[c] > 1.8) | (ratio[c] < 0.55)).any()]
    unpriced = [c for c in market if market[c].isna().all()]
    return market.combine_first(traded.reindex(every_day).ffill()).reindex(index), unpriced, odd


def cash_flow(tx):
    """Money added (+) or taken out (-). Switches move money inside the portfolio, so they are 0."""
    sign = tx["reason"].map({"Contribution": 1}).fillna(0) - ((tx["type"] == "SELL") & (tx["reason"] != "Switch"))
    return tx["amount_usd"] * sign


@st.cache_data
def analyse(tx, prices):
    """Return positions, then monthly tables: value by ticker, net invested and total paid in by country."""
    tx = tx.sort_values("date", kind="stable")
    positions = []
    for ticker, g in tx.groupby("ticker", sort=False):
        shares = cost = realised = bought = sold = 0.0
        for kind, n, amount in zip(g["type"], g["shares"], g["amount_usd"]):
            if kind == "BUY":
                shares, cost, bought = shares + n, cost + amount, bought + amount
            else:  # average-cost method
                part = cost * min(n / shares, 1)
                realised += amount - part
                shares, cost, sold = shares - n, cost - part, sold + amount
        if shares < 1e-6:
            shares = cost = 0.0
        value = shares * prices[ticker].iloc[-1]
        positions.append({
            "Country": g["country"].iloc[0], "Company": g["company"].iloc[0], "Ticker": ticker,
            "Status": "Held" if shares else "Sold", "Shares": shares, "Cost": cost, "Value": value,
            "Unrealised gain": value - cost, "Realised gain": realised,
            "Total gain": value - cost + realised, "Return %": (value + sold - bought) / bought * 100,
            "First bought": g["date"].min(), "Last trade": g["date"].max(),
        })

    signed = tx.assign(net=tx["shares"].where(tx["type"] == "BUY", -tx["shares"]))
    held = signed.pivot_table(index="date", columns="ticker", values="net", aggfunc="sum").fillna(0).cumsum()
    held = held.reindex(held.index.union(prices.index)).ffill().reindex(prices.index).fillna(0)
    value = (held * prices[held.columns]).fillna(0)

    def running_total(amount):
        table = amount.groupby([tx["date"], tx["country"]]).sum().unstack(fill_value=0).cumsum()
        return table.reindex(table.index.union(prices.index)).ffill().reindex(prices.index).fillna(0)

    flow = cash_flow(tx)
    invested, paid_in = running_total(flow), running_total(flow.clip(lower=0))
    return pd.DataFrame(positions), value, invested, paid_in


def annual_return(tx, end_value, end_date):
    """Money-weighted yearly return (XIRR): accounts for when each contribution was made."""
    cash = cash_flow(tx).groupby(tx["date"]).sum()
    years = (end_date - cash.index).days / 365.25
    if years.max() < 0.5:
        return float("nan")  # too short for a yearly figure to mean anything
    low, high = -0.99, 10.0
    for _ in range(100):
        mid = (low + high) / 2
        if (cash.to_numpy() * (1 + mid) ** years.to_numpy()).sum() > end_value:
            high = mid
        else:
            low = mid
    return mid * 100


def usd(v):
    return f"-${-v:,.0f}" if v < 0 else f"${v:,.0f}"


# ---------- chart helpers ----------
def show(fig, key, height=380, money="y", hover="x unified", legend=True):
    fig.update_layout(
        height=height, hovermode=hover, showlegend=legend, barcornerradius=4,
        margin=dict(l=8, r=24, t=36 if legend else 12, b=8),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family='system-ui, "Segoe UI", sans-serif', color=INK2, size=13),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, traceorder="normal"),
        hoverlabel=dict(bgcolor=SURFACE, font_color=INK, bordercolor=AXIS),
    )
    fig.update_xaxes(showgrid=money == "x", gridcolor=GRID, linecolor=AXIS, zeroline=False, automargin=True)
    fig.update_yaxes(showgrid=money == "y", gridcolor=GRID, linecolor=AXIS, zeroline=False, automargin=True)
    if money == "y":
        fig.update_yaxes(zeroline=True, zerolinecolor=AXIS)
    else:
        fig.update_xaxes(zeroline=True, zerolinecolor=AXIS)
    st.plotly_chart(fig, key=key, width="stretch", theme=None, config={"displayModeBar": False})


def line(x, y, name, color, **kw):
    return go.Scatter(x=x, y=y, name=name, mode="lines", line=dict(color=color, width=2), **kw)


def value_vs_invested(value, invested, color, key):
    fig = go.Figure([
        line(value.index, value, "Portfolio value", color, hovertemplate="$%{y:,.0f}"),
        line(invested.index, invested, "Money invested", INVESTED, hovertemplate="$%{y:,.0f}"),
    ])
    fig.update_yaxes(tickformat="$~s", rangemode="tozero")
    show(fig, key)


def yearly_gain(value, invested, key):
    """Gain per calendar year, excluding the new money added that year."""
    profit = value - invested
    by_year = profit.groupby(profit.index.year).last()
    gain = by_year.diff().fillna(by_year)
    fig = go.Figure(go.Bar(
        x=gain.index.astype(str), y=gain, marker_color=[VALUE if g >= 0 else LOSS for g in gain],
        hovertemplate="%{x}: %{y:$,.0f}<extra></extra>"))
    fig.update_yaxes(tickformat="$~s")
    fig.update_xaxes(type="category")
    fig.update_layout(bargap=0.35)
    show(fig, key, height=320, hover="closest", legend=False)


def ranked_bars(df, column, key, colors):
    if df.empty:
        st.info("Nothing to show: no companies are currently held.")
        return
    df = df.sort_values(column)
    fig = go.Figure(go.Bar(
        x=df[column], y=df["Company"], orientation="h", marker_color=colors(df),
        customdata=df[["Country", "Return %", "Status"]],
        text=[usd(v) for v in df[column]],
        textposition="outside", textfont_color=INK2, cliponaxis=False,
        hovertemplate="<b>%{y}</b> (%{customdata[0]}, %{customdata[2]})<br>"
                      + column + ": %{x:$,.0f}<br>Return: %{customdata[1]:,.0f}%<extra></extra>"))
    low, high = min(df[column].min(), 0), max(df[column].max(), 0)
    pad = (high - low or 1) * 0.16
    fig.update_xaxes(tickformat="$~s", range=[low - pad if low < 0 else 0, high + pad])
    fig.update_layout(bargap=0.35)
    show(fig, key, height=70 + 30 * len(df), money="x", hover="closest", legend=False)


def kpis(tx, pos, end_date):
    value, invested = pos["Value"].sum(), cash_flow(tx).sum()
    gain, paid_in = value - invested, cash_flow(tx).clip(lower=0).sum()
    yearly = annual_return(tx, value, end_date)
    cols = st.columns(5)
    cols[0].metric("Current value", usd(value))
    cols[1].metric("Money invested", usd(invested), help="Money added minus money taken out.")
    cols[2].metric("Total gain", usd(gain), f"{gain / paid_in * 100:,.1f}%" if paid_in else None)
    cols[3].metric("Yearly return", "n/a" if pd.isna(yearly) else f"{yearly:.1f}%",
                   help="Money-weighted (XIRR): allows for each contribution being invested for a different time.")
    cols[4].metric("Gain already realised", usd(pos["Realised gain"].sum()),
                   help="Profit locked in when companies were sold. It is already part of the total gain.")


MONEY = st.column_config.NumberColumn(format="dollar")
TABLE_FORMAT = {
    **{c: MONEY for c in ["Cost", "Value", "Unrealised gain", "Realised gain", "Total gain", "Invested", "Gain"]},
    "Return %": st.column_config.NumberColumn(format="%.1f%%"),
    "Yearly return %": st.column_config.NumberColumn(format="%.1f%%"),
    "Shares": st.column_config.NumberColumn(format="%.4f"),
    "First bought": st.column_config.DateColumn(), "Last trade": st.column_config.DateColumn(),
}


def table(df, **kw):
    st.dataframe(df, hide_index=True, width="stretch", column_config=TABLE_FORMAT, **kw)


# ---------- page ----------
files = [HERE / "transactions.csv", HERE / "prices.csv"]
if not all(f.exists() for f in files):
    st.error("transactions.csv and prices.csv must be in the same folder as app.py. "
             "Run `python generate_data.py` to create them.")
    st.stop()

sample_tx, sample_prices = load(tuple(f.stat().st_mtime for f in files))
all_tx, prices, uploaded = sample_tx, sample_prices, False

with st.sidebar:
    st.header("Your data")
    tx_file = st.file_uploader("Upload transactions (CSV)", type="csv")
    price_file = st.file_uploader("Upload prices (CSV, optional)", type="csv",
                                  help="Columns: date, ticker, price_usd. Only needed for companies "
                                       "that are not in the sample data.")
    with st.expander("What should the file look like?"):
        st.markdown("""
**Required columns:** `date` (like 2024-03-15), `type` (BUY or SELL), `country`, `company`,
`ticker`, `shares`, `amount_usd`.

**Optional:** `reason`. Write `Switch` on both the SELL and the BUY when you sell one company
to buy another. Any other SELL counts as money taken out.

**Tickers** follow Yahoo Finance: `AAPL`, `RY.TO`, `HSBA.L`, `TCS.NS`, `BHP.AX`.

**Stock splits:** enter shares as they count today, after any splits.
""")
    template = sample_tx[["date", "type", "reason", "country", "company", "ticker", "shares", "amount_usd"]]
    st.download_button("Download example file", template.to_csv(index=False), "example_transactions.csv", "text/csv")

try:
    if price_file:
        own = read_upload(price_file, ["date", "ticker", "price_usd"])
        own = own.pivot_table(index="date", columns="ticker", values="price_usd", aggfunc="last")
        prices = own.combine_first(sample_prices).sort_index().ffill()
    if tx_file:
        all_tx, uploaded = read_transactions(tx_file), True
except ValueError as e:
    st.error(f"Your file could not be used. {e}")
    st.stop()

if uploaded:
    prices, unpriced, odd = complete_prices(all_tx, prices)
    names = all_tx.drop_duplicates("ticker").set_index("ticker")["company"]
    if unpriced:
        st.warning("No market prices for: " + ", ".join(f"{names[t]} ({t})" for t in unpriced)
                   + ". They are valued at the last price you traded at. Upload a prices file to fix this.")
    if odd:
        st.warning("The price paid is far from the market price for: "
                   + ", ".join(f"{names[t]} ({t})" for t in odd)
                   + ". Check the amounts are in US dollars and the shares are adjusted for stock splits.")

present = set(all_tx["country"])
COUNTRIES = [c for c in SAMPLE_COUNTRIES if c in present] + sorted(present - set(SAMPLE_COUNTRIES))
# Sample countries keep their colour; one extra country gets its own, any others share grey.
COLOR = dict(zip(SAMPLE_COUNTRIES + sorted(present - set(SAMPLE_COUNTRIES)), HUES))
COLOR = {c: COLOR.get(c, INVESTED) for c in COUNTRIES}
as_of = prices.index[-1]

st.title("Investment Tracker")
st.caption(("Your uploaded transactions" if uploaded else "Sample portfolio (hypothetical) using real market prices")
           + f", in US dollars, as of {as_of:%d %b %Y}. Dividends, fees and taxes are not included.")

picked = st.multiselect("Countries", COUNTRIES, default=COUNTRIES)
if not picked:
    st.info("Pick at least one country.")
    st.stop()
picked = [c for c in COUNTRIES if c in picked]

tx = all_tx[all_tx["country"].isin(picked)]
pos, value_t, invested_c, paid_c = analyse(tx, prices)
country_of = pos.set_index("Ticker")["Country"]
value_c = value_t.T.groupby(country_of).sum().T[picked]
invested_c, paid_c = invested_c[picked], paid_c[picked]

summary = pd.DataFrame([{
    "Country": c, "Invested": invested_c[c].iloc[-1], "Value": value_c[c].iloc[-1],
    "Gain": value_c[c].iloc[-1] - invested_c[c].iloc[-1],
    "Return %": (value_c[c].iloc[-1] - invested_c[c].iloc[-1]) / paid_c[c].iloc[-1] * 100,
    "Yearly return %": annual_return(tx[tx["country"] == c], value_c[c].iloc[-1], as_of),
} for c in picked])

overview, by_country, companies, switches, records = st.tabs(
    ["Overview", "By country", "Companies", "Switches", "Transactions"])

with overview:
    kpis(tx, pos, as_of)
    st.subheader("Portfolio value vs money invested")
    value_vs_invested(value_c.sum(axis=1), invested_c.sum(axis=1), VALUE, "total_trend")

    left, right = st.columns(2)
    with left:
        st.subheader("Value by country over time")
        fig = go.Figure([go.Scatter(
            x=value_c.index, y=value_c[c], name=c, stackgroup="v", mode="lines",
            line=dict(color=SURFACE, width=1), fillcolor=COLOR[c], hovertemplate="$%{y:,.0f}") for c in picked])
        fig.update_yaxes(tickformat="$~s")
        show(fig, "stack")
    with right:
        st.subheader("Invested vs current value")
        fig = go.Figure([
            go.Bar(x=summary["Country"], y=summary["Invested"], name="Money invested",
                   marker_color=INVESTED, hovertemplate="$%{y:,.0f}"),
            go.Bar(x=summary["Country"], y=summary["Value"], name="Current value", marker_color=VALUE,
                   text=[usd(v) for v in summary["Value"]], textposition="outside",
                   textfont_color=INK2, cliponaxis=False, hovertemplate="$%{y:,.0f}"),
        ])
        fig.update_yaxes(tickformat="$~s")
        fig.update_layout(bargap=0.35, bargroupgap=0.06)
        show(fig, "country_bars")

    left, right = st.columns(2)
    with left:
        st.subheader("Value of each $1 invested")
        multiple = 1 + ((value_c - invested_c) / paid_c).where(paid_c > 0)
        fig = go.Figure([line(multiple.index, multiple[c], c, COLOR[c], hovertemplate="$%{y:.2f}") for c in picked])
        fig.update_yaxes(tickprefix="$", tickformat=".2f")
        show(fig, "multiple", height=320)
    with right:
        st.subheader("Gain or loss each year")
        yearly_gain(value_c.sum(axis=1), invested_c.sum(axis=1), "total_years")

    st.subheader("Country summary")
    table(summary)

with by_country:
    c = st.selectbox("Country", picked)
    ctx, cpos = tx[tx["country"] == c], pos[pos["Country"] == c]
    kpis(ctx, cpos, as_of)
    left, right = st.columns(2)
    with left:
        st.subheader("Value vs money invested")
        value_vs_invested(value_c[c], invested_c[c], COLOR[c], "country_trend")
    with right:
        st.subheader("Current holdings")
        ranked_bars(cpos[cpos["Status"] == "Held"], "Value", "country_holdings", lambda d: COLOR[c])
    st.subheader("Gain or loss each year")
    yearly_gain(value_c[c], invested_c[c], "country_years")
    st.subheader("All companies, including sold")
    table(cpos.drop(columns="Country").sort_values("Value", ascending=False))

with companies:
    gain_colors = lambda d: [VALUE if v >= 0 else LOSS for v in d["Total gain"]]
    ranked = pos.sort_values("Total gain", ascending=False)
    n = max(1, min(10, len(ranked) // 2))
    left, right = st.columns(2)
    with left:
        st.subheader(f"Top {n} by total gain")
        ranked_bars(ranked.head(n), "Total gain", "best", gain_colors)
    with right:
        st.subheader(f"Bottom {n} by total gain")
        ranked_bars(ranked.tail(n), "Total gain", "worst", gain_colors)

    st.subheader("Company trend")
    labels = pos.sort_values("Company").set_index("Ticker")["Company"]
    ticker = st.selectbox("Company", labels.index, format_func=lambda t: f"{labels[t]} ({country_of[t]})",
                          index=labels.index.get_loc(ranked["Ticker"].iloc[0]))
    series = value_t[ticker]
    series = series[series > 0]
    fig = go.Figure(line(series.index, series, "Value held", COLOR[country_of[ticker]], hovertemplate="$%{y:,.0f}"))
    fig.update_yaxes(tickformat="$~s", rangemode="tozero")
    show(fig, "company_trend", height=320, legend=False)
    table(ranked)

with switches:
    st.subheader("Companies sold and replaced")
    sw = tx[tx["reason"] == "Switch"]
    # pair each SELL with the BUY it funded: same day, same country, same position in the file
    sw = sw.assign(n=sw.groupby(["date", "country", "type"]).cumcount())
    pairs = sw[sw["type"] == "SELL"].merge(sw[sw["type"] == "BUY"], on=["date", "country", "n"],
                                           suffixes=("_sold", "_bought"))
    if pairs.empty:
        st.info("No switches for the selected countries.")
    else:
        latest = prices.iloc[-1]
        result = pd.DataFrame({
            "Date": pairs["date"], "Country": pairs["country"],
            "Sold": pairs["company_sold"], "Bought": pairs["company_bought"], "Amount moved": pairs["amount_usd_sold"],
            "Worth now": pairs["shares_bought"] * pairs["ticker_bought"].map(latest),
            "If not switched": pairs["shares_sold"] * pairs["ticker_sold"].map(latest),
        })
        result["Difference"] = result["Worth now"] - result["If not switched"]
        st.caption("Did switching pay off? This compares the money moved with leaving it in the old company.")
        label = result["Sold"] + " → " + result["Bought"]
        fig = go.Figure([
            go.Bar(y=label, x=result["If not switched"], name="If not switched", orientation="h",
                   marker_color=INVESTED, hovertemplate="$%{x:,.0f}"),
            go.Bar(y=label, x=result["Worth now"], name="Worth now", orientation="h",
                   marker_color=VALUE, hovertemplate="$%{x:,.0f}"),
        ])
        fig.update_xaxes(tickformat="$~s")
        fig.update_yaxes(autorange="reversed")
        fig.update_layout(bargap=0.35, bargroupgap=0.06)
        show(fig, "switch_bars", height=100 + 48 * len(result), money="x", hover="y unified")
        st.dataframe(result, hide_index=True, width="stretch", column_config={
            "Date": st.column_config.DateColumn(),
            **{k: MONEY for k in ["Amount moved", "Worth now", "If not switched", "Difference"]}})

with records:
    st.dataframe(tx.sort_values("date", ascending=False), hide_index=True, width="stretch",
                 column_config={"date": st.column_config.DateColumn()})
    st.download_button("Download these transactions", tx.to_csv(index=False), "my_transactions.csv", "text/csv")
