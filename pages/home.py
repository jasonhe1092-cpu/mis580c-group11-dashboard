from urllib.parse import quote
import dash
from dash import html, dcc, Input, Output, State, ALL, ctx, no_update, callback
from utils import SEARCHERS, PREVIEW, STATE_NAMES, ac_item, snap, hvs, GEO_OCT

dash.register_page(__name__, path="/", name="Home", title="Zillow Housing Dashboard")

# key, page path, search prefix, icon, title, description, card style, illustration
CARDS = [
    ("hv", "/home-value", "hv", "⌂", "Home Values",
     "What homes cost and how prices have moved since 2000.", "choice-hv", "house.svg"),
    ("rent", "/rent", "rent", "▤", "Rentals",
     "Rents by state, county and ZIP code, and how fast they're rising.", "choice-rent", "apartment.svg"),
    ("cmp", "/compare", "cmp", "⇄", "Rent vs. Buy",
     "Is it cheaper to rent or to buy? See the total cost of each.", "choice-cmp", "compare.svg"),
]

STAT_CARDS = {"hv", "rent"}     # cards that show numbers (Rent vs. Buy shows none)

# one-click examples under the search box: (chip label, search query)
CHIPS = [("Binghamton", "Broome County, NY"), ("Manhattan", "New York County, NY"), ("Austin", "Travis County, TX"),
         ("Miami", "Miami-Dade County, FL"), ("Chicago", "Cook County, IL"), ("Los Angeles", "Los Angeles County, CA")]


def card(key, path, prefix, icon, title, text, cls, img):
    """One entry card. Its numbers and link follow the place searched above (U.S. by default)."""
    return dcc.Link(html.Div([
        html.Div([
            html.Div(icon, className="cicon"),
            html.H2(title),
            html.P(text),
            *([html.Div([html.Div(id=f"home-{key}-val", className="cval"),
                         html.Div(id=f"home-{key}-sub", className="csub")], className="cstat")]
              if key in STAT_CARDS else []),
            html.Div(id=f"home-{key}-cta", className="ccta"),
        ], className="cbody"),
        html.Img(src=dash.get_asset_url(img), className="cimg", alt=""),
    ], className=f"choice {cls}"), href=path, id=f"home-{key}-link", className="choicelink",
        refresh=True)                    # full load: the page reads ?place= reliably (in-app switching can drop the county)


# coverage numbers for the eyebrow and footer
_LAST = int(snap.year.max())
_NZIP = int(hvs[(hvs.State == "US") & (hvs.year == _LAST)].n.iloc[0])          # same count as the Home Values card
_NCTY = GEO_OCT[(GEO_OCT.level == "county") & (GEO_OCT.year == _LAST) & GEO_OCT.value.notna()].key.nunique()

layout = html.Div([
    html.Section(html.Div([
        html.Div(f"Housing market explorer · data through October {_LAST}", className="eyebrow"),
        html.H1("Zillow Housing Dashboard"),
        html.P("Search a place to see what homes cost, what rent costs, and whether renting or buying wins."),
        html.Div([
            html.Div([
                html.Span("⌕", className="sicon"),
                dcc.Input(id="home-q", type="text", value="", autoComplete="off", n_submit=0, className="sinput",
                          placeholder="Search a state, county, city, or ZIP code"),
                html.Button("✕", id="home-clear", className="hclear", n_clicks=0, title="Back to All U.S."),
                html.Button("Search", id="home-go", className="hgo", n_clicks=0),
            ], className="sbox"),
            html.Div(id="home-ac", className="aclist", style={"display": "none"}),
            html.Div([html.Span("Try", className="openlab"),
                      *[html.Button(lab, id={"type": "home-chip", "i": i}, className="hchip", n_clicks=0)
                        for i, (lab, _) in enumerate(CHIPS)]], className="chiprow"),
            html.Div(id="home-msg", className="homemsg"),
            dcc.Store(id="home-acdata", data=[]),
            dcc.Store(id="home-place", data=None),          # {"q": search text, "label": what the box shows}
        ], className="searchbar homesearch"),
    ], className="hhcopy"), className="homehero2"),

    html.Div([html.H2("Explore the dashboards", className="sechead"),
              html.Div([html.Div(id="home-showing", className="showtxt"),
                        html.Button("Back to All U.S.", id="home-clear2", className="showclear", n_clicks=0,
                                    style={"display": "none"})], className="showing")], className="secrow"),
    html.Div([card(*c) for c in CARDS], className="choices"),
    html.Footer([
        html.Div([html.Span(f"{_NZIP:,}", className="fnum"), html.Span("ZIP codes")], className="fstat"),
        html.Div([html.Span(f"{_NCTY:,}", className="fnum"), html.Span("counties")], className="fstat"),
        html.Div([html.Span("50 + DC", className="fnum"), html.Span("states")], className="fstat"),
        html.Div([html.Span("2000–" + str(_LAST), className="fnum"), html.Span("home value history")], className="fstat"),
        html.Div(["Data: Zillow Research (Zillow Home Value Index and Observed Rent Index). "
                  "Built with Python, Plotly and Dash for MIS 580C."], className="fsrc"),
    ], className="homefoot"),
], className="homewrap")


