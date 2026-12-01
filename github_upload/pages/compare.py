import sys
import dash
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import html, dcc, Input, Output, State, callback
from utils import *

dash.register_page(__name__, path="/compare", name="Rent vs. Buy", title="Zillow Housing Dashboard | Rent vs. Buy")
CMP_ACCENT = "#2FA394"          # every summary card on this page uses the page color (green: Rent vs. Buy)
P = "cmp"
YEARS = sorted(snap.year.unique())
LATEST = int(YEARS[-1])                                   # this page always uses the latest data
if "r5" not in snap: snap = add_change(snap, "rent", "r5", 5)

# median home value and rent for the same rental ZIPs, by state and for the U.S.
agg = snap.groupby(["year", "State"]).agg(value=("value", "median"), rent=("rent", "median"),
                                          ptr=("ptr", "median"), n=("ptr", "size")).reset_index()
us = snap.groupby("year").agg(value=("value", "median"), rent=("rent", "median"),
                              ptr=("ptr", "median"), n=("ptr", "size")).reset_index(); us["State"] = "US"
agg = pd.concat([agg, us], ignore_index=True)

DEFAULTS = dict(rate=6.5, down=20, stay=7, own=2.5, appr=3.0, rentg=3.0, ret=5.0)
CLOSE_BUY, CLOSE_SELL = 0.03, 0.06


TIP_OWN = ("Your estimated monthly cost in the first year of owning: the mortgage payment (principal + interest) "
           "plus property tax, insurance and upkeep. It doesn't include the down payment or closing costs.")
TIP_PTR = ("Home price ÷ one year of rent: how many years of rent it would take to pay for the home. Rule of thumb: "
           "under 15x tends to favor buying, 15–20x is a toss-up, over 20x tends to favor renting.")
TIP_CASH = ("The cash you'd need on the day you buy: the down payment plus closing costs (about 3% of the price for "
            "fees like the lender, title and inspection). Renting usually needs only a security deposit and first "
            "month's rent. Changes with the Down payment assumption.")
TIP_BE = ("How many years you'd need to stay before buying becomes cheaper in total than renting, using the "
          "assumptions above. If it's longer than you plan to stay, renting comes out ahead.")
TIP_LINE = ("Each line is the total you'd have spent by that year if you stopped then (for buying: after selling the "
            "home). The lower line is the cheaper choice. Where the lines cross (dashed line and circle) is the break-even point; "
            "the dotted line is how long you plan to stay.")

TIPS = {
    "rate": "The yearly interest rate on a 30-year fixed mortgage. A higher rate means a bigger monthly payment.",
    "down": "The share of the home price you pay up front in cash. The rest is borrowed. A 20% down payment on a $300K "
            "home is $60K.",
    "stay": "How long you plan to live in the home before selling (or how long you'd rent). Buying has big one-time "
            "costs, so it usually pays off only if you stay long enough.",
    "own": "Yearly costs of owning besides the mortgage: property tax, homeowner's insurance and repairs, as a % of the "
           "home's value. 2.5% of a $300K home is $7,500 a year.",
    "appr": "How much the home's value rises each year. It starts at this area's average over the last 5 years. "
            "Faster growth makes buying look better because you sell for more.",
    "rentg": "How much rent goes up each year. It starts at this area's average over the last 5 years. Faster growth "
             "makes renting more expensive over time.",
    "ret": "What your money could earn if you invested it instead of using it for a down payment (e.g. in a stock "
           "index fund). A higher return makes renting and investing the difference look better.",
}


def num(id_, label, value, step, suffix, mn=0, mx=100, hint=False):
    return html.Div([html.Label([label, info(TIPS[id_])] if id_ in TIPS else label),
                     html.Div([dcc.Input(id=f"{P}-{id_}", type="number", value=value, step=step, min=mn, max=mx,
                                         debounce=True, className="numin"),
                               html.Span(suffix, className="numsuf")], className="numwrap"),
                     *([html.Div(id=f"{P}-{id_}-hint", className="numhint")] if hint else [])],
                    className="numctl")


