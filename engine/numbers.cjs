'use strict';

// Align integer and one-decimal measurements without rounding source data.
function chartNumbers({highlight, values}) {
  const tenths = highlight && values.some(v => !Number.isInteger(v))
    && values.every(v => Number.isSafeInteger(v * 10));
  return {format: tenths ? '0.0' : 'General', label: v => tenths ? v.toFixed(1) : String(v)};
}
module.exports = {chartNumbers};
