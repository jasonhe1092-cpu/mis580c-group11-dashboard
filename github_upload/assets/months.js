// Slider tooltips for the Rentals page's month slider: 0 = Jan 2015, 1 = Feb 2015, ...
window.dccFunctions = window.dccFunctions || {};
window.dccFunctions.monthLabel = function (t) {
    var m = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    return m[t % 12] + " " + (2015 + Math.floor(t / 12));
};
