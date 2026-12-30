const DAY_MILLISECONDS = 86_400_000;
const UNIT_SCALE = { mg: 1n, g: 1_000n, kg: 1_000_000n };
const GRAM_SCALE = 1_000_000_000n;

function calendarDay(value) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  const parsed = new Date(`${value}T00:00:00Z`);
  return Number.isFinite(parsed.valueOf()) && parsed.toISOString().slice(0, 10) === value ? parsed.valueOf() : null;
}

export function returnWindow({ paid, received, applied }) {
  const times = [paid, received, applied].map(calendarDay);
  if (times.includes(null)) return { status: 'review', reason: '请填写有效的付款日、签收日和申请日。' };
  const [purchase, delivery, request] = times;
  if (purchase > delivery || delivery > request) {
    return { status: 'review', reason: '日期顺序应为付款、签收、申请。' };
  }
  if (paid < '2026-01-01') {
    return { status: 'review', reason: '模拟资料未覆盖这笔付款日，需要核对更早的政策。' };
  }
  const current = paid >= '2026-10-01';
  const policy = current ? 'US-RET-V2' : 'US-RET-V1';
  const limit = current ? 45 : 30;
  const elapsed = (request - delivery) / DAY_MILLISECONDS;
  return { status: elapsed <= limit ? 'inside' : 'outside', policy, limit, elapsed };
}

function weight(text, unit) {
  if (!Object.hasOwn(UNIT_SCALE, unit)) return null;
  const match = /^([+-]?)(\d{1,9})(?:\.(\d{1,6}))?$/.exec(text.trim());
  if (!match) return null;
  const fraction = BigInt((match[3] ?? '').padEnd(6, '0'));
  const value = (BigInt(match[2]) * 1_000_000n + fraction) * UNIT_SCALE[unit];
  return match[1] === '-' ? -value : value;
}

function grams(value, scale = GRAM_SCALE) {
  const decimal = (value % scale).toString().padStart(scale.toString().length - 1, '0').replace(/0+$/, '');
  return `${value / scale}${decimal ? `.${decimal}` : ''}`;
}

export function compareWeights({ front, frontUnit, back, backUnit }) {
  const values = [weight(front, frontUnit), weight(back, backUnit)];
  if (values.includes(null)) {
    return { status: 'review', reason: '缺少可核实的双面重量。请提供两个读数，最多输入六位小数。' };
  }
  const [a, b] = values;
  const larger = a > b ? a : b;
  const smaller = a > b ? b : a;
  if (smaller <= 0n) return { status: 'reject', reason: '正面和背面标称重量均须大于零。' };
  const difference = larger - smaller;
  return {
    status: difference * 100n <= larger ? 'pass' : 'reject',
    difference: grams(difference),
    limit: grams(larger, GRAM_SCALE * 100n),
    front: grams(a),
    back: grams(b),
  };
}
