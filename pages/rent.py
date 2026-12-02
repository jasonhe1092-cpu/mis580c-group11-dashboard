import dash
from functools import lru_cache
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import clientside_callback, html, dcc, Input, Output, State, ctx, no_update, callback, dash_table
from dash.dash_table.Format import Format, Scheme, Sign, Symbol
from utils import *

dash.register_page(__name__, path="/rent", name="Rentals", title="Zillow Housing Dashboard | Rentals")
RENT_ACCENT = "#E8A317"          # every summary card on this page uses the page color (gold: Rentals)
P = "rent"

# ---- monthly rents (Zillow ZORI by ZIP, Jan 2015 onward). Months are numbered t = 0 for Jan 2015, 1 for Feb 2015, ...
# The column is called "year" so the shared helpers (rows_in, children) work unchanged; on this page it holds t.
T0 = 2015
_w = pd.read_csv(D("rentals/rent_zip_monthly.csv.gz"), dtype={"zip": str})
META = snap.drop_duplicates("zip", keep="last")[["zip", "City", "State", "Metro", "County", "lat", "lon", "fips"]]
_w = _w[_w.zip.isin(META.zip)].set_index("zip")             # ZIPs with a known place (and map position)
_R = _w.to_numpy(dtype="float32")                          # ZIPs x months
_shift = lambda k: np.concatenate([np.full((_R.shape[0], k), np.nan, "float32"), _R[:, :-k]], axis=1)
with np.errstate(divide="ignore", invalid="ignore"):
    _yoy = (_R / _shift(12) - 1) * 100                       # same ZIP vs 12 months earlier
    _r5 = (_R / _shift(60) - 1) * 100                        # same ZIP vs 5 years earlier
    _mom = _R / _shift(1) - 1                                # month-to-month, for the chained history line
_zi, _ti = np.nonzero(~np.isnan(_R))                         # keep only months a ZIP has rent for
rm = pd.DataFrame({"zip": _w.index.to_numpy()[_zi], "year": _ti.astype("int16"), "rent": _R[_zi, _ti],
                   "ryoy": _yoy[_zi, _ti], "r5": _r5[_zi, _ti], "mom": _mom[_zi, _ti]})
