from functools import lru_cache
import dash
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import clientside_callback, html, dcc, Input, Output, State, ctx, no_update, callback, dash_table
from dash.dash_table.Format import Format, Scheme, Sign, Symbol
from utils import *

dash.register_page(__name__, path="/home-value", name="Home Values", title="Zillow Housing Dashboard | Home Values")
HV_ACCENT = "#006AFF"          # every summary card on this page uses the page color (blue: Home Values)
P = "hv"
YEARS = sorted(hvs.year.unique())
LO, HI = np.log10(7e4), np.log10(9e5)
TICKS = [1e5, 2e5, 4e5, 8e5]

COVER = ("" if HV_FULL else
         " County and ZIP views currently cover Oct 2019 to 2026 and the ZIPs that also have rent data; run "
         "prep_drilldown.py with the raw Zillow files to extend them to every ZIP since 2000.")
AGGS = dict(value=("value", "median"), yoy=("yoy", "median"))

# county display names: our ZIP data's names where they exist, Zillow's official names for every other county
COUNTY_BY_FIPS = hvz.dropna(subset=["fips"]).drop_duplicates("fips").set_index("fips").County.to_dict()
EXTRA_COUNTIES = {}
if GEO_OK:
    _c = GEO_META[GEO_META.level == "county"]
    for f, nm, st in zip(_c.key, _c.name, _c.State):
        EXTRA_COUNTIES.setdefault(st, set()).add(COUNTY_BY_FIPS.get(f, nm))

PL_COLS = [{"name": "Name", "id": "name"}, {"name": "Where", "id": "where"}, {"name": "Badge", "id": "badge"},
                     {"name": "Typical home value", "id": "value", "type": "numeric",
                      "format": Format(precision=0, scheme=Scheme.fixed, group=True, symbol=Symbol.yes, symbol_prefix="$")},
                     {"name": "1-yr change", "id": "yoy", "type": "numeric",
                      "format": Format(precision=1, scheme=Scheme.percentage, sign=Sign.positive).nully("New")},
                     {"name": "5-yr change", "id": "g5", "type": "numeric",
                      "format": Format(precision=1, scheme=Scheme.percentage, sign=Sign.positive).nully("n/a")},
                     {"name": "ZIP codes", "id": "n", "type": "numeric"}]


def layout(place=None, **_):
    """place: opened from the home page search (?place=...)."""
    return html.Div([
    search_bar(P, place),
    hero(P, "theme-hv", ["Home ", html.Span("Values")],
         "How much does a typical home cost, who is priciest, and how fast have values moved since 2000? "
         "Pick a state, then a county and ZIP code, or click the map to drill in.",
         YEARS, [2000, 2005, 2010, 2015, 2020, 2026], 900, play=False),
    crumbs(P),
    html.Div(id=f"{P}-story", className="story"),
    html.Div([ban(P, "v", "What a typical home costs", HV_ACCENT, tip=INFO_HOME), ban(P, "y1", "Change vs last year", HV_ACCENT, tip=TIP_CHG1),
              ban(P, "y5", "Change vs 5 years ago", HV_ACCENT, tip=TIP_CHG5), ban(P, "top", "Price ranking", HV_ACCENT, tip=TIP_RANK),
              ban(P, "n", "ZIP codes analyzed", HV_ACCENT, tip=TIP_NZIP)], className="bans"),

    html.Div([
        html.Div([html.Div([html.Div([html.H3(id=f"{P}-map-t"), html.Div(id=f"{P}-map-c", className="cap")]),
                            html.Div([label_switch(P),
                                      html.Button(f"▶ Play Oct {YEARS[0]}–Oct {YEARS[-1]}", id=f"{P}-play", className="playbig",
                                                  n_clicks=0)], className="mapctl")],
                           className="maphead"),
                  map_tools(P),
                  html.Div([dcc.Graph(id=f"{P}-map", config={"displayModeBar": False}, style={"height": "400px"}),
                            html.Div(id=f"{P}-yearbig", className="yearbig")], className="mapwrap"),
                  dcc.Interval(id=f"{P}-tick", interval=900, disabled=True)],
                 className="card c7"),
        html.Div([html.Div([html.Div([html.H3(id=f"{P}-bar-t"), html.Div(id=f"{P}-bar-c", className="cap")]),
                            period_switch(P)], className="barhead"),
                  dcc.Graph(id=f"{P}-bar", config={"displayModeBar": False}, style={"height": "430px"})],
                 className="card c5"),
    ], className="grid"),

    html.Div([
        html.Div([html.H3(id=f"{P}-growth-t"), html.Div(id=f"{P}-growth-c", className="cap"),
                  dcc.Graph(id=f"{P}-growth", config={"displayModeBar": False}, style={"height": "380px"})],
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
        html.Div([html.Div([html.H3(id=f"{P}-pl-t"), html.Div(id=f"{P}-pl-c", className="cap")], style={"flex": 1}),
                  html.Div([table_tools(f"{P}-pl", "Find a place…"),
                            dcc.RadioItems(id=f"{P}-pl-kind", value="state", inline=True, className="seg",
                                           options=[{"label": "States", "value": "state"}])], className="tblhead-r")],
                 className="cardhead"),
        dash_table.DataTable(
            id=f"{P}-pl", sort_action="native", page_size=10, page_action="native", cell_selectable=True,
            columns=PL_COLS,
            style_as_list_view=True, style_table={"overflowX": "auto"},
            style_header={"fontWeight": 700, "fontSize": "12px", "textTransform": "uppercase", "letterSpacing": ".6px"},
            style_cell={"fontFamily": "Inter, system-ui, sans-serif", "fontSize": "14px", "padding": "9px 12px", "textAlign": "left"},
            style_cell_conditional=[{"if": {"column_id": c}, "textAlign": "right"} for c in ("value", "yoy", "g5", "n")]
                                   + [{"if": {"column_id": "badge"}, "fontSize": "12.5px", "whiteSpace": "nowrap", "color": "#6B7488"}],
            style_header_conditional=[{"if": {"column_id": c}, "textAlign": "right"} for c in ("value", "yoy", "g5", "n")],
        ),
    ], className="card c12 places")], className="grid"),
    html.Div(("Typical home value = Zillow Home Value Index (ZHVI): the average estimated value of homes in the middle "
              "third of the market (35th–65th percentile), not a median or a sale price. "
              "Data: ZHVI, all homes (single-family and condo), smoothed and seasonally adjusted. "
              "U.S., state, county, city and neighborhood values are Zillow's official figures for each area; "
              "ZIP-level views use each ZIP code's own value. Values are typical home values, not sales prices." + COVER)
             if GEO_OK else
             ("Data: Zillow Home Value Index (ZHVI), ZIP level, all 27,996 ZIP codes (monthly and quarterly files). "
              "Values shown are medians across ZIP codes of Zillow's typical home value (the average of each ZIP's mid-priced homes), not sale prices. Early years rest on fewer ZIPs." + COVER),
             className="foot"),
])

