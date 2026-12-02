import sys
from functools import lru_cache
import dash
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import html, dcc, Input, Output, State, callback
from utils import *
from utils import _nice_step, _money_tick
from dash import ctx, no_update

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
           "plus property tax, insurance and upkeep, and mortgage insurance (PMI) if you put down less than 20%. "
           "It doesn't include the down payment or closing costs.")
TIP_PTR = ("Home price ÷ one year of rent: how many years of rent it would take to pay for the home. Rule of thumb: "
           "under 15x tends to favor buying, 15–20x is a toss-up, over 20x tends to favor renting.")
TIP_HOMEMED = ("Median, across the ZIP codes that have both a home value and a rent, of Zillow's typical home value "
               "(the average of each ZIP's mid-priced homes). Using the same ZIP codes for price and rent keeps the "
               "comparison fair, so it can differ a little from the Home Values page, which shows Zillow's official "
               "figure for the whole area.")
TIP_RENTMED = ("Median, across the ZIP codes that have both a home value and a rent, of Zillow's typical monthly rent. "
               "It uses the same ZIP codes as the home price card, so it can differ slightly from the Rentals page.")
TIP_CASH = ("The cash you'd need on the day you buy: the down payment plus closing costs (about 3% of the price for "
            "fees like the lender, title and inspection). Renting usually needs only a security deposit and first "
            "month's rent. Changes with the Down payment assumption.")
TIP_BE = ("How many years you'd need to stay before buying becomes cheaper in total than renting, using the "
          "assumptions above. If it's longer than you plan to stay, renting comes out ahead.")
TIP_LINE = ("Each line is the total you'd have spent by that year if you stopped then (for buying: after selling the "
            "home). Both choices start with the same cash and monthly budget: the renter invests the down payment, and "
            "each month whichever choice is cheaper invests the difference. The lower line is the cheaper choice. Where the lines cross (dashed line and circle) is the break-even point; "
            "the dotted line is how long you plan to stay.")

TIPS = {
    "rate": "The yearly interest rate on a 30-year fixed mortgage. A higher rate means a bigger monthly payment.",
    "down": "The share of the home price you pay up front in cash. The rest is borrowed. A 20% down payment on a $300K "
            "home is $60K.",
    "stay": "How long you plan to live in the home before selling (or how long you'd rent). Buying has big one-time "
            "costs, so it usually pays off only if you stay long enough.",
    "own": "Yearly costs of owning besides the mortgage: property tax, homeowner's insurance and repairs, as a % of the "
           "home's value. 2.5% of a $300K home is $7,500 a year.",
    "appr": "How much the home's value rises each year. It starts at this area's average over the last 10 years "
            "(or a larger area's, if this one has under 8 years of data). Faster growth makes buying look better "
            "because you sell for more.",
    "rentg": "How much rent goes up each year. It starts at this area's average over the last 10 years (or a larger "
             "area's, if this one has under 8 years of data). Faster growth makes renting more expensive over time.",
    "ret": "What your money could earn invested (e.g. in a stock index fund): the renter invests the down payment, and "
           "each month whichever choice is cheaper invests the difference. A higher return favors whoever saves more.",
}