rm = rm.merge(META[["zip", "State"]], on="zip")
rm["zip"] = rm.zip.astype("category"); rm["State"] = rm.State.astype("category")
del _w, _R, _yoy, _r5, _mom, _zi, _ti
MONTHS = list(range(int(rm.year.max()) + 1))
T_LAST = MONTHS[-1]
mdate = lambda t: pd.Timestamp(T0 + t // 12, t % 12 + 1, 1) + pd.offsets.MonthEnd(0)
mlabel = lambda t: mdate(int(t)).strftime("%b %Y")
MARKS = {t: f"'{str(T0 + t // 12)[2:]}" for t in MONTHS if t % 24 == 0}     # a label every other January
YEARS = MONTHS                                               # slider values (months) for the shared header

agg = (rm.groupby(["year", "State"], observed=True)
         .agg(ryoy=("ryoy", "median"), r5=("r5", "median"), rent=("rent", "median"), n=("rent", "size")).reset_index())
agg["State"] = agg.State.astype(str)
us = rm.groupby("year").agg(ryoy=("ryoy", "median"), r5=("r5", "median"), rent=("rent", "median"), n=("rent", "size")).reset_index()
us["State"] = "US"
agg = pd.concat([agg, us], ignore_index=True)
AGGS = dict(rent=("rent", "median"), ryoy=("ryoy", "median"), r5=("r5", "median"))
TIP_RCHG1 = ("How much the median rent changed compared with the same month a year earlier. It compares the same "
             "ZIP codes in both months, so ZIPs that joined the data later don't skew it.")
TIP_RCHG5 = ("How much the median rent changed compared with the same month five years earlier, using the same "
             "ZIP codes. Needs ZIPs with at least 5 years of rent data.")


def zips_in(state, county=None, zipc=None):
    m = META if state in (None, "US") else META[META.State == state]
    if county: m = m[m.County == county]
    if zipc: m = m[m.zip == zipc]
    return m.zip


def mrows(state, county=None, zipc=None, t=None, context=False):
    """Monthly ZIP rows inside the selection (one month, or all months), with place columns attached."""
    d = rm if t is None else rm[rm.year == t]
    if state not in (None, "US"): d = d[d.State == state]
    keep = zips_in(state, county, None if context else zipc)
    if county or zipc: d = d[d.zip.isin(keep)]
    d = d.drop(columns="State").merge(META, on="zip")
    d["zip"] = d.zip.astype(str)
    return d


def kids(state, county, zipc, t):
    """Children one level down (counties, ZIPs) for month t."""
    return children(mrows(state, county, zipc, t, context=True), state, county, zipc, t, AGGS)


R_COLS = [{"name": "Name", "id": "name"}, {"name": "Badge", "id": "badge"},
          {"name": "Monthly rent", "id": "rent", "type": "numeric",
           "format": Format(precision=0, scheme=Scheme.fixed, group=True, symbol=Symbol.yes, symbol_prefix="$")},
          {"name": "Your share", "id": "each", "type": "numeric",
           "format": Format(precision=0, scheme=Scheme.fixed, group=True, symbol=Symbol.yes, symbol_prefix="$")},
          {"name": "1-yr change", "id": "ryoy", "type": "numeric",
           "format": Format(precision=1, scheme=Scheme.percentage, sign=Sign.positive).nully("New")},
          {"name": "5-yr change", "id": "r5", "type": "numeric",
           "format": Format(precision=1, scheme=Scheme.percentage, sign=Sign.positive).nully("n/a")},
          {"name": "ZIP codes", "id": "n", "type": "numeric"}]
TB_STYLE = [{"if": {"filter_query": "{ryoy} > 0", "column_id": "ryoy"}, "color": BUY, "fontWeight": 600},
            {"if": {"filter_query": "{ryoy} < 0", "column_id": "ryoy"}, "color": RENT, "fontWeight": 600},
            {"if": {"filter_query": "{r5} > 0", "column_id": "r5"}, "color": BUY, "fontWeight": 600},
            {"if": {"filter_query": "{r5} < 0", "column_id": "r5"}, "color": RENT, "fontWeight": 600},
            {"if": {"column_id": "each"}, "color": "#6B7488", "fontWeight": 600}]


def layout(place=None, **_):
    """place: opened from the home page search (?place=...)."""
    return html.Div([
    search_bar(P, place),
    hero(P, "theme-rent", ["The ", html.Span("Rent"), " Picture"],
         "What does a month of rent cost, where is it highest, and how fast is it rising? "
         "Pick a state, then a county and ZIP code, or click the map to drill in.",
         MONTHS, MARKS, 700, slider_label="Month", tooltip_fn="monthLabel", play=False),
    crumbs(P),
    html.Div(id=f"{P}-story", className="story"),
    html.Div([html.Span("🛋️ Split the rent with roommates:", className="rmlab"),
              dcc.RadioItems(id=f"{P}-rm", options=[{"label": "Just me", "value": 1}, {"label": "2 people", "value": 2},
                                                   {"label": "3 people", "value": 3}, {"label": "4 people", "value": 4}],
                             value=1, inline=True, className="lblswitch rmswitch", persistence=True, persistence_type="local")],
             className="rmrow"),
    html.Div([ban(P, "r", "What a month of rent costs", RENT_ACCENT, tip=INFO_RENT), ban(P, "ry", "Change vs last year", RENT_ACCENT, tip=TIP_RCHG1),
              ban(P, "r5", "Change vs 5 years ago", RENT_ACCENT, tip=TIP_RCHG5), ban(P, "top", "Priciest spot", RENT_ACCENT, tip=TIP_RANK),
              ban(P, "n", "ZIP codes analyzed", RENT_ACCENT, tip=TIP_NZIP)], className="bans"),

    html.Div([
        html.Div([html.Div([html.Div([html.H3(id=f"{P}-map-t"), html.Div(id=f"{P}-map-c", className="cap")]),
                            html.Div([label_switch(P),
                                      html.Button(f"▶ Play {mlabel(0)}–{mlabel(T_LAST)}", id=f"{P}-play",
                                                  className="playbig", n_clicks=0)], className="mapctl")],
                           className="maphead"),
                  map_tools(P),
                  html.Div([dcc.Graph(id=f"{P}-map", config={"displayModeBar": False}, style={"height": "400px"}),
                            html.Div(id=f"{P}-yearbig", className="yearbig ybm")], className="mapwrap"),
                  html.Div(id=f"{P}-map-l", className="legend"),
                  dcc.Interval(id=f"{P}-tick", interval=700, disabled=True)],
                 className="card c7"),
        html.Div([html.Div([html.Div([html.H3(id=f"{P}-bar-t"), html.Div(id=f"{P}-bar-c", className="cap")]),
                            period_switch(P)], className="barhead"),
                  dcc.Graph(id=f"{P}-bar", config={"displayModeBar": False}, style={"height": "430px"})],
                 className="card c5"),
    ], className="grid"),

    html.Div([
        html.Div([html.H3(id=f"{P}-chg-t"), html.Div(id=f"{P}-chg-c", className="cap"),
                  dcc.Graph(id=f"{P}-chg", config={"displayModeBar": False}, style={"height": "380px"})],
                 className="card c5"),
        html.Div([html.H3(id=f"{P}-tree-t"), html.Div(id=f"{P}-tree-c", className="cap"),
                  dcc.Graph(id=f"{P}-tree", config={"displayModeBar": False}, style={"height": "380px"})],
                 className="card c7"),
    ], className="grid"),

    html.Div([html.Div([html.Div([html.Div([html.H3(id=f"{P}-hist-t"), html.Div(id=f"{P}-hist-c", className="cap")]),
                                  range_switch(P)], className="barhead"),
                        dcc.Graph(id=f"{P}-hist", config={"displayModeBar": False, "doubleClick": False},
                                  style={"height": "300px"})],
                       className="card c12")], className="grid"),

    html.Div([html.Div([
        html.Div([html.Div([html.H3(id=f"{P}-tb-t"), html.Div(id=f"{P}-tb-c", className="cap")], style={"flex": 1}),
                  html.Div([table_tools(f"{P}-tb", "Find a place…")], className="tblhead-r")], className="cardhead"),
        dash_table.DataTable(
            id=f"{P}-tb", sort_action="native", page_size=10, page_action="native", cell_selectable=True,
            columns=R_COLS,
            style_as_list_view=True, style_table={"overflowX": "auto"},
            style_header={"fontWeight": 700, "fontSize": "12px", "textTransform": "uppercase", "letterSpacing": ".6px"},
            style_cell={"fontFamily": "Inter, system-ui, sans-serif", "fontSize": "14px", "padding": "9px 12px", "textAlign": "left"},
            style_cell_conditional=[{"if": {"column_id": c}, "textAlign": "right"} for c in ("rent", "each", "ryoy", "r5", "n")]
                                   + [{"if": {"column_id": "badge"}, "fontSize": "12.5px", "whiteSpace": "nowrap", "color": "#6B7488"}],
            style_header_conditional=[{"if": {"column_id": c}, "textAlign": "right"} for c in ("rent", "each", "ryoy", "r5", "n")],
            style_data_conditional=TB_STYLE),
    ], className="card c12 places")], className="grid"),

    html.Div("Typical rent = Zillow Observed Rent Index (ZORI): the average asking rent of homes and apartments in the "
             "middle third of the market (35th–65th percentile). State, county and U.S. figures are the median across their ZIP codes. "
             "Monthly data from January 2015: rent data covers about 2,000 ZIPs in 2015 growing to about 8,300 in 2026; "
             "state figures need at least 5 ZIPs. "
             "Changes compare the same ZIP codes with the same month a year (or 5 years) earlier, so ZIPs joining the data don't distort them. "
             "For how rent compares with buying, see the Rent vs. Buy page.", className="foot"),
])

register_drill(P, META, [f"{P}-map", f"{P}-bar", f"{P}-tree"], map_up=True)
SEL = [Input(f"{P}-state", "value"), Input(f"{P}-county", "value"), Input(f"{P}-zip", "value"), Input(f"{P}-year", "value")]


def pct(v):
    return "n/a" if v is None or pd.isna(v) else f"{'+' if v >= 0 else '−'}{abs(v):.1f}%"


def summary(state, county, zipc, t):
    """Median rent, same-ZIP changes and ZIP count for the selection in month t."""
    lv = level(state, county, zipc)
    if lv in ("us", "state"):
        r = agg[(agg.State == state) & (agg.year == t)]
        if r.empty: return None
        r = r.iloc[0]
        d = rm[(rm.year == t) & ((rm.State == state) if state != "US" else True)]
        return dict(rent=r.rent, n=int(r.n), ryoy=r.ryoy, r5=d.r5.median(), ok=r.n >= MIN_N)
    d = mrows(state, county, zipc, t)
    if d.empty: return None
    return dict(rent=d.rent.median(), n=len(d), ryoy=d.ryoy.median(), r5=d.r5.median(), ok=True)


@lru_cache(maxsize=96)
def rent_series(state, county=None, zipc=None):
    """Monthly rent for the long view. One ZIP: its own rent. Otherwise: the latest month's median rent, walked back
    with the median same-ZIP month-to-month change, so ZIPs joining the data later don't bend the line."""
    d = rm if state in (None, "US") else rm[rm.State == state]
    if county or zipc: d = d[d.zip.isin(zips_in(state, county, zipc))]
    if d.empty: return pd.DataFrame(columns=["rent", "yoy", "n"])
    if zipc:
        s = d.set_index("year").sort_index()
        return pd.DataFrame({"rent": s.rent, "yoy": s.ryoy, "n": 1})
    g = d.groupby("year").agg(med=("rent", "median"), yoy=("ryoy", "median"), mom=("mom", "median"),
                              n=("rent", "size")).sort_index()
    if state != "US" and not county: g = g[g.n >= MIN_N]
    if g.empty: return pd.DataFrame(columns=["rent", "yoy", "n"])
    idx = list(g.index)
    lvl = {idx[-1]: float(g.med.iloc[-1])}
    for t, prev in zip(reversed(idx[1:]), reversed(idx[:-1])):
        ch = g.loc[t, "mom"]                                 # chain back one month; after a gap, restart at the median
        lvl[prev] = lvl[t] / (1 + ch) if prev == t - 1 and pd.notna(ch) else float(g.med.loc[prev])
    return pd.DataFrame({"rent": pd.Series(lvl), "yoy": g.yoy, "n": g.n}).sort_index()


@callback(Output(f"{P}-slab", "children"), Input(f"{P}-year", "value"))
def slider_label(t):
    return ["Month: ", html.B(mlabel(t), className="slab-m")]


@lru_cache(maxsize=256)
def play_months(state, county=None, zipc=None):
    """Months with rent data for this area; the time-lapse plays only these (so it starts at the first one)."""
    d = rm if state in (None, "US") else rm[rm.State == state]
    if county or zipc: d = d[d.zip.isin(zips_in(state, county, zipc))]
    ts = sorted(int(t) for t in d.year.unique())
    return tuple(ts) or tuple(MONTHS)


def play_label(state, county, zipc):
    ts = play_months(state, county, zipc)
    return f"▶ Play {mlabel(ts[0])}–{mlabel(ts[-1])}" if len(ts) > 1 else f"Only {mlabel(ts[0])} data"


@callback(Output(f"{P}-play", "children"), Output(f"{P}-tick", "disabled"), Output(f"{P}-play", "disabled"),
          Input(f"{P}-play", "n_clicks"), Input(f"{P}-state", "value"), Input(f"{P}-county", "value"),
          Input(f"{P}-zip", "value"), State(f"{P}-tick", "disabled"))
def toggle(n, state, county, zipc, disabled):
    """Play / Pause. Changing the place stops playback and relabels the button with that place's months
    (greyed out when the place has only one month of data)."""
    one = len(play_months(state, county, zipc)) < 2
    if ctx.triggered_id != f"{P}-play" or not n or one: return play_label(state, county, zipc), True, one
    return ("⏸ Pause", False, False) if disabled else (play_label(state, county, zipc), True, False)


@callback(Output(f"{P}-year", "value"),
          Output(f"{P}-tick", "disabled", allow_duplicate=True), Output(f"{P}-play", "children", allow_duplicate=True),
          Input(f"{P}-tick", "n_intervals"), State(f"{P}-year", "value"),
          State(f"{P}-state", "value"), State(f"{P}-county", "value"), State(f"{P}-zip", "value"),
          prevent_initial_call=True)
def advance(_, t, state, county, zipc):
    """Step 3 months at a time through the months with data and stop on the latest. Starting from the end
    (or before the first month with data) jumps to the first month with data."""
    ts = play_months(state, county, zipc)
    if t >= ts[-1] or t < ts[0]:
        return ts[0], no_update, no_update
    nt = next((v for v in ts if v >= t + 3), ts[-1])
    if nt >= ts[-1]:
        return ts[-1], True, play_label(state, county, zipc)
    return nt, no_update, no_update


# what the rental market was doing, shown under the big month while the map plays (t = months since Jan 2015)
RENT_ERAS = [(61, "Before the pandemic"), (71, "Pandemic"), (91, "Rent surge"), (107, "Cooling off"),
             (10**6, "Slower growth")]                   # to Feb 2020 · Mar–Dec 2020 · 2021–Aug 2022 · to Dec 2023 · since
rent_era = lambda t: next(lab for end, lab in RENT_ERAS if t <= end)


@callback(Output(f"{P}-yearbig", "children"), Output(f"{P}-yearbig", "className"), *SEL,
          Input(f"{P}-tick", "disabled"))
def month_overlay(state, county, zipc, t, stopped):
    """Big month over the map, with the market era and the selected area's median rent that month."""
    s = rent_series(state, county, zipc)
    v = s.rent.get(t) if len(s) else None
    y1 = s.yoy.get(t) if len(s) else None
    sub = []
    if v is not None and pd.notna(v):
        sub.append(html.Div([html.Span(f"{money(v)}/mo"),
                             *([html.Span(f" {y1:+.1f}%", className="up" if y1 >= 0 else "down")]
                               if y1 is not None and pd.notna(y1) else [])], className="yb-val"))
    return ([html.Div(mlabel(t), className="yb-year"), html.Div(rent_era(int(t)), className="yb-era"), *sub],
            "yearbig ybm" + ("" if stopped else " playing"))


@lru_cache(maxsize=64)
def play_scale(state, county, zipc):
    """One colour range for every month of this level, so colours mean the same thing as the map plays."""
    lv = level(state, county, zipc)
    d = mrows(state, county, zipc, None, context=True)
    if d.empty: return None
    g = d.groupby(["year", "County" if lv == "state" else "zip"]).rent.median()
    return level_scale(g)


@callback(Output(f"{P}-story", "children"),
          Output(f"{P}-r-val", "children"), Output(f"{P}-r-sub", "children"),
          Output(f"{P}-ry-val", "children"), Output(f"{P}-ry-sub", "children"),
          Output(f"{P}-r5-val", "children"), Output(f"{P}-r5-sub", "children"),
          Output(f"{P}-top-val", "children"), Output(f"{P}-top-sub", "children"),
          Output(f"{P}-n-val", "children"), Output(f"{P}-n-sub", "children"),
          Output(f"{P}-r-lab", "children"), Output(f"{P}-top-lab", "children"), *SEL, Input(f"{P}-rm", "value"))
def bans(state, county, zipc, year, rm=1):
    rm = int(rm or 1)
    lv = level(state, county, zipc)
    name = place(state, county, zipc, META)
    lab = ban_label("What a month of rent costs" if rm == 1 else "Your share of rent", INFO_RENT)
    top_lab = ban_label("Rank in county" if lv == "zip" else f"Priciest {LEVEL_WORD[lv]}", TIP_RANK)
    s = summary(state, county, zipc, year)
    if s is None or not s["ok"]:
        n = 0 if s is None else s["n"]
        return (f"{name}, {mlabel(year)}: {'no' if not n else f'only {n}'} ZIP code(s) have rent data this month, too few for a reliable read. "
                "Try a later month or another area.", "n/a", "", "n/a", "", "n/a", "", "n/a", "", str(n), "", lab, top_lab)
    # compare with the level above
    up, upname = parent_of(state, county, zipc)
    tail = "."
    if up:
        ps = summary(*up, year)
        if ps and ps["ok"] and ps["rent"]:
            gap = (s["rent"] / ps["rent"] - 1) * 100
            tail = f", {abs(gap):.0f}% {'above' if gap > 0 else 'below'} {'the U.S.' if upname == 'All U.S.' else upname}."
    lead = "a typical month of rent is " if lv == "zip" else "the median monthly rent across its ZIP codes is "
    story = html.Span([f"{name}, {mlabel(year)}: {lead}", html.B(money(s["rent"])), tail])
    if rm > 1:                                         # roommate split: everyone's share
        story = html.Span([story, f" Split {rm} ways, that's ", html.B(f"{money(s['rent'] / rm)} each"), "."])
    # priciest child / rank of the ZIP
    g = kids(state, county, zipc, year)
    if lv == "us": g = g[g.n >= MIN_N]
    if lv == "zip":
        g = g.sort_values("rent", ascending=False).reset_index(drop=True)
        rk = g.index[g.key == zipc]
        top_v, top_s = (f"#{rk[0] + 1} of {len(g)}" if len(rk) else "n/a"), f"ZIP codes in {county} by rent"
    elif len(g):
        t = g.sort_values("rent").iloc[-1]; top_v, top_s = t.label, f"{money(t.rent)}/mo median"
    else:
        top_v, top_s = "n/a", ""
    what = "This ZIP code · average of mid-priced rentals" if lv == "zip" else "Across ZIP codes with rent data"
    r5 = s["r5"]
    r_val, r_sub = f"{money(s['rent'])}/mo", what
    if rm > 1:
        r_val, r_sub = f"{money(s['rent'] / rm)}/mo each", f"{money(s['rent'])}/mo total, split {rm} ways"
    return (story, r_val, r_sub,
            arrow(s["ryoy"]), "this ZIP code, vs same month last year" if lv == "zip" else "same ZIP codes, vs same month last year",
            arrow(r5) if not pd.isna(r5) else "n/a",
            ("this ZIP code" if lv == "zip" else "same ZIP codes") if not pd.isna(r5) else "needs 5 years of rent data",
            top_v, top_s, f"{s['n']:,}", "this ZIP" if lv == "zip" else f"with rent data in {mlabel(year)}", lab, top_lab)

@callback(Output(f"{P}-map", "figure"), Output(f"{P}-map-t", "children"), Output(f"{P}-map-c", "children"),
          Output(f"{P}-map-l", "children"), *SEL, Input(f"{P}-tick", "disabled"), Input(f"{P}-lbl", "value"),
          Input(f"{P}-rm", "value"), Input(f"{P}-cby", "value"))
def draw_map(state, county, zipc, year, stopped=True, labels="names", rm=1, cby="price"):
    fig, *rest = _draw_map(state, county, zipc, year, stopped, labels, int(rm or 1), cby or "price")
    if int(rm or 1) > 1 and labels == "values" and len(rest) > 1 and isinstance(rest[1], str):
        rest[1] += f" Price tags show each person's share, split {int(rm)} ways."
    if hasattr(fig, "update_layout"): fig.update_layout(uirevision=f"{state}|{county}")   # keep zoom for this place
    return (fig, *rest)


RENT_CHG_PLAY = 12        # while playing, the change map keeps one ±12% range


def _draw_map(state, county, zipc, year, stopped=True, labels="names", rm=1, cby="price"):
    vals, chg = labels == "values", cby == "change"
    each = (lambda v: short_money(v / rm)) if rm > 1 else short_money          # value labels show each person's share
    lv = level(state, county, zipc)
    when = mlabel(year)
    cbar = dict(title=dict(text="1-yr change" if chg else "Monthly rent", font=dict(size=11)), thickness=10, len=0.5,
                outlinewidth=0, y=1, yanchor="top",    # top half of the right edge: the big month sits below it
                tickvals=[1000, 1500, 2000, 2500, 3000, 3500], ticktext=["$1K", "$1.5K", "$2K", "$2.5K", "$3K", "$3.5K+"])
    many = lv in ("us", "state")                       # each shape is many ZIPs (at county / ZIP level it is one ZIP)
    hover = ("<b>%{customdata[1]}</b><br>Monthly rent: %{customdata[2]}/mo<br>Change vs last year: %{customdata[3]}"
             + ("<br>ZIP codes: %{customdata[4]}" if many else "")
             + (f"<br>Each, split {rm} ways: %{{customdata[5]}}/mo" if rm > 1 else "") + "<extra></extra>")
    pctxt = lambda s_: s_.map(lambda v: "" if pd.isna(v) else f"{v:+.1f}%")
    what = "Change in rent vs the same month a year earlier (green = rising, red = falling)"
    if lv == "us":
        d = agg[(agg.year == year) & (agg.State != "US")].copy()
        if chg:
            d["z"] = d.ryoy.where(d.n >= MIN_N)
            sc = change_scale(d.z, RENT_CHG_PLAY if not stopped else None)
            scale, vt = CHG_COLORS, (pctxt(d.z) if vals else None)
        else:
            d["z"] = d.rent.where(d.n >= MIN_N)
            # stopped: stretch the colours to this month's states; playing: one range for every month
            fixed = (1000, 3500, cbar["tickvals"], cbar["ticktext"])
            sc = fixed if not stopped else (level_scale(d.z) or fixed)
            scale, vt = RENT_SCALE, (d.z.map(each) if vals else None)
        fig = go.Figure(go.Choropleth(
            locations=d.State, z=d.z, locationmode="USA-states", colorscale=scale, zmin=sc[0], zmax=sc[1],
            marker_line_color="white", marker_line_width=1,
            customdata=np.stack([d.State, d.State.map(STATE_NAMES), d.rent.map(money), d.ryoy.map(pct), d.n,
                                 (d.rent / rm).map(money)], axis=-1),
            hovertemplate=hover, colorbar=scaled_colorbar(cbar, sc)))
        state_labels(fig, d.State, d.z, sc[0], sc[1], vtexts=vt, div=chg)
        fig.update_geos(scope="usa", bgcolor="rgba(0,0,0,0)", showlakes=False, showland=False, landcolor="rgba(0,0,0,0)")
        fig.update_layout(**base_layout(margin=dict(l=0, r=0, t=0, b=0)))
        return (fig, f"{'Rent change' if chg else 'Rent'} by state, {when}",
                (what + " by state." if chg else "Median monthly rent across each state's ZIP codes.") + " Click a state to see its counties.",
                "Grey = fewer than 5 ZIPs with rent data")
    g = kids(state, county, zipc, year)
    if g.empty: return empty_fig("No rent data here this month 🌾 Maybe it's all farmland", 400), "Rent", "", ""
    custom = np.stack([g.key, g.label, g.rent.map(money), g.ryoy.map(pct), g.n, (g.rent / rm).map(money)], axis=-1)
    if chg:
        sc = change_scale(g.ryoy, RENT_CHG_PLAY if not stopped else None)
        fig = point_map(g, g.ryoy, CHG_COLORS, sc[0], sc[1], custom, hover, scaled_colorbar(cbar, sc), lv, zipc,
                        vtexts=pctxt(g.ryoy).tolist() if vals else None, div=True)
    else:
        sc = level_scale(g.rent)                       # colours stretch to this level's lowest / highest rent
        if not stopped:                                # playing: keep one range for all months
            sc = play_scale(state, county, zipc) or sc
        fig = point_map(g, g.rent, RENT_SCALE, sc[0], sc[1], custom, hover,
                        scaled_colorbar(cbar, sc), lv, zipc, vtexts=g.rent.map(each).tolist() if vals else None)
    fig.update_traces(colorbar=dict(len=0.5, y=1, yanchor="top"), selector=dict(type="choropleth"))
    fig.update_traces(marker_colorbar=dict(len=0.5, y=1, yanchor="top"), selector=dict(type="scattergeo"))
    noun = "Rent change" if chg else "Rent"
    if lv == "state":
        return (fig, f"{noun} by county in {STATE_NAMES[state]}, {when}",
                (what + " by county." if chg else "Median monthly rent across each county's ZIP codes.") +
                (" Dark grey" if chg else " Grey") + " = no ZIP codes with rent data. Click a county to see its ZIP codes, or use ⟲ Back to return.", "")
    n = len(g)
    return (fig, f"{noun} by ZIP code in {county}, {when}",
            (what + "." if chg else "Typical monthly rent in each ZIP code (Zillow: average of mid-priced rentals).") +
            f" Showing the {n} ZIP code{'s' if n != 1 else ''} in {county} with rent data; the shaded outline is the rest of the county."
            " Click a ZIP code to focus on it.", "")

@callback(Output(f"{P}-bar", "figure"), Output(f"{P}-bar-t", "children"), Output(f"{P}-bar-c", "children"), *SEL,
          Input(f"{P}-bper", "value"))
def draw_bar(state, county, zipc, year, per="1"):
    """Areas one level down ranked by how fast rent changed (1 or 5 years), with the parent's own change."""
    five = str(per) == "5"
    lv = level(state, county, zipc)
    g = kids(state, county, zipc, year)
    if lv == "us" and len(g): g = g[g.n >= MIN_N]
    col = "r5" if five else "ryoy"
    if col not in g: g = g.assign(**{col: np.nan})
    words = LEVEL_WORDS[lv]
    period = "the same month 5 years earlier" if five else "the same month a year earlier"
    title = f"Biggest rent changes by {LEVEL_WORD[lv]}, {mlabel(year)}"
    sm = summary(state if lv != "us" else "US", county, None, year)
    ref = (sm["r5"] if five else sm["ryoy"]) if sm else np.nan
    ref_name = "All U.S." if lv == "us" else STATE_NAMES[state] if lv == "state" else county
    have = g[col].notna().sum()
    missing = g[g[col].isna()]
    shown = (f"the 8 fastest-rising {words} (green) and the 8 slowest-rising (gold) or falling (red)"
             if have > 16 else f"every {LEVEL_WORD[lv]} with data, fastest-rising first (green = up, red = down)")
    has_ref = ref is not None and not pd.isna(ref)
    ref_cap, ref_tip = ref_line_text(ref_name, float(ref), period) if has_ref else ("", None)
    cap = f"Change vs {period}: {shown}." + ref_cap
    if have == 0:
        cap = f"Change vs {period}: none of the {len(g)} {words} here have {'rent data'} from {'5 years' if five else 'a year'} earlier yet."
    elif len(missing) and have <= 16:
        names = ", ".join(missing.key.astype(str).head(3)) + ("…" if len(missing) > 3 else "")
        cap += f" Showing {have} of {len(g)} {words}; {names} {'has' if len(missing) == 1 else 'have'} no rent data from {'5 years' if five else 'a year'} earlier."
    cap += " Click a bar to drill in." if lv != "zip" else " The outlined bar is the selected ZIP."
    fig = change_bar(g, col, lambda d: d.rent.map(money) + "/mo", "Monthly rent", zipc, ref=ref, ref_name=ref_name,
                     period="5 years earlier" if five else "last year", show_n=lv in ("us", "state")) if len(g) else None
    title = ban_label(title, ref_tip)                   # (i) next to the title explains the dashed line
    if fig is None: return empty_fig(f"Needs {'5 years' if five else '13 months'} of rent data to show changes ⏳"), title, cap
    return fig, title, cap


def where_name(state, county, zipc):
    lv = level(state, county, zipc)
    return {"us": "the U.S.", "state": STATE_NAMES.get(state, state), "county": county, "zip": f"ZIP {zipc}"}[lv]


def vs_avg(v, avg):
    return "close to" if abs(v - avg) < 0.5 else "well above" if v - avg > 3 else "above" if v > avg else \
           "well below" if avg - v > 3 else "below"


@callback(Output(f"{P}-chg", "figure"), Output(f"{P}-chg-t", "children"), Output(f"{P}-chg-c", "children"), *SEL)
def draw_change(state, county, zipc, year):
    lv = level(state, county, zipc)
    title = f"Rent change vs a year earlier in {where_name(state, county, zipc)}"
    d = rent_series(state, county, zipc).dropna(subset=["yoy"])
    cap = ("Each month's rent compared with the same month a year earlier" +
           (" (median across the same ZIP codes)." if lv != "zip" else ".") +
           " Green = rising, red = falling. The dashed red line is the slider month.")
    if d.empty: return empty_fig("Needs at least 13 months of rent data ⏳", 330), title, cap
    x = [mdate(t) for t in d.index]
    nm = where_name(state, county, zipc).replace("the U.S.", "All U.S.")
    v = d.yoy.astype(float)
    fig = go.Figure()
    # filled area: green above 0%, red below (two fills of the same line, clipped at zero)
    fig.add_trace(go.Scatter(x=x, y=v.clip(lower=0), mode="lines", line=dict(width=0), fill="tozeroy",
                             fillcolor="rgba(18,135,122,.55)", hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(x=x, y=v.clip(upper=0), mode="lines", line=dict(width=0), fill="tozeroy",
                             fillcolor="rgba(204,63,38,.6)", hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(x=x, y=v, name=nm, mode="lines", line=dict(color=BUY, width=1.5),
                             hovertemplate=nm + ": %{y:+.1f}%<extra></extra>"))
    up, upname = parent_of(state, county, zipc)
    if up:
        u = rent_series(*up).dropna(subset=["yoy"])
        u = u[u.index >= d.index.min()]                # only the months this place has data for
        un = upname.split(",")[0]
        fig.add_trace(go.Scatter(x=[mdate(t) for t in u.index], y=u.yoy, name=un, mode="lines",
                                 line=dict(color="#AEB6C8", width=2, dash="dot"),
                                 hovertemplate=un + ": %{y:+.1f}%<extra></extra>"))
    lead = ""
    if len(d) >= 12:                                   # long-run average, like the home value chart
        avg, t0 = float(v.mean()), int(d.index.min())
        fig.add_hline(y=avg, line=dict(color="#8A93A8", dash="dash", width=1.5))
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="lines", name=f"Avg since {mlabel(t0)}: {avg:+.1f}%",
                                 line=dict(color="#8A93A8", dash="dash", width=1.5), hoverinfo="skip"))
        cap += f" The grey dashed line is the average since {mlabel(t0)}."
        if year in d.index:
            cur = float(d.yoy.loc[year])
            lead = f"{mlabel(year)}: {cur:+.1f}% vs a year earlier, {vs_avg(cur, avg)} the {avg:+.1f}% average. ".replace("-", "−")
    if lv in ("state", "county") and year in d.index:
        n = int(d.n.loc[year] or 0)
        if 0 < n < 8: cap += f" Based on {n} ZIP code{'s' if n != 1 else ''}, so it swings more than larger areas."
    fig.add_vline(x=mdate(year).timestamp() * 1000, line=dict(color=RENT, dash="dash", width=1.5))
    fig.update_layout(**base_layout(margin=dict(l=10, r=10, t=6, b=10), legend=dict(orientation="h", y=1.1, x=0),
        hovermode="x unified",
        yaxis=dict(ticksuffix="%", gridcolor="#EFEAE0", zeroline=True, zerolinecolor="#BBB"),
        xaxis=dict(gridcolor="#EFEAE0", dtick="M12", tickformat="%Y", hoverformat="%b %Y")))
    return fig, title, ([html.B(lead), cap] if lead else cap)


# green = rent went up, red = down (same colours as the change arrows on the cards)
CHANGE_SCALE = [[0, "#B83A22"], [0.25, "#E08A6F"], [0.5, "#F1EEE8"], [0.75, "#5FB5A8"], [1, "#0E7A6E"]]


@callback(Output(f"{P}-tree", "figure"), Output(f"{P}-tree-t", "children"), Output(f"{P}-tree-c", "children"), *SEL)
def draw_tree(state, county, zipc, year):
    """Treemap of the level's children for the slider month: box size = median rent, colour = change vs a year earlier."""
    lv = level(state, county, zipc)
    g = kids(state, county, zipc, year)
    if len(g):
        g = g.dropna(subset=["rent"])
        if lv == "us": g = g[g.n >= MIN_N]
    where = {"us": "", "state": f" in {STATE_NAMES.get(state, state)}", "county": f" in {county}", "zip": f" in {county}"}[lv]
    title = f"{ {'us': 'States', 'state': 'Counties'}.get(lv, 'ZIP codes') } by rent{where}, {mlabel(year)}"
    limit = 51 if lv == "us" else 40
    more = len(g) > limit
    if more: g = g.nlargest(limit, "rent")
    if zipc and zipc not in set(g.key):                      # keep the selected ZIP in view
        g = pd.concat([g, kids(state, county, zipc, year).query("key == @zipc")])
    kind = "typical" if lv in ("county", "zip") else "median"
    cap = (f"Box size = {kind} monthly rent; color = change vs the same month a year earlier (green up, red down)."
           + (f" Showing the {limit} priciest." if more else "")
           + (" Selected ZIP outlined." if zipc else " Click a box to drill in."))
    if g.empty: return empty_fig("Not enough rent data here 🌾 Maybe it's mostly farmland"), title, cap
    chg = g.ryoy.astype(float)
    m = float(np.clip(np.nanmax(np.abs(chg)) if chg.notna().any() else 5, 2, 20))   # symmetric range around 0
    arrow_txt = [("n/a" if pd.isna(v) else f"{'▲' if v >= 0 else '▼'} {abs(v):.1f}%") for v in chg]
    fig = go.Figure(go.Treemap(
        labels=g.label, parents=[""] * len(g), values=g.rent, ids=g.key,
        pathbar=dict(visible=False), root_color="rgba(0,0,0,0)", tiling=dict(pad=0), sort=True,
        marker=dict(colors=chg.fillna(0), colorscale=CHANGE_SCALE, cmin=-m, cmax=m, cmid=0,
                    line=dict(color="white", width=2), pad=dict(t=0, l=0, r=0, b=0), showscale=True,
                    colorbar=dict(title=dict(text="1-yr change", font=dict(size=11)), ticksuffix="%",
                                  thickness=10, len=0.8, outlinewidth=0, x=1.01)),
        customdata=np.stack([g.key, g.rent.map(money), arrow_txt, g.n], axis=-1),
        texttemplate="<b>%{label}</b><br>%{customdata[1]}/mo<br>%{customdata[2]}", textfont=dict(size=12),
        hovertemplate=("<b>%{label}</b><br>" + kind.capitalize() + " rent: %{customdata[1]}/mo<br>"
                       "Change vs last year: %{customdata[2]}<br>ZIP codes: %{customdata[3]}<extra></extra>")))
    if zipc and (g.key == zipc).any():          # outline the selected ZIP
        fig.data[0].marker.line = dict(color=[INK if k == zipc else "white" for k in g.key],
                                       width=[4 if k == zipc else 2 for k in g.key])
    fig.update_layout(**base_layout(margin=dict(l=0, r=0, t=0, b=0)))
    return fig, title, cap


def rent_moments(d):
    """Key moments in a rent history: Jan 2020 (before the pandemic), the month rent grew fastest, and today."""
    if len(d) < 3: return [], ""
    pts = []
    now_t, now_v = int(d.index[-1]), float(d.rent.iloc[-1])
    base_t = 60                                          # Jan 2020
    if base_t in d.index and base_t != now_t:
        bv = float(d.rent.loc[base_t])
        pts.append((mdate(base_t), bv, "Jan 2020", "below"))
        summary_txt = f"Rent is {'up' if now_v >= bv else 'down'} {abs(now_v / bv - 1) * 100:.0f}% since January 2020."
    else:
        t0 = int(d.index[0]); v0 = float(d.rent.iloc[0])
        summary_txt = f"Rent is {'up' if now_v >= v0 else 'down'} {abs(now_v / v0 - 1) * 100:.0f}% since {mlabel(t0)}."
    yy = d.yoy.dropna()
    if len(yy):
        ft = int(yy.idxmax())
        if ft != now_t:
            pts.append((mdate(ft), float(d.rent.loc[ft]), f"Fastest: {yy.max():+.0f}% ({mlabel(ft)})", "above"))
    pts.append((mdate(now_t), now_v, f"Now {money(now_v)}", "above"))
    return pts, summary_txt


@callback(Output(f"{P}-hist", "figure"), Output(f"{P}-hist-t", "children"), Output(f"{P}-hist-c", "children"), *SEL,
          Input(f"{P}-hrng", "value"))
def draw_hist(state, county, zipc, year, rng="all"):
    lv = level(state, county, zipc)
    where = where_name(state, county, zipc)
    name = where.replace("the U.S.", "All U.S.")
    d = rent_series(state, county, zipc).dropna(subset=["rent"])
    title = f"Rent history in {where}"
    up, upname = parent_of(state, county, zipc)
    cap = (("This ZIP code's typical rent each month." if lv == "zip" else
            f"Median monthly rent across ZIP codes, tracking the same ZIPs month to month and ending at the "
            f"{mlabel(d.index.max()) if len(d) else ''} median.")
           + " The dashed red line is the slider month." + (f" The grey line is {upname.split(',')[0]}." if up else "")
           + " Drag across the chart to see the change between two months.")
    if d.empty: return empty_fig("No rent history here yet 🏚️", 330), title, cap
    # takeaway from the full history: latest rent and growth over up to 10 years
    t1 = int(d.index.max())
    yrs = 10 if t1 - d.index.min() >= 120 else 5 if t1 - d.index.min() >= 60 else max(1, (t1 - int(d.index.min())) // 12)
    base = d.rent.get(t1 - 12 * yrs, np.nan)
    lead = growth_line(mlabel(t1), float(d.rent.loc[t1]), base, yrs, "/mo")
    if rng not in (None, "all"):                       # 1Y / 5Y / 10Y window
        w = d[d.index >= t1 - 12 * int(rng)]
        if len(w) >= 2: d = w
    xs = [mdate(t) for t in d.index]
    fig = go.Figure()
    shown = [d.rent]
    if up:
        u = rent_series(*up).dropna(subset=["rent"])
        u = u[u.index >= d.index.min()]                # only the months this place has data for
        un = upname.split(",")[0]
        fig.add_trace(go.Scatter(x=[mdate(t) for t in u.index], y=u.rent, name=un, mode="lines",
                                 line=dict(color="#9AA3B5", width=2), hovertemplate=un + ": $%{y:,.0f}/mo<extra></extra>"))
        shown.append(u.rent)
    fig.add_trace(go.Scatter(x=xs, y=d.rent, name=name, mode="lines", line=dict(color="#E8A317", width=3),
                             hovertemplate=name + ": $%{y:,.0f}/mo<extra></extra>"))   # last trace = measured
    fig.add_vline(x=mdate(year).timestamp() * 1000, line=dict(color=RENT, dash="dash", width=1.5))
    fig.update_layout(**base_layout(margin=dict(l=10, r=10, t=30, b=10), hovermode="x unified", dragmode=False, showlegend=True,
        legend=dict(orientation="h", y=1.18, x=0), yaxis=dict(gridcolor="#EFEAE0", fixedrange=True, **money_axis(pd.concat(shown))),
        xaxis=dict(gridcolor="#EFEAE0", fixedrange=True, tickformat="%Y" if len(d) > 30 else "%b %Y",
                   dtick="M12" if len(d) > 30 else "M3", hoverformat="%b %Y")))
    return fig, title, ([html.B(lead), cap] if lead else cap)


@callback(Output(f"{P}-tb", "data"), Output(f"{P}-tb-t", "children"), Output(f"{P}-tb-c", "children"),
          Output(f"{P}-tb", "page_current"), Output(f"{P}-tb", "columns"), Output(f"{P}-tb", "style_data_conditional"),
          *SEL, Input(f"{P}-rm", "value"), Input(f"{P}-tb-q", "value"))
def rent_table(state, county, zipc, year, rm=1, q=None):
    rm = int(rm or 1)
    lv = level(state, county, zipc)
    g = kids(state, county, zipc, year)
    if lv == "us": g = g[g.n >= MIN_N]
    words = LEVEL_WORDS[lv]
    where = {"us": "", "state": f" in {STATE_NAMES.get(state, state)}", "county": f" in {county}", "zip": f" in {county}"}[lv]
    title = f"{ {'us': 'States', 'state': 'Counties'}.get(lv, 'ZIP codes') } by rent{where}, {mlabel(year)}"
    if g.empty: return [], title, "No rent data for this selection.", 0, R_COLS, TB_STYLE
    g = g.sort_values("rent", ascending=False)
    kind = "typical" if lv in ("county", "zip") else "median"
    out = pd.DataFrame({"name": g.label, "rent": g.rent.round(0), "each": (g.rent / rm).round(0),
                        "ryoy": g.ryoy / 100, "r5": (g.r5 / 100) if "r5" in g else np.nan, "n": g.n, "key": g.key})
    out["badge"] = badges(out.rent, out.ryoy)
    # columns that would be empty or say nothing here are hidden
    drop = set()
    if rm == 1: drop.add("each")
    if lv in ("county", "zip"): drop.add("n")                 # every row is a single ZIP code
    if not out.badge.astype(bool).any(): drop.add("badge")
    if out.r5.isna().all(): drop.add("r5")
    cols = [dict(c, name=f"Your share ({rm} people)") if c["id"] == "each" else c for c in R_COLS if c["id"] not in drop]
    shown = search_rows(out, q)
    found = f" · {len(shown)} match{'es' if len(shown) != 1 else ''} for “{q.strip()}”" if (q or "").strip() else ""
    cap = (f"{kind.capitalize()} monthly rent, {mlabel(year)} · {count_words(len(out), words, g.key)} · highest first{found}. "
           + (f"Your share = rent split {rm} ways. " if rm > 1 else "")
           + ("Click a row to open it. " if lv != "zip" else "Click a row to focus on that ZIP. ") + "Click a column name to sort.")
    return shown.to_dict("records"), title, cap, 0, cols, TB_STYLE + highlight_rule("key", zipc)


register_table_csv(f"{P}-tb", f"{P}-tb-t")


@callback(Output(f"{P}-state", "value", allow_duplicate=True), Output(f"{P}-county", "value", allow_duplicate=True),
          Output(f"{P}-zip", "value", allow_duplicate=True), Output(f"{P}-tb", "active_cell"),
          Input(f"{P}-tb", "active_cell"), State(f"{P}-tb", "derived_viewport_data"),
          State(f"{P}-state", "value"), State(f"{P}-county", "value"), State(f"{P}-zip", "value"), prevent_initial_call=True)
def table_click(cell, rows, state, county, zipc):
    """Clicking a row drills in, like clicking the map."""
    if not cell or not rows or cell["row"] >= len(rows): return no_update, no_update, no_update, None
    key = rows[cell["row"]].get("key")
    lv = level(state, county, zipc)
    if lv == "us" and key in STATE_NAMES: return key, None, None, None
    if lv == "state": return no_update, key, None, None
    if lv in ("county", "zip"): return no_update, no_update, (None if key == zipc else key), None
    return no_update, no_update, no_update, None


def preview(state, county=None, zipc=None):
    """Home page card: latest month's median rent and 1-year change."""
    s = summary(state, county, zipc, T_LAST)
    if not s or not s["ok"] or pd.isna(s["rent"]): return None
    return dict(val=f"{money(s['rent'])}/mo", chg=s["ryoy"], what=f"median rent · {mlabel(T_LAST)}")


PREVIEW[P] = preview



# sorting the table (clicking a column name) jumps back to page 1
clientside_callback("function(s) { return 0; }",
                    Output(f"{P}-tb", "page_current", allow_duplicate=True), Input(f"{P}-tb", "sort_by"), prevent_initial_call=True)