register_drill(P, hvz, [f"{P}-map", f"{P}-bar", f"{P}-tree"], extra_counties=EXTRA_COUNTIES, map_up=True)
SEL = [Input(f"{P}-state", "value"), Input(f"{P}-county", "value"), Input(f"{P}-zip", "value"), Input(f"{P}-year", "value")]


def vline(year):
    return pd.Timestamp(f"{year}-10-31").timestamp() * 1000


def geo_key(state, county=None, zipc=None):
    """(level, key) in Zillow's official geography data, or None (ZIP level / not covered)."""
    if not GEO_OK or zipc: return None
    if state == "US": k = ("us", "US")
    elif not county: k = ("state", state)
    else: k = ("county", county_fips(state, county))
    return k if k[1] and k in GEO_M.index else None


def zip_counts(state, county=None):
    """ZIP codes with a home value, per year, for the selection (used for the 'ZIP codes analyzed' card)."""
    if state == "US" or not county:
        return hvs[hvs.State == state].set_index("year").n
    return rows_in(hvz, state, county).groupby("year").size()


def series(state, county=None, zipc=None):
    """Yearly (October) value, YoY, 5-yr change and ZIP count. Official Zillow figures where available."""
    k = geo_key(state, county, zipc)
    if k:
        o = GEO_OCT[(GEO_OCT.level == k[0]) & (GEO_OCT.key == k[1])].set_index("year")[["value", "yoy", "g5"]]
        return o.join(zip_counts(state, county).rename("n"), how="left").fillna({"n": 0})
    if level(state, county, zipc) in ("us", "state"):
        return hvs[hvs.State == state].set_index("year")[["value", "yoy", "g5", "n"]].sort_index()
    d = rows_in(hvz, state, county, zipc)
    return d.groupby("year").agg(value=("value", "median"), yoy=("yoy", "median"), g5=("g5", "median"),
                                 n=("value", "size")).sort_index()


def kids(state, county, zipc, year):
    """Children of the selection with key, label, value, yoy, n (+ fips for counties)."""
    lv = level(state, county, zipc)
    if lv == "us" and GEO_OK:
        g = GEO_OCT[(GEO_OCT.level == "state") & (GEO_OCT.year == year)].copy()
        g["label"] = g.key.map(STATE_NAMES).fillna(g.name)
        n = hvs[hvs.year == year].set_index("State").n
        return g.assign(n=g.key.map(n).fillna(0).astype(int))
    if lv == "state" and GEO_OK:
        g = GEO_OCT[(GEO_OCT.level == "county") & (GEO_OCT.State == state) & (GEO_OCT.year == year)].copy()
        if g.empty:
            return pd.DataFrame(columns=["key", "label", "value", "yoy", "g5", "n", "fips", "State", "lat", "lon"])
        g["fips"] = g.key
        g["key"] = [COUNTY_BY_FIPS.get(f, nm) for f, nm in zip(g.fips, g.name)]
        g["label"] = g.key.str.replace(r" (County|Parish|Borough|Census Area|Municipality)$", "", regex=True)
        n = hvz[(hvz.year == year) & (hvz.State == state)].groupby("fips").size()
        return g.assign(n=g.fips.map(n).fillna(0).astype(int), State=state)
    if lv == "us":
        g = hvs[(hvs.year == year) & (hvs.State != "US") & (hvs.n >= MIN_N)].rename(columns={"State": "key"}).copy()
        g["label"] = g.key.map(STATE_NAMES)
        return g
    return children(hvz, state, county, zipc, year, AGGS)


@lru_cache(maxsize=256)
def play_years(state, county=None, zipc=None):
    """Years the map has any data for this area; the time-lapse plays only these (so it starts at the first one)."""
    lv = level(state, county, zipc)
    if lv == "us": return tuple(int(y) for y in YEARS)
    out = []
    for y in YEARS:
        y = int(y)
        if lv == "state": g = kids(state, county, zipc, y)
        elif lv == "county": g = children(hvz, state, county, zipc, y, AGGS)
        else: g = rows_in(hvz, state, county, zipc, y)            # one ZIP: its own value
        if len(g) and g.value.notna().any(): out.append(y)
    return tuple(out) or tuple(int(y) for y in YEARS)


def play_label(state, county, zipc):
    ys = play_years(state, county, zipc)
    return f"▶ Play Oct {ys[0]}–Oct {ys[-1]}" if len(ys) > 1 else f"Only Oct {ys[0]} data"


@callback(Output(f"{P}-play", "children"), Output(f"{P}-tick", "disabled"), Output(f"{P}-play", "disabled"),
          Input(f"{P}-play", "n_clicks"), Input(f"{P}-state", "value"), Input(f"{P}-county", "value"),
          Input(f"{P}-zip", "value"), State(f"{P}-tick", "disabled"))
def toggle(n, state, county, zipc, disabled):
    """Play / Pause. Changing the place stops playback and relabels the button with that place's years
    (greyed out when the place has only one year of data)."""
    one = len(play_years(state, county, zipc)) < 2
    if ctx.triggered_id != f"{P}-play" or not n or one: return play_label(state, county, zipc), True, one
    return ("⏸ Pause", False, False) if disabled else (play_label(state, county, zipc), True, False)


# what the housing market was doing, shown under the big year while the map plays
ERAS = [(2005, "Housing boom"), (2007, "Bubble peak"), (2011, "Housing crash"), (2019, "Recovery"),
        (2022, "Pandemic boom"), (9999, "High mortgage rates")]
era = lambda y: next(lab for end, lab in ERAS if y <= end)