# one-click scenarios: the starting values plus a few changes
SCENARIOS = {"start": {}, "first": dict(down=5, stay=5), "long": dict(stay=15), "rates": dict(rate=5.0)}
SCENARIOS_UI = [("start", "↺ Starting values", "Reset every assumption to this area's starting values"),
                ("first", "🎓 First-time buyer", "5% down and a 5-year stay"),
                ("long", "🏡 Staying 15 years", "Plan to stay 15 years"),
                ("rates", "📉 Rates drop to 5%", "A 5% mortgage rate")]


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
                  html.Div("Home price and rent growth start at this area's average yearly change over the last 10 years. "
                           "Change any value, or try a scenario:", className="cap"),
                  html.Div([html.Button(lab, id=f"{P}-sc-{k}", n_clicks=0, className="scen", title=tip)
                            for k, lab, tip in SCENARIOS_UI], className="scenrow")]),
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
    html.Div([ban(P, "v", "Median home price", CMP_ACCENT, tip=TIP_HOMEMED),
              ban(P, "r", "Median monthly rent", CMP_ACCENT, tip=TIP_RENTMED),
              ban(P, "own", "Monthly cost to own", CMP_ACCENT, tip=TIP_OWN), ban(P, "ptr", "Price-to-rent ratio", CMP_ACCENT, tip=TIP_PTR),
              ban(P, "yld", "Cash needed up front", CMP_ACCENT, tip=TIP_CASH), ban(P, "be", "Break-even point", CMP_ACCENT, tip=TIP_BE)], className="bans six"),

    html.Div([
        html.Div([html.H3(["Total cost: renting vs. buying", info(TIP_LINE)]),
                  html.Div("Running net cost of each choice over 30 years. Buying counts the down payment, closing costs, mortgage, "
                           "upkeep and PMI, minus the equity you keep if you sell, plus what the renter earns investing the "
                           "down payment and any monthly savings. The dotted line is how long "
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
        html.Div([html.H3(id=f"{P}-gr-t"), html.Div(id=f"{P}-gr-c", className="cap"),
                  dcc.Graph(id=f"{P}-growth", config={"displayModeBar": False}, style={"height": "430px"})],
                 className="card c5"),
    ], className="grid"),
    html.Div("Typical home price and rent are Zillow's indexes (ZHVI, ZORI): averages of the middle third of the market "
             "(35th–65th percentile), not medians or sale prices. For a state, county or the U.S. this page uses the median "
             "home price and median rent across ZIP codes that have both. "
             "State figures need at least 5 ZIP codes. Assumes a 30-year fixed mortgage, 3% closing costs to buy and 6% to sell, and "
             "mortgage insurance (PMI) of 0.5% of the loan a year until you have 20% equity. The renter invests the down payment "
             "and each month the cheaper choice invests the difference at the Return on savings rate. Ignores taxes on "
             "investment gains and mortgage-interest deductions. "
             "Price-to-rent = home value ÷ (12 × monthly rent); 15x / 20x are rules of thumb. Cash needed up front = down payment + 3% closing costs. "
             "This is a simplified estimate, not financial advice.", className="foot"),
])


PMI_RATE = 0.005                                          # mortgage insurance: ~0.5% of the loan a year while under 20% equity


def simulate(price, rent0, rate, down, stay, own, appr, rentg, ret, detail=False):
    """Year-by-year cumulative net cost of renting and buying.

    Both choices start from the same pile of cash and the same monthly budget. The renter invests the money a buyer
    would put down (down payment + closing costs), and every month whichever choice is cheaper invests the difference
    at the 'Return on savings' rate. Buying's net cost = everything paid - the home equity you keep after selling
    + the investment growth the renter would have earned; renting's net cost = the rent paid. The gap between the two
    lines equals the difference in what each person owns at the end."""
    rate, down, own, appr, rentg, ret = (x / 100 for x in (rate, down, own, appr, rentg, ret))
    down = min(max(down, 0.0), 1.0)
    yrs = int(max(1, min(30, stay)))
    loan = price * (1 - down)
    mr, n = rate / 12, 360
    pmt = loan * mr / (1 - (1 + mr) ** -n) if mr > 0 else loan / n
    mret = (1 + ret) ** (1 / 12) - 1 if ret > -1 else 0.0
    upfront = price * down + price * CLOSE_BUY
    bal, rent, paid_buy, paid_rent = loan, rent0, upfront, 0.0
    side, put_in = upfront, upfront                       # the renter's investments, and how much cash went into them
    pmi_paid = 0.0
    buy, rnt = [0.0], [0.0]
    for y in range(1, yrs + 1):
        value_start = price * (1 + appr) ** (y - 1)
        for _ in range(12):
            interest = bal * mr
            pmi = PMI_RATE * loan / 12 if bal > 0.8 * price else 0.0   # drops off at 20% equity (on the purchase price)
            bal = max(bal - (pmt - interest), 0)
            own_cost = pmt + pmi + own * value_start / 12
            paid_buy += own_cost
            paid_rent += rent
            pmi_paid += pmi
            side = side * (1 + mret) + (own_cost - rent)  # cheaper side invests the gap (negative = buyer saving)
            put_in += own_cost - rent
        rent *= 1 + rentg
        value = price * (1 + appr) ** y
        equity = value * (1 - CLOSE_SELL) - bal
        buy.append(paid_buy - equity + (side - put_in))
        rnt.append(paid_rent)
    pmi0 = PMI_RATE * loan / 12 if loan > 0.8 * price else 0.0
    own_month = pmt + pmi0 + own * price / 12
    if detail: return np.arange(yrs + 1), np.array(buy), np.array(rnt), own_month, pmi0
    return np.arange(yrs + 1), np.array(buy), np.array(rnt), own_month


def winner_gap(price, rent0, vals):
    """Renting's cost minus buying's at the end of the stay (positive = buying wins)."""
    _, b, r, _ = simulate(price, rent0, *vals)
    return r[-1] - b[-1]


def flip_line(price, rent0, vals):
    """'What would flip it?': the stay and mortgage rate (or home price growth) where the other choice wins."""
    rate, down, stay, own, appr, rentg, ret = vals
    st = int(max(1, min(30, stay)))
    buy_now = winner_gap(price, rent0, vals) > 0
    _, b30, r30, _ = simulate(price, rent0, rate, down, 30, own, appr, rentg, ret)
    wins = [(r30[y] - b30[y]) > 0 for y in range(31)]         # who wins if you stayed y years
    parts = []
    if buy_now:                                             # renting wins if you leave early
        early = [y for y in range(1, st) if not wins[y]]
        if early: parts.append(f"you move within {max(early)} year{'s' if max(early) != 1 else ''}")
    else:
        later = [y for y in range(st + 1, 31) if wins[y]]
        if later: parts.append(f"you stay {min(later)}+ years")

    def search(i, lo, hi):
        """Value of assumption i (in [lo, hi]) where the winner flips, or None. The gap moves one way with each one."""
        f = lambda x: winner_gap(price, rent0, [*vals[:i], x, *vals[i + 1:]]) > 0
        if f(lo) == f(hi): return None
        for _ in range(30):
            mid = (lo + hi) / 2
            if f(mid) == f(lo): lo = mid
            else: hi = mid
        return (lo + hi) / 2
    r = search(0, 0.0, 15.0)
    if r is not None and abs(r - rate) >= 0.05:
        parts.append(f"mortgage rates {'rise above' if buy_now else 'fall below'} {r:.1f}%")
    if len(parts) < 2:
        g = search(4, -10.0, 20.0)
        if g is not None and abs(g - appr) >= 0.05:
            if g >= 0: parts.append(f"home prices grow {'less than' if buy_now else 'more than'} {g:.1f}% a year")
            else: parts.append(f"home prices fall {'more than' if buy_now else 'less than'} {-g:.1f}% a year")
    who = "Renting" if buy_now else "Buying"
    if not parts:
        return html.Div([html.B("What would flip it? "),
                         f"{who} doesn't win at any stay up to 30 years, any mortgage rate from 0–15%, or home price "
                         f"growth from −10% to +20% a year with these numbers."], className="flip")
    return html.Div([html.B("What would flip it? "), f"{who} would win if ", ", or if ".join(parts), "."], className="flip")


def money_ticks(values, n=6):
    """Tick labels in the dashboard's style ($800K, $1.2M, -$50K) for an axis that may go below zero."""
    v = pd.Series(values, dtype="float64").dropna()
    if v.empty: return {}
    lo, hi = min(0.0, float(v.min())), float(v.max())
    step = _nice_step((hi - lo) or 1, n)
    ticks = np.arange(np.floor(lo / step) * step, hi + step, step)
    lab = lambda t: "$0" if abs(t) < 1e-6 else ("−" + _money_tick(-t) if t < 0 else _money_tick(t))
    return dict(tickvals=list(ticks), ticktext=[lab(t) for t in ticks])


def break_even(buy, rnt):
    """Years until buying's running cost drops below renting's, interpolated between years (None if never)."""
    gap = np.asarray(buy) - np.asarray(rnt)
    for y in range(1, len(gap)):
        if gap[y] < 0:
            g0, g1 = gap[y - 1], gap[y]
            return float(y - 1 + (g0 / (g0 - g1) if g0 > 0 else 0))
    return None


register_drill(P, snap, [f"{P}-bar", f"{P}-scatter"], us_hint="Click a state in the charts to drill in.")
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


def _annual(now, then, yrs):
    """Average yearly % change between two values (capped at -5..12% so one boom or bust doesn't run the model)."""
    if then is None or pd.isna(then) or then <= 0 or pd.isna(now) or yrs <= 0: return None
    return round(float(np.clip(((now / then) ** (1 / yrs) - 1) * 100, -5, 12)), 1)


MIN_HIST = 8                                             # years of history needed to use an area's own average


@lru_cache(maxsize=4096)
def own_growth(state, county=None, zipc=None):
    """This area's own average yearly home-price and rent change over the last 10 years: (home, rent, home yrs, rent yrs).
    A value is None when the area has under MIN_HIST years of history."""
    y = LATEST
    hv, hy = None, 0
    if GEO_OK and not zipc:                                # Zillow's official U.S. / state / county series (from 2000)
        k = ("us", "US") if state == "US" else (("state", state) if not county else ("county", county_fips(state, county)))
        r = GEO_OCT[(GEO_OCT.level == k[0]) & (GEO_OCT.key == k[1])].set_index("year").value.dropna()
        if y in r.index:
            past = [yy for yy in r.index if y - 10 <= yy <= y - MIN_HIST]
            if past:
                y0 = min(past); hv, hy = _annual(r.loc[y], r.loc[y0], y - y0), y - y0
    if hv is None and zipc:                                # a single ZIP's own October values
        d = rows_in(hvz, state, county, zipc).dropna(subset=["value"]).set_index("year").value
        past = [yy for yy in d.index if y - 10 <= yy <= y - MIN_HIST]
        if y in d.index and past:
            y0 = min(past); hv, hy = _annual(d.loc[y], d.loc[y0], y - y0), y - y0
    R = sys.modules.get("pages.rent")
    rv, ry = None, 0
    if R is not None:                                      # monthly rent, tracking the same ZIPs (Rentals page)
        rs = R.rent_series(state, county, zipc).rent.dropna()
        if len(rs):
            t1 = int(rs.index.max())
            t0 = t1
            while t0 - 1 in rs.index and t1 - (t0 - 1) <= 120: t0 -= 1     # unbroken months, up to 10 years back
            t0 = t1 - ((t1 - t0) // 12) * 12               # whole years only, so the seasons line up
            if t1 - t0 >= 12 * MIN_HIST: rv, ry = _annual(rs.loc[t1], rs.loc[t0], (t1 - t0) / 12), (t1 - t0) // 12
    return hv, rv, hy, ry


def area_growth(state, county=None, zipc=None, with_years=False):
    """Starting growth assumptions: the area's own 10-year averages; when it has too little history, the nearest
    larger area's (ZIP -> county -> state -> U.S.). with_years also returns (years, name of the area used) per value."""
    chain = [(state, county, zipc)]
    if zipc: chain.append((state, county, None))
    if county: chain.append((state, None, None))
    if state != "US": chain.append(("US", None, None))
    out = {}
    for i, a in enumerate(chain):
        hv, rv, hy, ry = own_growth(*a)
        nm = None if i == 0 else ("the U.S." if a[0] == "US" else (a[1] or STATE_NAMES.get(a[0], a[0])))
        if "h" not in out and hv is not None: out["h"] = (hv, hy, nm)
        if "r" not in out and rv is not None: out["r"] = (rv, ry, nm)
    h, r = out.get("h", (None, 0, None)), out.get("r", (None, 0, None))
    if with_years: return h[0], r[0], h[1:], r[1:]
    return h[0], r[0]


@callback(Output(f"{P}-appr", "value"), Output(f"{P}-rentg", "value"),
          Output(f"{P}-appr-hint", "children"), Output(f"{P}-rentg-hint", "children"),
          Input(f"{P}-state", "value"), Input(f"{P}-county", "value"), Input(f"{P}-zip", "value"))
def area_defaults(state, county, zipc):
    """Start the growth assumptions at the selected area's own 5-year average."""
    a, r, ah, rh = area_growth(state, county, zipc, with_years=True)
    where = "this ZIP" if zipc else ("the U.S." if state == "US" else (county or STATE_NAMES.get(state, state)))
    def hint(v, info):
        n, other = info
        if v is None: return f"Not enough history for {where}: using 3%"
        if other: return f"{other}'s {n}-yr average: {v:+.1f}%/yr (short history here)"
        return f"{n}-yr average for {where}: {v:+.1f}%/yr"
    return (a if a is not None else DEFAULTS["appr"]), (r if r is not None else DEFAULTS["rentg"]), hint(a, ah), hint(r, rh)


@callback(*[Output(f"{P}-{k}", "value", allow_duplicate=True) for k in DEFAULTS],
          *[Input(f"{P}-sc-{k}", "n_clicks") for k in SCENARIOS],
          State(f"{P}-state", "value"), State(f"{P}-county", "value"), State(f"{P}-zip", "value"),
          prevent_initial_call=True)
def scenario(*args):
    """One-click scenarios: this area's starting values with a few assumptions changed."""
    state, county, zipc = args[-3:]
    hit = ctx.triggered_id
    if not hit or not any(args[:-3]): return [no_update] * len(DEFAULTS)
    a, r = area_growth(state, county, zipc)
    v = dict(DEFAULTS, appr=a if a is not None else DEFAULTS["appr"], rentg=r if r is not None else DEFAULTS["rentg"])
    v.update(SCENARIOS[hit.replace(f"{P}-sc-", "")])
    return [v[k] for k in DEFAULTS]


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
        return (msg, empty_fig("Not enough data here to call it 🤷 Try a bigger area", 400),
                "n/a", "", "n/a", "", "n/a", "", "n/a", "", "n/a", "", "n/a", "")
    r = pd.Series(s)
    yrs, buy, rnt, own_m, pmi0 = simulate(r.value, r.rent, rate, down, stay, own, appr, rentg, ret, detail=True)
    diff = rnt[-1] - buy[-1]
    better = "Buying" if diff > 0 else "Renting"
    col = BUY if diff > 0 else RENT
    _, b30, r30, _ = simulate(r.value, r.rent, rate, down, 30, own, appr, rentg, ret)
    be30 = break_even(b30, r30)
    if be30 is None:
        be_val, be_sub = "30+ yrs", "buying never catches up in 30 yrs"
    else:
        be_val = "Under 1 yr" if be30 < 1 else f"{be30:.1f} yrs"
        be_sub = "buying becomes cheaper" if be30 <= stay else "longer than you plan to stay"
    v, vcol = verdict(r.ptr)
    where = "the U.S." if name == "All U.S." else name
    loser = "buying" if better == "Renting" else "renting"
    yrs_txt = f"{int(stay)} year{'s' if int(stay) != 1 else ''}"
    buy_wins = better == "Buying"
    sign = html.Div([                                  # yard sign; it bounces when the answer flips (CSS animation per class)
        html.Div([html.Div("BUY IT" if buy_wins else "KEEP RENTING", className="ystext"),
                  html.Div(f"saves {money(abs(diff))} over {yrs_txt}", className="yssub")], className="ysboard"),
        html.Div([html.Span(className="yspost"), html.Span(className="yspost")], className="ysposts"),
    ], className=f"yardsign {'ys-buy' if buy_wins else 'ys-rent'}", title="The cheaper choice for these numbers")
    story = html.Div([sign, html.Div([
        html.Div([f"In {where}, ", html.B(better.lower(), style={"color": col}),
                  f" a typical home would cost about ", html.B(money(abs(diff))),
                  f" less than {loser} over {yrs_txt}."]),
        html.Div([f"Total cost over {yrs_txt}: renting ", html.B(money(rnt[-1])), " in rent · buying ", html.B(money(buy[-1])),
                  " after you sell (down payment, closing costs, mortgage, upkeep" + (" and PMI" if pmi0 else "") +
                  ", minus what you get back from the sale, plus what the renter earns investing the down payment and "
                  "any monthly savings). Based on October ", str(year), " prices and rents."],
                 className="story-sub"),
        flip_line(r.value, r.rent, vals)], className="storytext")], className="storyrow")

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
                           text=f"<b>Break-even: {'under 1 yr' if be < 1 else f'{be:.1f} yrs'}</b>", font=dict(size=12, color=INK))
    else:
        fig.add_annotation(x=30, y=1, yref="paper", xanchor="right", yanchor="top", showarrow=False,
                           text="Buying never breaks even within 30 years", font=dict(size=11, color=MUTED))
    fig.update_layout(**base_layout(margin=dict(l=10, r=20, t=58, b=10), hovermode="x unified",
        showlegend=False,                                     # the coloured totals box doubles as the legend
        xaxis=dict(title="Years from purchase", range=[0, 30.4], dtick=5, gridcolor="#EFEAE0", zeroline=False,
                   showspikes=False, hoverformat=".0f"),
        yaxis=dict(gridcolor="#EFEAE0", zeroline=False, **money_ticks(np.concatenate([buy30, rnt30])))))
    cash = r.value * (down / 100 + CLOSE_BUY)                 # down payment + closing costs, paid on day one
    nz = f"{int(r.n):,} ZIP code{'s' if int(r.n) != 1 else ''}"
    what = "This ZIP code · average of mid-priced homes" if zipc else f"Median of {nz} with both price and rent data"
    what_r = "This ZIP code · average of mid-priced rentals" if zipc else f"Median of {nz} with both price and rent data"
    gap = own_m - r.rent
    vs = (f"${abs(gap):,.0f}/mo {'more' if gap > 0 else 'less'} than renting" if abs(gap) >= 1 else "about the same as renting")
    own_sub = html.Span([html.B(vs, style={"color": RENT if gap > 0 else BUY}), html.Br(),
                         "mortgage + tax, insurance & upkeep" + (" + PMI" if pmi0 else "") + ", year 1"])
    return (story, fig, money(r.value), what, f"{money(r.rent)}/mo", what_r,
            f"${own_m:,.0f}/mo", own_sub,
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
    if d.empty: return empty_fig("No places here with both rent and home value data 🌾"), title, cap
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
        xaxis=dict(title="Typical home value", range=xr, gridcolor="#EFEAE0", zeroline=False, **money_ticks([xr[0], xr[1]], 6)),
        yaxis=dict(title="Monthly rent", range=yr, tickprefix="$", tickformat=",.0f", gridcolor="#EFEAE0", zeroline=False)))
    return fig, title, cap