def layout(place=None, **_):
    """place: opened from the home page search (?place=...)."""
    return html.Div([
    search_bar(P, place),
    hero(P, "theme-cmp", ["Rent ", html.Span("or"), " Buy?"],
         "Is it cheaper to rent or to buy a typical home where you live, based on today's prices and rents? "
         "Pick a place, adjust the assumptions, and see how the total cost of each choice adds up over time.",
         YEARS, YEARS, 1400, fixed_year=LATEST),
    crumbs(P),
    html.Div([
        html.Div([html.H3("Assumptions"),
                  html.Div("Home price and rent growth start at this area's average yearly change over the last 5 years. "
                           "Change any value to update the comparison.", className="cap")]),
        html.Div([
            num("rate", "Mortgage rate", DEFAULTS["rate"], 0.125, "%", 0, 20),
            num("down", "Down payment", DEFAULTS["down"], 1, "%", 0, 100),
            num("stay", "Years you'll stay", DEFAULTS["stay"], 1, "yrs", 1, 30),
            num("own", "Tax, insurance & upkeep", DEFAULTS["own"], 0.1, "%/yr", 0, 10),
            num("appr", "Home price growth", DEFAULTS["appr"], 0.1, "%/yr", -10, 20, hint=True),
            num("rentg", "Rent growth", DEFAULTS["rentg"], 0.1, "%/yr", -10, 20, hint=True),
            num("ret", "Return on savings", DEFAULTS["ret"], 0.5, "%/yr", 0, 20),
        ], className="numgrid"),
    ], className="card assump"),

    html.Div(id=f"{P}-story", className="story"),
    html.Div([ban(P, "v", "Median home price", CMP_ACCENT, tip=INFO_HOME_ZIPMED),
              ban(P, "r", "Median monthly rent", CMP_ACCENT, tip=INFO_RENT),
              ban(P, "own", "Monthly cost to own", CMP_ACCENT, tip=TIP_OWN), ban(P, "ptr", "Price-to-rent ratio", CMP_ACCENT, tip=TIP_PTR),
              ban(P, "yld", "Cash needed up front", CMP_ACCENT, tip=TIP_CASH), ban(P, "be", "Break-even point", CMP_ACCENT, tip=TIP_BE)], className="bans six"),

    html.Div([
        html.Div([html.H3(["Total cost: renting vs. buying", info(TIP_LINE)]),
                  html.Div("Running net cost of each choice over 30 years. Buying counts the down payment, closing costs, mortgage, "
                           "upkeep and lost investment returns, minus the equity you keep if you sell. The dotted line is how long "
                           "you plan to stay; the dashed line and circle mark the break-even.", className="cap"),
                  dcc.Graph(id=f"{P}-line", config={"displayModeBar": False}, style={"height": "520px"})],
                 className="card c7"),
        html.Div([html.H3(id=f"{P}-bar-t"), html.Div(id=f"{P}-bar-c", className="cap"),
                  dcc.Graph(id=f"{P}-bar", config={"displayModeBar": False}, style={"height": "520px"})],
                 className="card c5"),
    ], className="grid"),
    html.Div([
        html.Div([html.H3(id=f"{P}-sc-t"), html.Div(id=f"{P}-sc-c", className="cap"),
                  dcc.Graph(id=f"{P}-scatter", config={"displayModeBar": False}, style={"height": "430px"}),
                  html.Div([html.Span([html.Span(className="dot", style={"background": BUY}), "Buying favored"]),
                            html.Span([html.Span(className="dot", style={"background": "#F6EBD3", "border": "1px solid #ddd"}), "Toss-up"]),
                            html.Span([html.Span(className="dot", style={"background": RENT}), "Renting favored"])], className="legend")],
                 className="card c7"),
        html.Div([html.H3("Rent vs. home value growth"), html.Div(id=f"{P}-gr-c", className="cap"),
                  dcc.Graph(id=f"{P}-growth", config={"displayModeBar": False}, style={"height": "430px"})],
                 className="card c5"),
    ], className="grid"),
    html.Div("Typical home price and rent are Zillow's indexes (ZHVI, ZORI): averages of the middle third of the market "
             "(35th–65th percentile), not medians or sale prices. For a state, county or the U.S. this page uses the median "
             "home price and median rent across ZIP codes that have both. "
             "State figures need at least 5 ZIP codes. Assumes a 30-year fixed mortgage, 3% closing costs to buy and 6% to sell. Ignores tax deductions and PMI. "
             "Price-to-rent = home value ÷ (12 × monthly rent); 15x / 20x are rules of thumb. Cash needed up front = down payment + 3% closing costs. "
             "This is a simplified estimate, not financial advice.", className="foot"),
])


def simulate(price, rent0, rate, down, stay, own, appr, rentg, ret):
    """Year-by-year cumulative net cost of renting and buying."""
    rate, down, own, appr, rentg, ret = (x / 100 for x in (rate, down, own, appr, rentg, ret))
    yrs = int(max(1, min(30, stay)))
    loan = price * (1 - down)
    mr, n = rate / 12, 360
    pmt = loan * mr / (1 - (1 + mr) ** -n) if mr > 0 else loan / n
    upfront = price * down + price * CLOSE_BUY
    bal, rent, paid_buy, paid_rent = loan, rent0, upfront, 0.0
    buy, rnt = [0.0], [0.0]
    for y in range(1, yrs + 1):
        value_start = price * (1 + appr) ** (y - 1)
        for _ in range(12):
            interest = bal * mr
            bal = max(bal - (pmt - interest), 0)
            paid_buy += pmt
            paid_rent += rent
        paid_buy += own * value_start
        rent *= 1 + rentg
        value = price * (1 + appr) ** y
        equity = value * (1 - CLOSE_SELL) - bal
        lost_returns = upfront * ((1 + ret) ** y - 1)
        buy.append(paid_buy - equity + lost_returns)
        rnt.append(paid_rent)
    own_month = pmt + own * price / 12
    return np.arange(yrs + 1), np.array(buy), np.array(rnt), own_month