@callback(Output(f"{P}-yearbig", "children"), Output(f"{P}-yearbig", "className"), *SEL,
          Input(f"{P}-tick", "disabled"))
def year_overlay(state, county, zipc, year, stopped):
    """Big year over the map, with the market era and the selected area's typical value that year."""
    s = series(state, county, zipc)
    v = s.value.get(year) if len(s) else None
    y1 = s.yoy.get(year) if len(s) else None
    sub = []
    if v is not None and pd.notna(v):
        sub.append(html.Div([html.Span(money(v)),
                             *([html.Span(f" {y1:+.1f}%", className="up" if y1 >= 0 else "down")]
                               if y1 is not None and pd.notna(y1) else [])], className="yb-val"))
    return ([html.Div(str(year), className="yb-year"), html.Div(era(int(year)), className="yb-era"), *sub],
            "yearbig" + ("" if stopped else " playing"))


@lru_cache(maxsize=64)
def play_scale(state, county, zipc):
    """One colour range for every year of this level, so colours mean the same thing as the map plays."""
    vals = []
    for y in {int(YEARS[0]), 2006, 2007, 2012, 2022, int(YEARS[-1])}:
        g = kids(state, county, zipc, y) if level(state, county, zipc) == "state" else children(hvz, state, county, zipc, y, AGGS)
        if len(g): vals.append(g.value)
    return level_scale(pd.concat(vals), log=True) if vals else None

@callback(Output(f"{P}-year", "value"),
          Output(f"{P}-tick", "disabled", allow_duplicate=True), Output(f"{P}-play", "children", allow_duplicate=True),
          Input(f"{P}-tick", "n_intervals"), State(f"{P}-year", "value"),
          State(f"{P}-state", "value"), State(f"{P}-county", "value"), State(f"{P}-zip", "value"),
          prevent_initial_call=True)
def advance(_, y, state, county, zipc):
    """Step to the next year with data; stop on the latest. Starting from the end (or before the first year with
    data) jumps to the first year with data."""
    ys = play_years(state, county, zipc)
    if y >= ys[-1] or y < ys[0]:
        return ys[0], no_update, no_update
    ny = next(v for v in ys if v > y)
    if ny >= ys[-1]:
        return ny, True, play_label(state, county, zipc)
    return ny, no_update, no_update

# ---- BANs
@callback(Output(f"{P}-story", "children"),
          Output(f"{P}-v-val", "children"), Output(f"{P}-v-sub", "children"),
          Output(f"{P}-y1-val", "children"), Output(f"{P}-y1-sub", "children"),
          Output(f"{P}-y5-val", "children"), Output(f"{P}-y5-sub", "children"),
          Output(f"{P}-top-val", "children"), Output(f"{P}-top-sub", "children"),
          Output(f"{P}-n-val", "children"), Output(f"{P}-n-sub", "children"), *SEL)
def bans(state, county, zipc, year):
    lv = level(state, county, zipc)
    name = place(state, county, zipc, hvz)
    sr = series(state, county, zipc)
    official = geo_key(state, county, zipc) is not None
    need = 0 if official else (MIN_N if lv in ("us", "state") else 1)
    if year not in sr.index or sr.loc[year, "n"] < need or pd.isna(sr.loc[year, "value"]):
        return (f"{name}, Oct {year}: no home values here for this year. Try a later year." ,
                "n/a", "", "n/a", "", "n/a", "", "n/a", "", "0", "")
    r = sr.loc[year]
    # compare with the level above
    up, upname = parent_of(state, county, zipc)
    tail = "."
    if up:
        ps = series(*up)
        if year in ps.index:
            gap = (r.value / ps.loc[year, "value"] - 1) * 100
            tail = f", {abs(gap):.0f}% {'above' if gap > 0 else 'below'} {'the U.S.' if upname == 'All U.S.' else upname}."
    what = "home in this ZIP code" if lv == "zip" else ("home" if official else "ZIP-code home")
    story = html.Span([f"{name}, Oct {year}: the typical {what} is worth ", html.B(money(r.value)), tail])
    # priciest child / rank
    if lv == "zip":
        g = kids(state, county, zipc, year).sort_values("value", ascending=False).reset_index(drop=True)
        rank = g.index[g.key == zipc]
        top_v, top_s, top_l = (f"#{rank[0] + 1} of {len(g)}" if len(rank) else "n/a"), f"ZIP codes in {county}", "Rank in county"
    else:
        g = kids(state, county, zipc, year)
        g = g if official or lv == "county" else g[g.n >= (3 if lv == "state" else 1)]
        top = g.sort_values("value").iloc[-1] if len(g) else None
        top_v = top.label if top is not None else "n/a"
        top_s = f"{money(top.value)} typical" if top is not None else ""
        top_l = f"Priciest {LEVEL_WORD[lv]}"
    g5 = r.g5
    sub = ("This ZIP code · average of mid-priced homes" if lv == "zip" else
           "Average of mid-priced homes (Zillow)" if official else "Median across ZIP codes")
    return (story, money(r.value), sub,
            arrow(r.yoy), "year over year",
            arrow(g5) if not pd.isna(g5) else "n/a", ("vs 5 years earlier" if official else "vs 5 years earlier (same ZIPs)") if not pd.isna(g5) else "needs 5 years of history",
            top_v, html.Span([html.B(top_l + ": "), top_s]) if top_s else top_l, f"{int(r.n or 0):,}",
            "this ZIP" if lv == "zip" else f"with a home value in {year}")

# ---- charts
@callback(Output(f"{P}-map", "figure"), Output(f"{P}-map-t", "children"), Output(f"{P}-map-c", "children"), *SEL,
          Input(f"{P}-tick", "disabled"), Input(f"{P}-lbl", "value"), Input(f"{P}-cby", "value"))
def draw_map(state, county, zipc, year, stopped=True, labels="names", cby="price"):
    fig, *rest = _draw_map(state, county, zipc, year, stopped, labels, cby or "price")
    if hasattr(fig, "update_layout"): fig.update_layout(uirevision=f"{state}|{county}")   # keep zoom for this place
    return (fig, *rest)


HV_CHG_PLAY = 15          # while playing, the change map keeps one ±15% range (the 2008-11 crash went past -20% in places)


