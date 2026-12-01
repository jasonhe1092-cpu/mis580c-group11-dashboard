"""Rent or Buy? - multi-page Dash dashboard on Zillow ZHVI (home values) and ZORI (rents).
Run locally:  python app.py        Deploy (Render):  gunicorn app:server
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dash
from dash import Dash, dcc, html, Input, Output

app = Dash(__name__, use_pages=True, title="Zillow Housing Dashboard")
server = app.server

NAV = [("/home-value", "Home Values"), ("/rent", "Rentals"), ("/compare", "Rent vs. Buy")]

app.layout = html.Div([
    dcc.Location(id="url"),
    html.Header(html.Div([
        dcc.Link([html.Span("Zillow", className="brand-z"), " Housing Dashboard"], href="/", className="brand"),
        html.Nav([*[dcc.Link(label, href=href, id=f"nav-{i}", className="navlink") for i, (href, label) in enumerate(NAV)],
                  html.Button("Dark mode", id="theme-btn", className="themebtn", n_clicks=0)], className="navlinks"),
    ], className="topbar-in"), className="topbar"),
    html.Div(dash.page_container, className="page"),
])

@app.callback([Output(f"nav-{i}", "className") for i in range(len(NAV))], Input("url", "pathname"))
def highlight(path):
    path = (path or "/").rstrip("/") or "/"
    return ["navlink active" if path == href else "navlink" for href, _ in NAV]

if __name__ == "__main__":
    app.run(debug=False, port=int(os.environ.get("PORT", 8050)))
