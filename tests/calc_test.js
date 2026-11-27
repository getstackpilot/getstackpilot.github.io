const assert = require('assert');
const { compute, describe, money } = require('../assets/calc.js');

// Prototype behavior: annual = sum of monthly x 12
let r = compute({ email: '10', pages: '20.50', courses: '0', checkout: '5', other: '' });
assert.strictEqual(r.monthly, 35.5);
assert.strictEqual(r.currentAnnual, 426);
assert.strictEqual(r.hasAlt, false);

// Invalid, negative and empty inputs count as zero
r = compute({ email: '-5', pages: 'abc', courses: '', checkout: undefined, other: 'NaN' });
assert.strictEqual(r.currentAnnual, 0);

// Cheaper alternative with migration cost: 40 -> 30 per month, 10h at 20 = 200, break-even 20 months
r = compute({ email: '40', altMonthly: '30', hours: '10', hourly: '20' });
assert.strictEqual(r.annualDifference, 120);
assert.strictEqual(r.migrationCost, 200);
assert.strictEqual(r.breakEvenMonths, 20);
assert.ok(describe(r).includes('20 months'));

// No migration cost and cheaper: immediate
r = compute({ email: '40', altMonthly: '30' });
assert.strictEqual(r.breakEvenMonths, 0);

// More expensive alternative: no break-even
r = compute({ email: '10', altMonthly: '30', hours: '5', hourly: '10' });
assert.strictEqual(r.breakEvenMonths, null);
assert.ok(describe(r).includes('more per year'));

// Same price
r = compute({ email: '30', altMonthly: '30', hours: '5', hourly: '10' });
assert.strictEqual(r.breakEvenMonths, null);
assert.ok(describe(r).includes('same'));

// Prompt shown until an alternative price is entered
assert.ok(describe(compute({ email: '5' })).includes('current pricing page'));

assert.strictEqual(money(1234.5), '$1,234.50');
console.log('calculator tests passed');