def _draw_map(state, county, zipc, year, stopped=True, labels="names", cby="price"):
    vals, chg = labels == "values", cby == "change"
    lv = level(state, county, zipc)
    when = f"Oct {year}"
    cbar = dict(title=dict(text="1-yr change" if chg else "Typical value", font=dict(size=11)), thickness=10, len=0.5,
                outlinewidth=0, y=1, yanchor="top",    # top half of the right edge: the big year sits below it
                tickvals=np.log10(TICKS), ticktext=["$100K", "$200K", "$400K", "$800K+"])
    many = lv in ("us", "state")                       # each shape is many ZIPs (at county / ZIP level it is one ZIP)
    hover = ("<b>%{customdata[1]}</b><br>Typical home value: %{customdata[2]}<br>Change vs last year: %{customdata[3]:+.1f}%"
             + ("<br>ZIP codes: %{customdata[4]}" if many else "") + "<extra></extra>")
    pctxt = lambda s_: s_.map(lambda v: "" if pd.isna(v) else f"{v:+.1f}%")
    what = "Change in Zillow's typical home value vs a year earlier (green = rising, red = falling)" if chg else None
    if lv == "us":
        d = kids(state, county, zipc, year).copy()
        if chg:
            d["z"] = d.yoy if GEO_OK else d.yoy.where(d.n >= MIN_N)
            sc = change_scale(d.z, HV_CHG_PLAY if not stopped else None)
            scale, vt = CHG_COLORS, (pctxt(d.yoy) if vals else None)
        else:
            d["z"] = np.log10(d.value) if GEO_OK else np.log10(d.value.where(d.n >= MIN_N))
            # stopped: stretch the colours to this year's states; playing: one range for every year
            sc = (LO, HI, cbar["tickvals"], cbar["ticktext"]) if not stopped else (level_scale(d.value, log=True) or (LO, HI, cbar["tickvals"], cbar["ticktext"]))
            scale, vt = HV_SCALE, (d.value.map(short_money) if vals else None)
        fig = go.Figure(go.Choropleth(
            locations=d.key, z=d.z, locationmode="USA-states", colorscale=scale, zmin=sc[0], zmax=sc[1],
            marker_line_color="white", marker_line_width=1,
            customdata=np.stack([d.key, d.label, d.value.map(money), d.yoy.round(1).fillna(0), d.n], axis=-1),
            hovertemplate=hover, colorbar=scaled_colorbar(cbar, sc)))
        state_labels(fig, d.key, d.z, sc[0], sc[1], vtexts=vt, div=chg)
        fig.update_geos(scope="usa", bgcolor="rgba(0,0,0,0)", showlakes=False, showland=False, landcolor="rgba(0,0,0,0)")
        fig.update_layout(**base_layout(margin=dict(l=0, r=0, t=0, b=0)))
        title = f"Home value change by state, {when}" if chg else f"Home values by state, {when}"
        cap = (what + " by state." if chg else ("Zillow typical home value" if GEO_OK else "Median ZIP-level home value") + " by state.")
        return fig, title, cap + " Click a state to see its counties."
    g = kids(state, county, zipc, year) if lv == "state" else children(hvz, state, county, zipc, year, AGGS)
    if g.empty:
        msg = "No ZIP-level home values for this county yet" if lv != "state" else "No home values here for this year"
        return empty_fig(msg, 400), (f"Home values by ZIP code in {county}, {when}" if county else "Home values"), (
            "Zillow has a county-wide value here (see the charts below) but no ZIP codes in this dashboard's ZIP data." if lv != "state" else "")
    custom = np.stack([g.key, g.label, g.value.map(money), g.yoy.round(1).fillna(0), g.n], axis=-1)
    if chg:
        sc = change_scale(g.yoy, HV_CHG_PLAY if not stopped else None)
        fig = point_map(g, g.yoy, CHG_COLORS, sc[0], sc[1], custom, hover, scaled_colorbar(cbar, sc), lv, zipc,
                        vtexts=pctxt(g.yoy).tolist() if vals else None, div=True)
    else:
        sc = level_scale(g.value, log=True)            # colours stretch to this level's lowest / highest value
        if not stopped:                                # playing: keep one range for all years so colours are comparable
            sc = play_scale(state, county, zipc) or sc
        fig = point_map(g, np.log10(g.value), HV_SCALE, sc[0], sc[1], custom, hover,
                        scaled_colorbar(cbar, sc), lv, zipc, vtexts=g.value.map(short_money).tolist() if vals else None)
    # keep the legend in the top half so the big year below it doesn't cover it
    fig.update_traces(colorbar=dict(len=0.5, y=1, yanchor="top"), selector=dict(type="choropleth"))
    fig.update_traces(marker_colorbar=dict(len=0.5, y=1, yanchor="top"), selector=dict(type="scattergeo"))
    noun = "Home value change" if chg else "Home values"
    if lv == "state":
        return (fig, f"{noun} by county in {STATE_NAMES[state]}, {when}",
                ((what + " by county." if chg else "Zillow typical home value by county.") + (" Dark grey" if chg else " Grey") + " = no value this year." if GEO_OK else
                 "Median home value by county. Grey = no ZIP-level data this year.") +
                " Click a county to see its ZIP codes, or use ⟲ Back to return.")
    n = len(g)
    return (fig, f"{noun} by ZIP code in {county}, {when}",
            (what + "." if chg else "Typical home value in each ZIP code.") +
            f" Showing the {n} ZIP code{'s' if n != 1 else ''} in {county} with Zillow data; the shaded outline is the rest of the county."
            " Click a ZIP code to focus on it.")

@callback(Output(f"{P}-bar", "figure"), Output(f"{P}-bar-t", "children"), Output(f"{P}-bar-c", "children"), *SEL,
          Input(f"{P}-bper", "value"))
