// Double-click on empty map space (outside every shape) = go up one level (ZIP -> county -> state -> U.S.).
// Double-clicks on a shape are ignored, so drilling in with a click still works normally.
(function () {
  var SHAPES = ".choroplethlocation, .point, .textpoint, path.js-line";
  document.addEventListener("dblclick", function (e) {
    var map = e.target.closest && e.target.closest("[id$='-map']");
    if (!map || e.target.closest(SHAPES)) return;
    var up = document.getElementById(map.id.replace(/-map$/, "") + "-up");
    if (up && up.style.display !== "none") { e.preventDefault(); up.click(); }
  }, true);
})();

// Dragging the map to pan it must not drill in when the mouse is released over a shape.
// If the pointer moved more than a few pixels between press and release, that release's click is dropped.
(function () {
  var DRAG_PX = 5, down = null;

  function guard(gd) {                                   // filter Plotly's click event for this graph
    if (!gd || gd.__dragGuard || typeof gd.emit !== "function") return;
    var emit = gd.emit;
    gd.emit = function (name) {
      if (name === "plotly_click" && gd.__wasDrag) return false;
      return emit.apply(this, arguments);
    };
    gd.__dragGuard = true;
  }

  document.addEventListener("mousedown", function (e) {
    var map = e.target.closest && e.target.closest("[id$='-map']");
    if (!map || e.button !== 0) return;
    var gd = map.querySelector(".js-plotly-plot");
    guard(gd);
    if (gd) gd.__wasDrag = false;
    down = { x: e.clientX, y: e.clientY, gd: gd };
  }, true);

  document.addEventListener("mousemove", function (e) {
    if (down && down.gd && Math.hypot(e.clientX - down.x, e.clientY - down.y) > DRAG_PX) down.gd.__wasDrag = true;
  }, true);

  document.addEventListener("mouseup", function () {
    if (!down) return;
    var gd = down.gd; down = null;
    // Plotly fires its click right after mouseup; clear the flag once that has happened
    if (gd && gd.__wasDrag) setTimeout(function () { gd.__wasDrag = false; }, 400);
  }, true);
})();