def break_even(buy, rnt):
    """Years until buying's running cost drops below renting's, interpolated between years (None if never)."""
    gap = np.asarray(buy) - np.asarray(rnt)
    for y in range(1, len(gap)):
        if gap[y] < 0:
            g0, g1 = gap[y - 1], gap[y]
            return float(y - 1 + (g0 / (g0 - g1) if g0 > 0 else 0))
    return None


register_drill(P, snap, [f"{P}-bar", f"{P}-scatter"])
SEL = [Input(f"{P}-state", "value"), Input(f"{P}-county", "value"), Input(f"{P}-zip", "value"), Input(f"{P}-year", "value")]
# (the hidden year control never moves on this page: it stays at LATEST)


def summary(state, county, zipc, year):
    if level(state, county, zipc) in ("us", "state"):
        r = agg[(agg.State == state) & (agg.year == year)]
        if r.empty: return None
        r = r.iloc[0]; return dict(value=r.value, rent=r.rent, ptr=r.ptr, n=int(r.n), ok=r.n >= MIN_N)
    d = rows_in(snap, state, county, zipc, year)
    if d.empty: return None
    return dict(value=d.value.median(), rent=d.rent.median(), ptr=d.ptr.median(), n=len(d), ok=True)


@callback(Output(f"{P}-play", "children"), Output(f"{P}-tick", "disabled"),
          Input(f"{P}-play", "n_clicks"), State(f"{P}-tick", "disabled"))
def toggle(n, disabled):
    if not n: return "▶ Play", True
    return ("⏸ Pause", False) if disabled else ("▶ Play", True)


@callback(Output(f"{P}-year", "value"), Input(f"{P}-tick", "n_intervals"), State(f"{P}-year", "value"),
          prevent_initial_call=True)
def advance(_, y):
    return int(YEARS[0] if y >= YEARS[-1] else y + 1)


IN = [Input(f"{P}-{k}", "value") for k in DEFAULTS]


def area_growth(state, county=None, zipc=None):
    """Average yearly home-price and rent change over the last 5 years for the area (None when there's no history)."""
    y = LATEST
    g5 = np.nan
    if GEO_OK and not zipc:                                # Zillow's official U.S. / state / county series
        k = ("us", "US") if state == "US" else (("state", state) if not county else ("county", county_fips(state, county)))
        r = GEO_OCT[(GEO_OCT.level == k[0]) & (GEO_OCT.key == k[1]) & (GEO_OCT.year == y)]
        if len(r): g5 = r.g5.iloc[0]
    if pd.isna(g5):                                        # a ZIP, or no official series: median ZIP change
        d = rows_in(hvz, state, county, zipc, y)
        g5 = d.g5.median() if len(d) else np.nan
    rd = rows_in(snap, state, county, zipc, y)
    r5 = rd.r5.median() if len(rd) else np.nan
    ann = lambda g: (None if pd.isna(g) else round(float(np.clip(((1 + g / 100) ** 0.2 - 1) * 100, -5, 12)), 1))
    return ann(g5), ann(r5)


@callback(Output(f"{P}-appr", "value"), Output(f"{P}-rentg", "value"),
          Output(f"{P}-appr-hint", "children"), Output(f"{P}-rentg-hint", "children"),
          Input(f"{P}-state", "value"), Input(f"{P}-county", "value"), Input(f"{P}-zip", "value"))
def area_defaults(state, county, zipc):
    """Start the growth assumptions at the selected area's own 5-year average."""
    a, r = area_growth(state, county, zipc)
    where = "this ZIP" if zipc else ("the U.S." if state == "US" else (county or STATE_NAMES.get(state, state)))
    hint = lambda v: (f"5-yr average for {where}: {v:+.1f}%" if v is not None else f"No 5-yr history for {where}: using 3%")
    return (a if a is not None else DEFAULTS["appr"]), (r if r is not None else DEFAULTS["rentg"]), hint(a), hint(r)


@callback(Output(f"{P}-v-lab", "children"), Output(f"{P}-r-lab", "children"),
          Input(f"{P}-zip", "value"))
def card_titles(zipc):
    """Median for a state / county / the U.S.; Zillow's typical figure for a single ZIP."""
    word = "Typical" if zipc else "Median"
    return (ban_label(f"{word} home price", INFO_HOME if zipc else INFO_HOME_ZIPMED),
            ban_label(f"{word} monthly rent", INFO_RENT))