def draw_bar(state, county, zipc, year, per="1"):
    """Areas one level down ranked by how fast home values changed (1 or 5 years), with the parent's own change."""
    five = str(per) == "5"
    lv = level(state, county, zipc)
    g = kids(state, county, zipc, year).copy()
    if five and "g5" not in g:                         # ZIP codes: this October vs five Octobers earlier
        v5 = hvz[hvz.year == year - 5].drop_duplicates("zip").set_index("zip").value
        g["g5"] = (g.value / g.key.map(v5) - 1) * 100
    col = "g5" if five else "yoy"
    words = LEVEL_WORDS[lv]
    period = "5 years earlier" if five else "last year"
    title = f"Biggest home value changes by {LEVEL_WORD[lv]}, Oct {year}"
    # the parent area's own change (the U.S., the state, or the county the ZIP codes are in)
    pst, pco = (state, county) if lv != "zip" else (state, county)
    r = series(pst, pco, None)
    ref = (r.g5 if five else r.yoy).get(year, np.nan) if hasattr(r, "g5") and len(r) else np.nan
    ref_name = "All U.S." if lv == "us" else STATE_NAMES[state] if lv == "state" else county
    have = g[col].notna().sum()
    missing = g[g[col].isna()]
    shown = (f"the 8 fastest-rising {words} (green) and the 8 slowest-rising (gold) or falling (red)"
             if have > 16 else f"every {LEVEL_WORD[lv]} with data, fastest-rising first (green = up, red = down)")
    has_ref = ref is not None and not pd.isna(ref)
    ref_cap, ref_tip = ref_line_text(ref_name, float(ref), period) if has_ref else ("", None)
    cap = f"Change vs {period}: {shown}." + ref_cap
    if have == 0:
        cap = f"Change vs {period}: none of the {len(g)} {words} here have {'data'} from {'5 years' if five else 'a year'} earlier yet."
    elif len(missing) and have <= 16:
        names = ", ".join(missing.key.astype(str).head(3)) + ("…" if len(missing) > 3 else "")
        cap += f" Showing {have} of {len(g)} {words}; {names} {'has' if len(missing) == 1 else 'have'} no data from {'5 years' if five else 'a year'} earlier."
    cap += " Click a bar to drill in." if lv != "zip" else " The outlined bar is the selected ZIP."
    fig = change_bar(g, col, lambda d: d.value.map(money), "Typical home value", zipc, ref=ref, ref_name=ref_name,
                     period=period, show_n=lv in ("us", "state")) if len(g) else None
    title = ban_label(title, ref_tip)                   # (i) next to the title explains the dashed line
    if fig is None: return empty_fig(f"Needs {'6' if five else 'two'} years of data to show changes"), title, cap
    return fig, title, cap

def where_name(state, county, zipc):
    lv = level(state, county, zipc)
    return {"us": "the U.S.", "state": STATE_NAMES.get(state, state), "county": county, "zip": f"ZIP {zipc}"}[lv]


def vs_avg(v, avg):
    """'above' / 'below' / 'close to' the average, for the one-line takeaway."""
    return "close to" if abs(v - avg) < 0.5 else "well above" if v - avg > 3 else "above" if v > avg else \
           "well below" if avg - v > 3 else "below"


@callback(Output(f"{P}-growth", "figure"), Output(f"{P}-growth-t", "children"), Output(f"{P}-growth-c", "children"), *SEL)
def draw_growth(state, county, zipc, year):
    lv = level(state, county, zipc)
    title = f"Yearly home value change in {where_name(state, county, zipc)}"
    d = series(state, county, zipc).dropna(subset=["yoy"])
    official = bool(geo_key(state, county, zipc))
    if official:
        cap = "Change in Zillow's typical home value from one October to the next."
    elif lv == "zip":
        cap = "Change in this ZIP code's typical home value from one October to the next."
    else:
        cap = "Median change in ZIP-level home values from one October to the next."
    cap += " The outlined bar is the slider year."
    if d.empty: return empty_fig("Needs at least two years of data"), title, cap
    nm = where_name(state, county, zipc).replace("the U.S.", "All U.S.")
    x = pd.to_datetime([f"{int(y)}-10-01" for y in d.index])   # dates, so the hover reads "Oct 2016"
    fig = go.Figure(go.Bar(
        x=x, y=d.yoy, name=nm,
        marker=dict(color=[BUY if v >= 0 else RENT for v in d.yoy],
                    line=dict(color=[INK if y == year else "rgba(0,0,0,0)" for y in d.index],
                              width=[2.5 if y == year else 0 for y in d.index])),
        hovertemplate=nm + ": %{y:+.1f}%<extra></extra>"))
    up, upname = parent_of(state, county, zipc)
    if up:
        u = series(*up).dropna(subset=["yoy"])
        u = u[u.index >= d.index.min()]
        un = upname.split(",")[0]
        fig.add_trace(go.Scatter(x=pd.to_datetime([f"{int(y)}-10-01" for y in u.index]), y=u.yoy, name=un, mode="lines",
                                 line=dict(color="#AEB6C8", width=2, dash="dot"),          # light grey: visible in light and dark mode
                                 hovertemplate=un + ": %{y:+.1f}%<extra></extra>"))
    lead = ""
    if len(d) >= 3:                                   # long-run average, so unusually hot / cold years stand out
        avg, y0 = float(d.yoy.mean()), int(d.index.min())
        fig.add_hline(y=avg, line=dict(color="#8A93A8", dash="dash", width=1.5))
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="lines", name=f"Avg since {y0}: {avg:+.1f}%",   # legend entry
                                 line=dict(color="#8A93A8", dash="dash", width=1.5), hoverinfo="skip"))
        cap += f" The dashed line is the average yearly change since {y0}."
        if year in d.index:
            v = float(d.yoy.loc[year])
            lead = f"Oct {year}: {v:+.1f}%, {vs_avg(v, avg)} the {avg:+.1f}% average. ".replace("-", "−")
    if not official and lv in ("state", "county"):
        n = int(series(state, county, zipc).n.get(year, 0) or 0)
        if 0 < n < 8: cap += f" Based on {n} ZIP code{'s' if n != 1 else ''}, so it swings more than larger areas."
    fig.update_layout(**base_layout(margin=dict(l=10, r=10, t=6, b=10), bargap=0.2, hovermode="x unified",
        legend=dict(orientation="h", y=1.1, x=0),
        yaxis=dict(ticksuffix="%", gridcolor="#EFEAE0", zeroline=True, zerolinecolor="#BBB"),
        xaxis=dict(gridcolor="#EFEAE0", hoverformat="%b %Y",
                   # year labels sit under their October bar (every year when few, every 5 years when many)
                   tickvals=[t for t, y in zip(x, d.index) if len(d) <= 10 or int(y) % 5 == 0],
                   ticktext=[str(int(y)) for y in d.index if len(d) <= 10 or int(y) % 5 == 0])))
    return fig, title, ([html.B(lead), cap] if lead else cap)

