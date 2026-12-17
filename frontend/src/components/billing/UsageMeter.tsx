type Props = {
  label: string;
  used: number;
  limit: number;
  /** Rendered next to the numbers, e.g. "tokens". */
  unit?: string;
};

function format(value: number): string {
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(value % 1_000_000 === 0 ? 0 : 1)}M`;
  if (value >= 1_000) return `${(value / 1_000).toFixed(value % 1_000 === 0 ? 0 : 1)}k`;
  return String(value);
}

export default function UsageMeter({ label, used, limit, unit }: Props) {
  const percent = limit > 0 ? Math.min(100, Math.round((used / limit) * 100)) : 0;
  const exhausted = limit > 0 && used >= limit;
  const barColour = exhausted ? "bg-rose-500" : percent >= 80 ? "bg-amber-400" : "bg-cyan-500";

  return (
    <div>
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-sm font-medium text-slate-300">{label}</span>
        <span className="text-xs tabular-nums text-slate-400">
          {format(used)} / {format(limit)} {unit}
        </span>
      </div>

      <div
        className="mt-2 h-2 overflow-hidden rounded-full bg-slate-800"
        role="progressbar"
        aria-label={label}
        aria-valuenow={used}
        aria-valuemin={0}
        aria-valuemax={limit}
        aria-valuetext={`${used} of ${limit} ${unit ?? ""} used`}
      >
        <div
          className={`h-full rounded-full transition-all ${barColour}`}
          style={{ width: `${percent}%` }}
        />
      </div>

      {exhausted && (
        <p className="mt-1 text-xs font-medium text-rose-400">
          Limit reached — upgrade to continue this month.
        </p>
      )}
    </div>
  );
}