def hit_name(hit):
    """Short name for a resolved (state, county, zip)."""
    st, co, zp = hit
    if zp: return f"ZIP {zp}"
    if co: return f"{co}, {st}"
    return "All U.S." if st == "US" else STATE_NAMES.get(st, st)


# ---- search box: suggestions, picking one, Enter, chips, clear
@callback(Output("home-ac", "children"), Output("home-ac", "style"), Output("home-acdata", "data"),
          Input("home-q", "value"), State("home-place", "data"), prevent_initial_call=True)
def home_autocomplete(q, cur):
    """Suggestions from the Home Values data (it covers the most places)."""
    if not q or (cur and q == cur["label"]): return [], {"display": "none"}, []
    sug = SEARCHERS["hv"][0](q)
    if not sug: return [], {"display": "none"}, []
    items = [ac_item("home", i, k, lab, sub, q) for i, (k, lab, sub, _) in enumerate(sug)]
    items.append(html.Div("↑ ↓ to move · Enter or Tab to pick · Esc to close", className="achint"))
    return items, {"display": "block"}, [[lab, qq] for _, lab, _, qq in sug]


@callback(Output("home-place", "data"), Output("home-q", "value"), Output("home-msg", "children"),
          Output("home-ac", "style", allow_duplicate=True),
          Input({"type": "home-acx", "i": ALL}, "n_clicks"), Input({"type": "home-chip", "i": ALL}, "n_clicks"),
          Input("home-q", "n_submit"), Input("home-clear", "n_clicks"), Input("home-go", "n_clicks"),
          State("home-acdata", "data"), State("home-q", "value"), State("home-place", "data"),
          prevent_initial_call=True)
def home_choose(_ac, _chips, _enter, _clear, _go, acdata, text, cur):
    """Set the place the cards show: a suggestion, a chip, typed text + Enter, or ✕ for All U.S."""
    trig = ctx.triggered_id
    hide = {"display": "none"}
    if trig == "home-clear":
        return None, "", "", hide
    if isinstance(trig, dict):
        if not ctx.triggered[0]["value"]: return (no_update,) * 4
        i = trig["i"]
        if trig["type"] == "home-acx":
            if i >= len(acdata): return (no_update,) * 4
            lab, q = acdata[i]
        else:
            lab, q = CHIPS[i][1], CHIPS[i][1]
    else:                                                   # Enter or the Search button on typed text
        text = (text or "").strip()
        if not text: return None, "", "", hide
        if cur and text == cur["label"]: return (no_update,) * 4
        lab, q = text, text
    hit, miss = SEARCHERS["hv"][1](q)
    if not hit:
        msg = (miss[0] if miss else f"Couldn't find “{text}”.").replace(" in this page's data", "")
        opts = [o for o, _ in (miss[1] if miss else [])][:4]
        return no_update, no_update, [html.Span(msg)] + (
            [html.Span(" Did you mean: " + " · ".join(opts), className="homemsg-s")] if opts else []), hide
    return {"q": q, "label": lab}, lab, "", hide


# ---- the three cards follow the chosen place
OUTS = []
for k, *_ in CARDS:
    if k in STAT_CARDS: OUTS += [Output(f"home-{k}-val", "children"), Output(f"home-{k}-sub", "children")]
    OUTS += [Output(f"home-{k}-cta", "children"), Output(f"home-{k}-link", "href")]


@callback(Output("home-showing", "children"), Output("home-clear2", "style"), *OUTS, Input("home-place", "data"))
def home_cards(cur):
    q = cur["q"] if cur else "US"
    out, shown = [], None
    for key, path, prefix, *_ in CARDS:
        hit, _ = SEARCHERS[prefix][1](q)
        name = hit_name(hit) if hit else (cur["label"] if cur else "All U.S.")
        shown = shown or (hit_name(hit) if hit else None)
        if key not in STAT_CARDS:                           # link only
            out += [f"Open {name} →" if cur and hit else "Open dashboard →",
                    f"{path}?place={quote(q)}" if cur and hit else path]
            continue
        p = PREVIEW[prefix](*hit) if hit else None
        if not p:
            out += [html.Span("No data here", className="cnone"),
                    f"This dashboard has no data for {name}.", "Open dashboard →", path]
            continue
        if "win" in p:                                      # Rent vs. Buy verdict
            val = html.Span(p["val"], className=f"win-{p['win']}")
        else:
            chg = p.get("chg")
            val = [p["val"]] + ([html.Span([f" {'▲' if chg >= 0 else '▼'} {abs(chg):.1f}%",
                                            html.Span(" vs. last year", className="cchg-l")],
                                           className="cchg " + ("up" if chg >= 0 else "down"))]
                                if chg is not None and chg == chg else [])
        link = path if not cur else f"{path}?place={quote(q)}"
        out += [val, p["what"], f"Open {name} →" if cur else "Open dashboard →", link]
    head = ([html.Span("Showing "), html.B(shown or cur["label"])]
            if cur else [html.Span("Showing "), html.B("All U.S."), html.Span(" · search a place above to update the cards")])
    return (head, {} if cur else {"display": "none"}, *out)


@callback(Output("home-place", "data", allow_duplicate=True), Output("home-q", "value", allow_duplicate=True),
          Input("home-clear2", "n_clicks"), prevent_initial_call=True)
def home_clear2(n):
    return (None, "") if n else (no_update, no_update)