# change vs last year: red (falling) - neutral - green (rising)
CHANGE_SCALE = [[0, "#B83A22"], [0.25, "#E08A6F"], [0.5, "#F1EEE8"], [0.75, "#5FB5A8"], [1, "#0E7A6E"]]


@callback(Output(f"{P}-tree", "figure"), Output(f"{P}-tree-t", "children"), Output(f"{P}-tree-c", "children"), *SEL)
def draw_tree(state, county, zipc, year):
    """Treemap of the level's children: box size = typical home value, colour = change vs last year."""
    lv = level(state, county, zipc)
    g = kids(state, county, zipc, year)
    g = g.dropna(subset=["value"]) if len(g) else g
    where = {"us": "", "state": f" in {STATE_NAMES.get(state, state)}", "county": f" in {county}", "zip": f" in {county}"}[lv]
    title = f"{ {'us': 'States', 'state': 'Counties'}.get(lv, 'ZIP codes') } by home value{where}"
    limit = 51 if lv == "us" else 40
    more = len(g) > limit
    if more: g = g.nlargest(limit, "value")
    if zipc and zipc not in set(g.key):                      # keep the selected ZIP in view
        g = pd.concat([g, kids(state, county, zipc, year).query("key == @zipc")])
    cap = ("Box size = typical home value; color = change vs last year (green up, red down)."
           + (f" Showing the {limit} priciest." if more else "")
           + (" Selected ZIP outlined." if zipc else " Click a box to drill in."))
    if g.empty: return empty_fig("Not enough data here 🤷 Try a bigger area"), title, cap
    chg = g.yoy.astype(float)
    m = float(np.clip(np.nanmax(np.abs(chg)) if chg.notna().any() else 5, 2, 20))   # symmetric range around 0
    fig = go.Figure(go.Treemap(
        labels=g.label, parents=[""] * len(g), values=g.value, ids=g.key,
        pathbar=dict(visible=False), root_color="rgba(0,0,0,0)", tiling=dict(pad=0), sort=True,
        marker=dict(colors=chg.fillna(0), colorscale=CHANGE_SCALE, cmin=-m, cmax=m, cmid=0,
                    line=dict(color="white", width=2), pad=dict(t=0, l=0, r=0, b=0), showscale=True,
                    colorbar=dict(title=dict(text="1-yr change", font=dict(size=11)), ticksuffix="%",
                                  thickness=10, len=0.8, outlinewidth=0, x=1.01)),
        customdata=np.stack([g.key, g.value.map(money),
                             [("n/a" if pd.isna(v) else f"{'▲' if v >= 0 else '▼'} {abs(v):.1f}%") for v in chg]], axis=-1),
        texttemplate="<b>%{label}</b><br>%{customdata[1]}<br>%{customdata[2]}", textfont=dict(size=12),
        hovertemplate="<b>%{label}</b><br>Typical home value: %{customdata[1]}<br>Change vs last year: %{customdata[2]}<extra></extra>"))
    if zipc and (g.key == zipc).any():          # outline the selected ZIP
        fig.data[0].marker.line = dict(color=[INK if k == zipc else "white" for k in g.key],
                                       width=[4 if k == zipc else 2 for k in g.key])
    fig.update_layout(**base_layout(margin=dict(l=0, r=0, t=0, b=0)))
    return fig, title, cap

def long_series(state, county=None, zipc=None):
    """(x, y, continuous?) for the long view: Zillow's official monthly series where available."""
    k = geo_key(state, county, zipc)
    if k:
        s = GEO_M.loc[k].dropna()
        return s.index, s.values, True
    lv = level(state, county, zipc)
    if lv == "county" and hvc_q is not None:
        s = hvc_q[(hvc_q.State == state) & (hvc_q.County == county)].sort_values("date"); return s.date, s.value, True
    s = series(state, county, zipc)
    return pd.to_datetime([f"{y}-10-31" for y in s.index]), s.value, False

@callback(Output(f"{P}-hist", "figure"), Output(f"{P}-hist-t", "children"), Output(f"{P}-hist-c", "children"), *SEL,
          Input(f"{P}-hrng", "value"))