@callback(Output(f"{P}-story", "children"), Output(f"{P}-line", "figure"),
          Output(f"{P}-v-val", "children"), Output(f"{P}-v-sub", "children"),
          Output(f"{P}-r-val", "children"), Output(f"{P}-r-sub", "children"),
          Output(f"{P}-own-val", "children"), Output(f"{P}-own-sub", "children"),
          Output(f"{P}-ptr-val", "children"), Output(f"{P}-ptr-sub", "children"),
          Output(f"{P}-be-val", "children"), Output(f"{P}-be-sub", "children"),
          Output(f"{P}-yld-val", "children"), Output(f"{P}-yld-sub", "children"),
          *SEL, *IN)
def compare(state, county, zipc, year, *vals):
    vals = [d if v is None else v for v, d in zip(vals, DEFAULTS.values())]
    rate, down, stay, own, appr, rentg, ret = vals
    name = place(state, county, zipc, snap)
    s = summary(state, county, zipc, year)
    if s is None or not s["ok"]:
        n = 0 if s is None else s["n"]
        msg = f"{name}, Oct {year}: {'no' if not n else f'only {n}'} ZIP code(s) have both rent and home value data. Try another area."
        return (msg, empty_fig("Not enough data for this selection", 400),
                "n/a", "", "n/a", "", "n/a", "", "n/a", "", "n/a", "", "n/a", "")
    r = pd.Series(s)
    yrs, buy, rnt, own_m = simulate(r.value, r.rent, rate, down, stay, own, appr, rentg, ret)
    diff = rnt[-1] - buy[-1]
    better = "Buying" if diff > 0 else "Renting"
    col = BUY if diff > 0 else RENT
    _, b30, r30, _ = simulate(r.value, r.rent, rate, down, 30, own, appr, rentg, ret)
    be30 = break_even(b30, r30)
    if be30 is None:
        be_val, be_sub = "30+ yrs", "buying never catches up in 30 yrs"
    else:
        be_val = f"{be30:.1f} yrs"
        be_sub = "buying becomes cheaper" if be30 <= stay else "longer than you plan to stay"
    v, vcol = verdict(r.ptr)
    where = "the U.S." if name == "All U.S." else name
    loser = "buying" if better == "Renting" else "renting"
    yrs_txt = f"{int(stay)} year{'s' if int(stay) != 1 else ''}"
    story = html.Div([
        html.Div([f"In {where}, ", html.B(better.lower(), style={"color": col}),
                  f" a typical home would cost about ", html.B(money(abs(diff))),
                  f" less than {loser} over {yrs_txt}."]),
        html.Div([f"Total cost over {yrs_txt}: renting ", html.B(money(rnt[-1])), " in rent · buying ", html.B(money(buy[-1])),
                  " after you sell (down payment, closing costs, mortgage and upkeep, minus what you get back from the sale, "
                  "plus what the down payment could have earned if invested). Based on October ", str(year), " prices and rents."],
                 className="story-sub")])

    # chart: always the full 30 years, with your stay and the break-even marked
    yrs30, buy30, rnt30, _ = simulate(r.value, r.rent, rate, down, 30, own, appr, rentg, ret)
    st = int(max(1, min(30, stay)))
    fig = go.Figure()
    # shade the gap between the lines only over the years you plan to stay
    fig.add_trace(go.Scatter(x=yrs30[:st + 1], y=rnt30[:st + 1], mode="lines", line=dict(width=0),
                             hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(x=yrs30[:st + 1], y=buy30[:st + 1], mode="lines", line=dict(width=0), fill="tonexty",
                             fillcolor="rgba(138,147,168,.18)", hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(x=yrs30, y=rnt30, name="Renting", line=dict(color="#E8A317", width=3),
                             hovertemplate="Renting: %{y:$,.0f}<extra></extra>"))
    fig.add_trace(go.Scatter(x=yrs30, y=buy30, name="Buying", line=dict(color=BUY, width=3),
                             hovertemplate="Buying: %{y:$,.0f}<extra></extra>"))
    # your stay: dotted line + a dot on each line; the totals go in a box in the empty top-left corner
    fig.add_vline(x=st, line=dict(color="#8A93A8", dash="dot", width=2))
    edge = lambda x: "left" if x < 3 else "right" if x > 27 else "center"   # keep top labels inside the chart
    fig.add_annotation(x=st, y=1, yref="paper", yanchor="bottom", yshift=4, showarrow=False, xanchor=edge(st),
                       text=f"<b>You stay {yrs_txt}</b>", font=dict(size=12, color=MUTED))
    for val, colr in ((rnt30[st], "#E8A317"), (buy30[st], BUY)):
        fig.add_trace(go.Scatter(x=[st], y=[val], mode="markers", hoverinfo="skip", showlegend=False,
                                 marker=dict(size=10, color=colr, line=dict(color="white", width=2))))
    fmt = lambda v: money(v) if v >= 0 else f"−{money(-v)} (net gain)"
    fig.add_annotation(x=0.01, y=0.98, xref="paper", yref="paper", xanchor="left", yanchor="top", showarrow=False, align="left",
                       text=(f"<b>After {yrs_txt}</b><br><span style='color:#E8A317'>Renting {fmt(rnt30[st])}</span><br>"
                             f"<span style='color:{BUY}'>Buying {fmt(buy30[st])}</span><br>"
                             f"<b>{better} saves {money(abs(diff))}</b>"),
                       font=dict(size=12, color=INK), bordercolor="#8A93A9", borderwidth=1, borderpad=6,
                       bgcolor="rgba(255,255,255,.94)")            # the #8A93A9 border lets style.css repaint it in dark mode
    # break-even: the exact point where buying's line drops below renting's
    be = break_even(buy30, rnt30)
    if be is not None:
        by = float(np.interp(be, yrs30, rnt30))
        fig.add_vline(x=be, line=dict(color="#8A93A8", dash="dash", width=1.5))
        fig.add_trace(go.Scatter(x=[be], y=[by], mode="markers", hoverinfo="skip", showlegend=False,
                                 marker=dict(size=14, color="white", line=dict(color=INK, width=3))))
        close = abs(be - st) < 4                             # labels for both lines would collide: lift this one a row
        fig.add_annotation(x=be, y=1, yref="paper", yanchor="bottom", yshift=22, showarrow=False,                      # own row above "You stay", so they never overlap
                           xanchor=edge(be) if not close else ("left" if be > st else "right"),
                           text=f"<b>Break-even: {be:.1f} yrs</b>", font=dict(size=12, color=INK))
    else:
        fig.add_annotation(x=30, y=1, yref="paper", xanchor="right", yanchor="top", showarrow=False,
                           text="Buying never breaks even within 30 years", font=dict(size=11, color=MUTED))
    fig.update_layout(**base_layout(margin=dict(l=10, r=20, t=58, b=10), hovermode="x unified",
        showlegend=False,                                     # the coloured totals box doubles as the legend
        xaxis=dict(title="Years from purchase", range=[0, 30.4], dtick=5, gridcolor="#EFEAE0", zeroline=False,
                   showspikes=False, hoverformat=".0f"),
        yaxis=dict(tickprefix="$", tickformat="~s", gridcolor="#EFEAE0", zeroline=False)))
    cash = r.value * (down / 100 + CLOSE_BUY)                 # down payment + closing costs, paid on day one
    what = "This ZIP code · average of mid-priced homes" if zipc else "Across ZIP codes with price and rent data"
    what_r = "This ZIP code · average of mid-priced rentals" if zipc else "Across ZIP codes with price and rent data"
    return (story, fig, money(r.value), what, f"{money(r.rent)}/mo", what_r,
            f"{money(own_m)}/mo", "mortgage + upkeep, year 1",
            f"{r.ptr:.1f}x", html.Span(v, style={"color": vcol, "fontWeight": 600}), be_val, be_sub,
            money(cash), f"{down:g}% down + {CLOSE_BUY * 100:.0f}% closing costs · about {cash / r.rent:.0f} months of rent")


@callback(Output(f"{P}-bar", "figure"), Output(f"{P}-bar-t", "children"), Output(f"{P}-bar-c", "children"), *SEL)
def draw_bar(state, county, zipc, year):
    """Price-to-rent by area one level down: the lowest ratios (buying favored) and the highest (renting favored),
    on shaded buy / toss-up / rent zones, with a line at the selected area's own ratio."""
    lv = level(state, county, zipc)
    words = LEVEL_WORDS[lv]
    where = {"us": "", "state": f" in {STATE_NAMES.get(state, '')}", "county": f" in {county}", "zip": f" in {county}"}[lv]
    title = f"Price-to-rent ratio by {LEVEL_WORD[lv]}{where}"
    if lv == "us":
        d = agg[(agg.year == year) & (agg.State != "US") & (agg.n >= MIN_N)].rename(columns={"State": "key"}).copy()
        d["label"] = d.key.map(lambda k: STATE_NAMES.get(k, k))
    else:
        d = children(snap, state, county, zipc, year, dict(value=("value", "median"), rent=("rent", "median"), ptr=("ptr", "median")))
    cap = ("Home price ÷ one year of rent. Under 15x tends to favor buying, 15–20x is a toss-up, over 20x tends to "
           "favor renting." + (" Click a bar to drill in." if lv != "zip" else " The outlined bar is the selected ZIP."))
    if d.empty: return empty_fig("Not enough data this year", 520), title, cap
    d = d.dropna(subset=["ptr"]).sort_values("ptr")
    rows = []                                           # (label, ptr, key, value, rent) or a header row
    head = lambda t: rows.append((f"<b>{t}</b>", None, "", "", ""))
    add = lambda df: rows.extend((r.label, float(r.ptr), r.key, money(r.value), money(r.rent)) for r in df.itertuples(index=False))
    if len(d) > 20:
        lo, hi = d.head(10), d.tail(10)
        head("▲ BEST FOR BUYING (LOWEST RATIOS)"); add(lo)
        head("▼ BEST FOR RENTING (HIGHEST RATIOS)"); add(hi.iloc[::-1])
        if zipc and zipc not in set(lo.key) | set(hi.key) and (d.key == zipc).any():
            head("SELECTED"); add(d[d.key == zipc])
        cap += f" Showing the 10 lowest and 10 highest of {count_words(len(d), words, d.key)}."
    else:
        add(d)
    vals = [r[1] for r in rows]
    colour = lambda p: "rgba(0,0,0,0)" if p is None else BUY if p < 15 else ("#D9A520" if p <= 20 else RENT)
    fig = go.Figure(go.Bar(
        y=[r[0] for r in rows], x=vals, orientation="h", text=["" if v is None else f"{v:.1f}x" for v in vals],
        textposition="outside", cliponaxis=False,
        marker=dict(color=[colour(v) for v in vals],
                    line=dict(color=[INK if r[2] and r[2] == zipc else "rgba(0,0,0,0)" for r in rows],
                              width=[2.5 if r[2] and r[2] == zipc else 0 for r in rows])),
        customdata=[[r[2], r[0], r[3], r[4]] for r in rows],
        hovertemplate="<b>%{customdata[1]}</b><br>Price-to-rent: %{x:.1f}x<br>Typical home value: %{customdata[2]}"
                      "<br>Monthly rent: %{customdata[3]}/mo<extra></extra>"))
    real = [v for v in vals if v is not None]
    xmax = max(26, max(real) * 1.18)
    # shaded zones with their labels along the top
    for x0, x1, colr, lab in ((0, 15, "rgba(18,135,122,.13)", "Buying favored"), (15, 20, "rgba(217,165,32,.14)", "Toss-up"),
                              (20, xmax, "rgba(204,63,38,.12)", "Renting favored")):
        fig.add_vrect(x0=x0, x1=x1, fillcolor=colr, line_width=0, layer="below")
        # buy label hugs the 15x edge, rent label the 20x edge, toss-up sits one row higher so they never collide on a phone
        ax, anc, ys = {"Buying favored": (15, "right", 0), "Toss-up": (17.5, "center", 15)}.get(lab, (20, "left", 0))
        fig.add_annotation(x=ax, xanchor=anc, xshift={"right": -3, "left": 3}.get(anc, 0), y=1.0, yref="paper", yanchor="bottom",
                           yshift=ys, text={"Buying favored": "← Buy", "Renting favored": "Rent →"}.get(lab, lab), showarrow=False,
                           font=dict(size=11, color={"Buying favored": "#2FA394", "Toss-up": "#D9A520"}.get(lab, "#E0694B")))
    # the selected area's own ratio, for comparison
    own = summary(state, county, None if lv == "zip" else zipc, year)
    if own and own.get("ok") and pd.notna(own.get("ptr")):
        nm = "All U.S." if lv == "us" else (county if lv == "zip" else place(state, county, zipc).split(",")[0])
        fig.add_vline(x=own["ptr"], line=dict(color="#8A93A8", dash="dash", width=1.5))
        fig.add_annotation(x=own["ptr"], y=0, yref="paper", yanchor="top", text=f"┆ {nm}: {own['ptr']:.1f}x",
                           showarrow=False, font=dict(size=11, color="#8A93A8"), yshift=-24)   # below the axis numbers
    gap = 0.22 if len(rows) >= 8 else min(0.75, 0.22 + 0.09 * (8 - len(rows)))     # slim bars when there are few
    fig.update_layout(**base_layout(margin=dict(l=10, r=20, t=38, b=56), bargap=gap, showlegend=False,
        yaxis=dict(autorange="reversed", tickfont=dict(size=11), automargin=True, type="category"),
        xaxis=dict(range=[0, xmax], ticksuffix="x", gridcolor="rgba(0,0,0,0)", zeroline=False)))
    return fig, title, cap


# ---- market evidence (moved from the Rentals page)
@callback(Output(f"{P}-scatter", "figure"), Output(f"{P}-sc-t", "children"), Output(f"{P}-sc-c", "children"), *SEL)
def draw_scatter(state, county, zipc, year):
    """Rent vs. home value one level down: states at the U.S. level, counties in a state, ZIP codes in a county.
    Dot size = number of ZIP codes behind it, colour = price-to-rent; dotted lines mark 15x and 20x."""
    lv = level(state, county, zipc)
    where = {"us": "", "state": f" in {STATE_NAMES.get(state, '')}", "county": f" in {county}", "zip": f" in {county}"}[lv]
    unit = {"us": "state", "state": "county"}.get(lv, "ZIP code")
    title = f"Rent vs. home value by {unit}{where}"
    if lv == "us":
        d = agg[(agg.year == year) & (agg.State != "US") & (agg.n >= MIN_N)].rename(columns={"State": "key"}).copy()
        d["label"] = d.key; d["name"] = d.key.map(lambda k: STATE_NAMES.get(k, k))
    else:
        d = children(snap, state, county, zipc, year, dict(value=("value", "median"), rent=("rent", "median"), ptr=("ptr", "median")))
        if len(d): d["name"] = d.label if lv == "state" else d.key + " " + d.City.fillna("")
    cap = (f"Each dot is a {unit}" + (" (size = number of ZIP codes)" if lv in ("us", "state") else "") +
           ". Dots above the 15x line favor buying; dots below the 20x line favor renting." +
           (" Click a dot to drill in." if lv != "zip" else f" ZIP {zipc} is outlined."))
    if d.empty: return empty_fig("No areas with both rent and home value data here"), title, cap
    d = d.dropna(subset=["value", "rent", "ptr"])
    if lv in ("us", "state"):
        size = 10 + 24 * np.sqrt(d.n / d.n.max())
    else:
        size = np.full(len(d), 16.0)
    if lv in ("us", "state"):                            # big states: label only the largest counties
        show = set(d.nlargest(20, "n").key) if len(d) > 40 else set(d.key)
    else:                                                # ZIPs: the 4 lowest and 4 highest ratios when there are many
        show = set(d.key) if len(d) <= 15 else set(d.nsmallest(4, "ptr").key) | set(d.nlargest(4, "ptr").key)
    if zipc: show.add(zipc)
    text = [(lab.replace(" County", "").replace(" Parish", "") if k in show else "")
            for k, lab in zip(d.key, d.label if lv != "zip" and lv != "county" else d.key)]
    fig = go.Figure()
    xs = np.array([0, d.value.max() * 1.15])
    for r_, col, lab in ((15, BUY, "15x: buying favored above"), (20, RENT, "20x: renting favored below")):
        fig.add_trace(go.Scatter(x=xs, y=xs / (12 * r_), mode="lines", line=dict(color=col, dash="dot", width=1.5),
                                 hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(
        x=d.value, y=d.rent, mode="markers+text", text=text, textposition="top center",
        textfont=dict(size=10, family="Inter, system-ui, sans-serif", color="#8A93A8"),
        marker=dict(size=size, color=d.ptr, colorscale=PTR_SCALE, cmin=10, cmax=30, opacity=0.9,
                    line=dict(color=[INK if k == zipc else "white" for k in d.key],
                              width=[3 if k == zipc else 1 for k in d.key])),
        customdata=np.stack([d.key, d.name, d.value.map(money), d.rent.map(money), d.ptr.round(1), d.n], axis=-1),
        hovertemplate="<b>%{customdata[1]}</b><br>Typical home value: %{customdata[2]}<br>Monthly rent: %{customdata[3]}/mo"
                      "<br>Price-to-rent: %{customdata[4]}x<br>ZIP codes: %{customdata[5]}<extra></extra>"))
    x0, x1 = d.value.min(), d.value.max(); y0, y1 = d.rent.min(), d.rent.max()
    # a few very expensive areas would squeeze the rest into a corner: cap the axes just above where most sit
    capx = d.value.quantile(0.9) * 1.6 if len(d) >= 10 else x1
    capy = d.rent.quantile(0.9) * 1.6 if len(d) >= 10 else y1
    off = d[(d.value > capx) | (d.rent > capy)]
    if len(off) and (zipc is None or zipc not in set(off.key)):
        x1, y1 = min(x1, capx), min(y1, capy)
        cap += (f" {len(off)} {unit if len(off) == 1 else unit + 's'} above {money(capx)} or {money(capy)}/mo "
                f"{'is' if len(off) == 1 else 'are'} off the chart to keep the rest readable.")
    px, py = (x1 - x0) * 0.12 or x1 * 0.2, (y1 - y0) * 0.15 or y1 * 0.2
    xr, yr = [max(0, x0 - px), x1 + px], [max(0, y0 - py), y1 + py]
    for r_, col, lab in ((15, BUY, "15x"), (20, RENT, "20x")):     # label each line just inside the plot
        xe = min(xr[1], yr[1] * 12 * r_) * 0.94
        fig.add_annotation(x=xe, y=xe / (12 * r_), text=f"<b>{lab}</b>", showarrow=False, xanchor="left",
                           yanchor="middle", xshift=6, font=dict(color=col, size=11, family="Inter"))
    fig.update_layout(**base_layout(margin=dict(l=10, r=10, t=6, b=10), showlegend=False,
        xaxis=dict(title="Typical home value", range=xr, tickprefix="$", tickformat="~s", gridcolor="#EFEAE0", zeroline=False),
        yaxis=dict(title="Monthly rent", range=yr, tickprefix="$", tickformat=",.0f", gridcolor="#EFEAE0", zeroline=False)))
    return fig, title, cap

def home_growth_monthly(state, county=None):
    """Zillow's official monthly home value for the U.S., a state or a county, as % change vs 12 months earlier."""
    if not GEO_OK: return None
    k = ("us", "US") if state == "US" else (("state", state) if not county else ("county", county_fips(state, county)))
    if k not in GEO_M.index: return None
    s = GEO_M.loc[k].dropna()
    return ((s / s.shift(12) - 1) * 100).dropna()


@callback(Output(f"{P}-growth", "figure"), Output(f"{P}-gr-c", "children"), *SEL)
def draw_growth(state, county, zipc, year):
    """Rent vs. home value growth, monthly from 2016 (the first year with 12 months of rent data before it).
    Rent: median same-ZIP change vs 12 months earlier (Rentals page data). Home value: Zillow's official monthly series
    for the U.S. / state / county; a single ZIP only has October values, shown as yearly points."""
    lv = level(state, county, zipc)
    R = sys.modules["pages.rent"]                        # the Rentals page's monthly rent (loaded with the app)
    rs = R.rent_series(state, county, zipc).dropna(subset=["yoy"])
    fig = go.Figure()
    if rs.empty: return empty_fig("Not enough rent history here yet (needs 13 months of rent data)"), ""
    rx = [R.mdate(t) for t in rs.index]
    hg = home_growth_monthly(state, county) if lv != "zip" else None
    if hg is not None:
        hg = hg[hg.index >= rx[0]]
        fig.add_trace(go.Scatter(x=hg.index, y=hg.values, name="Home value", mode="lines", line=dict(color="#4C6FD1", width=3),
                                 hovertemplate="Home value: %{y:+.1f}% vs last year<extra></extra>"))
        who = "Zillow's typical home value" + ("" if lv == "us" else f" for {place(state, county, None).split(',')[0]}")
        cap = (f"Change vs 12 months earlier, monthly: {who} (blue) and the median rent of the same ZIP codes (gold). "
               "Gold above blue means rent is rising faster than home values.")
    else:                                                # a ZIP code: yearly (October) home value change
        d = rows_in(snap, state, county, zipc).set_index("year").vyoy.dropna()
        fig.add_trace(go.Scatter(x=[pd.Timestamp(f"{y}-10-31") for y in d.index], y=d.values, name="Home value (Oct)",
                                 mode="lines+markers", line=dict(color="#4C6FD1", width=3),
                                 hovertemplate="Home value (Oct): %{y:+.1f}% vs last year<extra></extra>"))
        cap = ("Change vs 12 months earlier: this ZIP code's rent every month (gold) and its home value each October "
               "(blue; Zillow publishes monthly home values only for the U.S., states and counties).")
    fig.add_trace(go.Scatter(x=rx, y=rs.yoy, name="Rent", mode="lines", line=dict(color="#E8A317", width=3),
                             hovertemplate="Rent: %{y:+.1f}% vs last year<extra></extra>"))
    fig.add_hline(y=0, line=dict(color="#BBB", width=1))
    fig.update_layout(**base_layout(margin=dict(l=10, r=10, t=6, b=10), hovermode="x unified",
        legend=dict(orientation="h", y=1.08, x=0), yaxis=dict(ticksuffix="%", gridcolor="#EFEAE0", zeroline=False),
        xaxis=dict(gridcolor="#EFEAE0", dtick="M12", tickformat="%Y", hoverformat="%b %Y")))
    return fig, cap


def preview(state, county=None, zipc=None):
    """Home page card: who wins with the page's starting assumptions (area's own 5-yr growth)."""
    s = summary(state, county, zipc, LATEST)
    if not s or not s["ok"]: return None
    a, r = area_growth(state, county, zipc)
    d = dict(DEFAULTS, appr=a if a is not None else DEFAULTS["appr"], rentg=r if r is not None else DEFAULTS["rentg"])
    _, buy, rnt, _ = simulate(s["value"], s["rent"], *d.values())
    diff = rnt[-1] - buy[-1]
    return dict(val=f"{'Buying' if diff > 0 else 'Renting'} wins", win="buy" if diff > 0 else "rent",
                what=f"by about {money(abs(diff))} over {DEFAULTS['stay']} years")


PREVIEW[P] = preview
