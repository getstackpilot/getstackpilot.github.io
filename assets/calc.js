/* Stack cost calculator. All values stay in the browser. */
(function (root) {
  'use strict';
  function num(v) {
    var n = Number(v);
    return isFinite(n) && n > 0 ? n : 0;
  }
  function compute(v) {
    var monthly = num(v.email) + num(v.pages) + num(v.courses) + num(v.checkout) + num(v.other);
    var currentAnnual = monthly * 12;
    var altMonthly = num(v.altMonthly);
    var altAnnual = altMonthly * 12;
    var hasAlt = altMonthly > 0;
    var migrationCost = num(v.hours) * num(v.hourly);
    var monthlySaving = monthly - altMonthly;
    var annualDifference = currentAnnual - altAnnual;
    var breakEvenMonths = null;
    if (hasAlt) {
      if (migrationCost === 0 && monthlySaving >= 0) breakEvenMonths = 0;
      else if (monthlySaving > 0) breakEvenMonths = migrationCost / monthlySaving;
    }
    return {
      monthly: monthly,
      currentAnnual: currentAnnual,
      hasAlt: hasAlt,
      altAnnual: altAnnual,
      annualDifference: annualDifference,
      migrationCost: migrationCost,
      breakEvenMonths: breakEvenMonths
    };
  }
  function money(n) {
    return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(n);
  }
  function describe(r) {
    if (!r.hasAlt) return 'Enter the monthly price of the alternative from the provider’s current pricing page to compare.';
    if (r.annualDifference > 0) {
      if (r.breakEvenMonths === 0) return 'The alternative costs ' + money(r.annualDifference) + ' less per year, with no migration cost entered.';
      return 'The alternative costs ' + money(r.annualDifference) + ' less per year. Your one-time migration cost of ' + money(r.migrationCost) + ' is recovered in about ' + (Math.round(r.breakEvenMonths * 10) / 10) + ' months.';
    }
    if (r.annualDifference === 0) return 'The alternative costs the same per year, so switching saves nothing on price.';
    return 'The alternative costs ' + money(-r.annualDifference) + ' more per year. Switching would need to pay for itself through features or time saved.';
  }
  var api = { compute: compute, money: money, describe: describe };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  root.StackCalc = api;

  if (typeof document === 'undefined') return;
  document.addEventListener('DOMContentLoaded', function () {
    var form = document.getElementById('calc');
    if (!form) return;
    function val(name) { return form.elements[name] ? form.elements[name].value : ''; }
    function update() {
      var r = compute({
        email: val('email'), pages: val('pages'), courses: val('courses'), checkout: val('checkout'),
        other: val('other'), altMonthly: val('altMonthly'), hours: val('hours'), hourly: val('hourly')
      });
      document.getElementById('total').textContent = money(r.currentAnnual);
      document.getElementById('monthly').textContent = money(r.monthly);
      document.getElementById('migration').textContent = money(r.migrationCost);
      document.getElementById('verdict').textContent = describe(r);
    }
    form.addEventListener('input', update);
    form.addEventListener('submit', function (e) { e.preventDefault(); });
    update();
  });
})(typeof window !== 'undefined' ? window : this);