def draw_hist(state, county, zipc, year, rng="all"):
    lv = level(state, county, zipc)
    where = where_name(state, county, zipc)
    name = where.replace("the U.S.", "All U.S.")
    x, y, q = long_series(state, county, zipc)
    x, y = pd.to_datetime(pd.Series(list(x))), pd.Series(list(y), dtype="float64")
    yearly = not q                                     # ZIP codes (and a few counties): one point each October
    title = f"Home value history in {where}"
    up, upname = parent_of(state, county, zipc)
    cap = (("Zillow typical home value (average of mid-priced homes), monthly." if geo_key(state, county, zipc) else
            "Median across ZIP codes of Zillow's typical home value, quarterly." if q else
            ("This ZIP code's typical" if lv == "zip" else "Median across ZIP codes of the typical") + " home value each October.") +
           " The dashed red line follows the year slider." + (f" The grey line is {upname.split(',')[0]}." if up else "") +
           " Drag across the chart to see the change between two dates.")
    if len(x) == 0: return empty_fig("No home value history here yet 🏚️", 270), title, cap
    # takeaway from the full history: latest value and growth over up to 10 years
    span = min(10, (x.max() - x.min()).days / 365.25)
    yrs = 10 if span >= 10 else 5 if span >= 5 else max(1, int(round(span)))
    base = y[x <= x.max() - pd.DateOffset(years=yrs) + pd.Timedelta(days=20)]
    lead = growth_line(x.max().strftime("%b %Y"), y.iloc[-1], base.iloc[-1] if len(base) else np.nan, yrs)
    start = window_start(x, rng)                       # 1Y / 5Y / 10Y / All
    if start is not None:
        keep = x >= start - (pd.Timedelta(days=200) if yearly else pd.Timedelta(0))
        if keep.sum() >= 2: x, y = x[keep], y[keep]
    fig = go.Figure()
    shown = [y]
    if up:
        ux, uy, _ = long_series(*up)
        ux, uy = pd.to_datetime(pd.Series(list(ux))), pd.Series(list(uy), dtype="float64")
        keep = ux >= x.min(); ux, uy = ux[keep], uy[keep]
        un = upname.split(",")[0]
        fig.add_trace(go.Scatter(x=ux, y=uy, name=un, line=dict(color="#9AA3B5", width=2),
                                 hovertemplate=un + ": $%{y:,.0f}<extra></extra>"))
        shown.append(uy)
    fig.add_trace(go.Scatter(x=x, y=y, name=name, mode="lines+markers" if yearly else "lines",
                             line=dict(color="#006AFF", width=3),                  # Zillow blue
                             fill="tozeroy", fillcolor="rgba(0,106,255,.12)",
                             # yearly points: say which October the value is from (hover shows the nearest one)
                             hovertemplate=name + (" (Oct %{x|%Y})" if yearly else "") + ": $%{y:,.0f}<extra></extra>"))
    fig.add_vline(x=vline(year), line=dict(color=RENT, dash="dash", width=1.5))
    xa = dict(gridcolor="#EFEAE0", fixedrange=True, hoverformat="%b %Y")
    if yearly and len(x) <= 12:                        # year labels under the October points
        xa.update(tickvals=list(x), ticktext=[str(d.year) for d in x],
                  range=[x.min() - pd.Timedelta(days=75), x.max() + pd.Timedelta(days=75)])   # room for the end labels
    fig.update_layout(**base_layout(margin=dict(l=10, r=10, t=30, b=10), hovermode="x unified", dragmode=False,
        hoverdistance=-1 if yearly else 20, showlegend=True,
        legend=dict(orientation="h", y=1.18, x=0), yaxis=dict(gridcolor="#EFEAE0", fixedrange=True, **money_axis(pd.concat(shown))),
        xaxis=xa))
    return fig, title, ([html.B(lead), cap] if lead else cap)


# ---- places table: what it lists follows the drill level (first tab always matches the map)
TABS = {"us": [("state", "States"), ("metro", "Metros"), ("city", "Cities")],
        "state": [("county", "Counties"), ("city", "Cities")],
        "county": [("zip", "ZIP codes"), ("city", "Cities"), ("neighborhood", "Neighborhoods")],
        "zip": [("zip", "ZIP codes"), ("neighborhood", "Neighborhoods")]}
WORDS = {"state": "States", "metro": "Metros", "county": "Counties", "city": "Cities", "neighborhood": "Neighborhoods",
         "zip": "ZIP codes"}
PL_STYLE = [{"if": {"filter_query": "{yoy} > 0", "column_id": "yoy"}, "color": BUY, "fontWeight": 600},
            {"if": {"filter_query": "{yoy} < 0", "column_id": "yoy"}, "color": RENT, "fontWeight": 600},
            {"if": {"filter_query": "{g5} > 0", "column_id": "g5"}, "color": BUY, "fontWeight": 600},
            {"if": {"filter_query": "{g5} < 0", "column_id": "g5"}, "color": RENT, "fontWeight": 600}]


@callback(Output(f"{P}-pl-kind", "options"), Output(f"{P}-pl-kind", "value"),
          Input(f"{P}-state", "value"), Input(f"{P}-county", "value"), Input(f"{P}-zip", "value"),
          State(f"{P}-pl-kind", "value"))
def places_tabs(state, county, zipc, cur):
    tabs = TABS[level(state, county, zipc)]
    keys = [k for k, _ in tabs]
    return [{"label": lab, "value": k} for k, lab in tabs], (cur if cur in keys else keys[0])


def _official_rows(lvl_, year, state=None):
    """States / metros / counties from Zillow's official series for the table."""
    if not GEO_OK: return pd.DataFrame()
    d = GEO_OCT[(GEO_OCT.level == lvl_) & (GEO_OCT.year == year)].copy()
    if state: d = d[d.State == state]
    d["State"] = d.State.astype(str); d["name"] = d.name.astype(str)
    if lvl_ == "state":
        d["label"] = d.key.map(STATE_NAMES).fillna(d.name); d["where"] = ""; d["drill"] = d.key
    elif lvl_ == "metro":
        d["label"] = d.name.str.replace(r", [A-Z]{2}(-[A-Z]{2})*$", "", regex=True); d["where"] = d.State; d["drill"] = ""
    else:
        d["label"] = [COUNTY_BY_FIPS.get(f, nm) for f, nm in zip(d.key, d.name)]
        d["where"] = STATE_NAMES.get(state, state) if state else d.State; d["drill"] = d.label
    return d.sort_values("size")


@callback(Output(f"{P}-pl", "data"), Output(f"{P}-pl-t", "children"), Output(f"{P}-pl-c", "children"),
          Output(f"{P}-pl", "page_current"), Output(f"{P}-pl", "columns"), Output(f"{P}-pl", "style_data_conditional"),
          Input(f"{P}-pl-kind", "value"), *SEL, Input(f"{P}-pl-q", "value"))