def home_growth_monthly(state, county=None):
    """Zillow's official monthly home value for the U.S., a state or a county, as % change vs 12 months earlier."""
    if not GEO_OK: return None
    k = ("us", "US") if state == "US" else (("state", state) if not county else ("county", county_fips(state, county)))
    if k not in GEO_M.index: return None
    s = GEO_M.loc[k].dropna()
    return ((s / s.shift(12) - 1) * 100).dropna()


@callback(Output(f"{P}-growth", "figure"), Output(f"{P}-gr-t", "children"), Output(f"{P}-gr-c", "children"), *SEL)
def draw_growth(state, county, zipc, year):
    """Rent vs. home value growth, monthly from 2016 (the first year with 12 months of rent data before it).
    Rent: median same-ZIP change vs 12 months earlier (Rentals page data). Home value: Zillow's official monthly series
    for the U.S. / state / county; a single ZIP only has October values, shown as yearly points."""
    lv = level(state, county, zipc)
    R = sys.modules["pages.rent"]                        # the Rentals page's monthly rent (loaded with the app)
    rs = R.rent_series(state, county, zipc).dropna(subset=["yoy"])
    nm = place(state, county, zipc, snap) or "All U.S."
    title = "Rent vs. home value growth" + ("" if nm == "All U.S." else f" in {nm.split(',')[0] if not zipc else 'ZIP ' + zipc}")
    fig = go.Figure()
    if rs.empty: return empty_fig("Not enough rent history here yet (needs 13 months of rent data)"), title, ""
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
        hg = pd.Series(d.values, index=[pd.Timestamp(f"{y}-10-31") for y in d.index])
    fig.add_trace(go.Scatter(x=rx, y=rs.yoy, name="Rent", mode="lines", line=dict(color="#E8A317", width=3),
                             hovertemplate="Rent: %{y:+.1f}% vs last year<extra></extra>"))
    fig.add_hline(y=0, line=dict(color="#BBB", width=1))
    fig.update_layout(**base_layout(margin=dict(l=10, r=10, t=6, b=10), hovermode="x unified",
        legend=dict(orientation="h", y=1.08, x=0), yaxis=dict(ticksuffix="%", gridcolor="#EFEAE0", zeroline=False),
        xaxis=dict(gridcolor="#EFEAE0", dtick="M12", tickformat="%Y", hoverformat="%b %Y")))
    # takeaway: the latest month with both, and which is rising faster
    lead = ""
    if hg is not None and len(hg):
        rser = pd.Series(rs.yoy.values, index=pd.DatetimeIndex(rx))
        common = [t for t in hg.index if any(abs((t - u).days) < 20 for u in rser.index)]
        if common:
            t = max(common)
            rv = float(rser.iloc[np.argmin(np.abs((rser.index - t).days))]); hv = float(hg[hg.index == t].iloc[-1])
            faster = ("rent is rising faster" if rv > hv + 0.05 else "home values are rising faster" if hv > rv + 0.05
                      else "they're rising at about the same pace")
            if rv < 0 and hv < 0: faster = "rent is falling less" if rv > hv else "home values are falling less"
            lead = (f"{t:%b %Y}: rent {rv:+.1f}% vs home values {hv:+.1f}% — {faster}. ").replace("-", "−").replace("—", "—")
    return fig, title, ([html.B(lead), cap] if lead else cap)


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