def places_table(kind, state, county, zipc, year, q=None):
    lv = level(state, county, zipc)
    if kind not in dict(TABS[lv]): kind = TABS[lv][0][0]
    words = WORDS[kind]
    where_t = {"us": "", "state": f" in {STATE_NAMES.get(state, state)}", "county": f" in {county}", "zip": f" in {county}"}[lv]
    where_name = {"state": "Where", "metro": "State", "county": "State", "city": "County" if lv != "us" else "State",
                  "neighborhood": "City", "zip": "City"}[kind]
    base = [c for c in PL_COLS if c["id"] != "where"]     # always start from the full column set
    cols = base if kind in ("state", "county", "zip") else base[:1] + [{"name": where_name, "id": "where"}] + base[1:]
    note, click = "", ""
    title = lambda: f"{words} by home value{where_t}, Oct {year}"
    if kind in ("state", "metro", "county"):
        d = _official_rows(kind, year, state if kind == "county" else None)
        if d.empty: return [], title(), "No values for this year.", 0, cols, PL_STYLE
        out = pd.DataFrame({"name": d.label, "where": d["where"], "value": d.value.round(0),
                            "yoy": d.yoy / 100, "g5": d.g5 / 100, "drill": d.drill, "key": d.key})
        # ZIP codes behind each state / county (blank where Zillow's official county value isn't built from ZIP rows)
        if kind == "state":
            out["n"] = out.key.map(hvs[hvs.year == year].set_index("State").n)
        elif kind == "county":
            kc = kids(state, None, None, year)
            out["n"] = out.key.map(kc.dropna(subset=["fips"]).set_index("fips").n) if "fips" in kc else np.nan
            out["n"] = out.n.where(out.n > 0)
        if kind == "metro": out = out.head(100); note = "the 100 largest metros"
        click = {"state": "Click a state to open it. ", "county": "Click a county to open it. ", "metro": ""}[kind]
    elif kind == "zip":                                # the county's ZIP codes (same as the map at this level)
        g = kids(state, county, None, year)
        v5 = hvz[hvz.year == year - 5].drop_duplicates("zip").set_index("zip").value
        out = pd.DataFrame({"name": g.label, "where": g.City if "City" in g else "", "value": g.value.round(0),
                            "yoy": g.yoy / 100, "g5": (g.value / g.key.map(v5) - 1), "drill": g.key, "key": g.key})
        click = "Click a ZIP code to focus on it. "
    else:
        if PLACES is None:
            return [], title(), "Add Zillow's City and Neighborhood files and run prep_zillow_geo.py.", 0, cols, PL_STYLE
        d = PLACES[PLACES.level == kind]
        d = d.assign(City=d.City.astype(str), County=d.County.astype(str), State=d.State.astype(str))
        if lv == "us":
            d = d.nsmallest(60, "size"); note = "the 60 largest cities"
        elif lv == "state":
            d = d[d.State == state]
        elif lv == "county":
            d = d[(d.State == state) & (d.County == county)]
        else:
            city = hvz.loc[hvz.zip == zipc, "City"]
            city = city.iloc[0] if len(city) else None
            d = d[(d.State == state) & (d.City == city)] if city else d[(d.State == state) & (d.County == county)]
            if city: where_t = f" in {city}"
        y, p1, p5 = str(year), str(year - 1), str(year - 5)
        if y not in d.columns: return [], title(), "", 0, cols, PL_STYLE
        d = d.dropna(subset=[y]).sort_values("size")
        if len(d) > 500: d = d.head(500); note = note or f"the 500 largest {words.lower()}"
        # where: state only at U.S. level (a city can span several counties); county inside a state; city for neighborhoods
        wh = d.State if lv == "us" else (d.City if kind == "neighborhood" else d.County)
        out = pd.DataFrame({"name": d.name, "where": wh, "value": d[y].round(0),
                            "yoy": (d[y] / d[p1] - 1) if p1 in d else np.nan,
                            "g5": (d[y] / d[p5] - 1) if p5 in d else np.nan,
                            "drill": d.County if (kind == "city" and lv == "state") else ""})
        if kind == "city" and lv == "state": click = "Click a city to open its county. "
    out = out.sort_values("value", ascending=False)     # highest first, like the Rentals table
    if len(out): out["badge"] = badges(out.value, out.yoy)
    # hide columns that would be empty or say nothing here
    drop = set()
    if "where" in out and out["where"].astype(str).replace("", np.nan).dropna().nunique() <= 1: drop.add("where")
    if "n" not in out or out["n"].isna().all() or kind == "zip": drop.add("n")
    if "badge" not in out or not out.badge.astype(bool).any(): drop.add("badge")
    if out.get("g5") is None or out.g5.isna().all(): drop.add("g5")
    cols = [c for c in cols if c["id"] not in drop]
    count = note or count_words(len(out), words if kind == "zip" else words.lower(), out.get("name", []))
    shown = search_rows(out, q)
    found = f" · {len(shown)} match{'es' if len(shown) != 1 else ''} for “{q.strip()}”" if (q or "").strip() else ""
    blank_n = kind == "county" and "n" in out and out.n.isna().any() and "n" not in drop
    cap = (f"Typical home value (Zillow: average of mid-priced homes), October {year} · {count} · highest first{found}. "
           f"{click}Click a column name to sort."
           + (" A blank ZIP count means Zillow's county value isn't built from ZIP-level data." if blank_n else ""))
    if out.empty: cap = f"Zillow doesn't publish {words.lower()} values for this area."
    style = PL_STYLE + (highlight_rule("key", zipc) if kind == "zip" else [])
    return shown.to_dict("records"), title(), cap, 0, cols, style


register_table_csv(f"{P}-pl", f"{P}-pl-t")


@callback(Output(f"{P}-state", "value", allow_duplicate=True), Output(f"{P}-county", "value", allow_duplicate=True),
          Output(f"{P}-zip", "value", allow_duplicate=True), Output(f"{P}-pl", "active_cell"),
          Input(f"{P}-pl", "active_cell"), State(f"{P}-pl", "derived_viewport_data"), State(f"{P}-pl-kind", "value"),
          State(f"{P}-state", "value"), State(f"{P}-county", "value"), State(f"{P}-zip", "value"), prevent_initial_call=True)
def places_click(cell, rows, kind, state, county, zipc):
    """Clicking a state, county or ZIP row (or a city inside a state) drills in, like clicking the map."""
    if not cell or not rows or cell["row"] >= len(rows): return no_update, no_update, no_update, None
    target = rows[cell["row"]].get("drill")
    if not target: return no_update, no_update, no_update, None
    if kind == "state" and target in STATE_NAMES: return target, None, None, None
    if kind == "zip": return no_update, no_update, (None if target == zipc else target), None
    if kind in ("county", "city") and state != "US": return no_update, target, None, None
    return no_update, no_update, no_update, None


def preview(state, county=None, zipc=None):
    """Home page card: latest typical value and 1-year change."""
    s = series(state, county, zipc)
    y = int(YEARS[-1])
    if not len(s) or y not in s.index or pd.isna(s.value.get(y)): return None
    return dict(val=money(s.value[y]), chg=s.yoy.get(y), what=f"typical home value · Oct {y}")


PREVIEW[P] = preview



# sorting the table (clicking a column name) jumps back to page 1
clientside_callback("function(s) { return 0; }",
                    Output(f"{P}-pl", "page_current", allow_duplicate=True), Input(f"{P}-pl", "sort_by"), prevent_initial_call=True)
