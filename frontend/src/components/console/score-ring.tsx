import { cn } from "@/lib/utils";

/** Circular gauge. `value` is 0–100 (percent of the arc that is filled). */
export function ScoreRing({
  value,
  label,
  sublabel,
  size = 132,
  stroke = 10,
  tone,
  className,
}: {
  value: number;
  label: React.ReactNode;
  sublabel?: React.ReactNode;
  size?: number;
  stroke?: number;
  tone?: "success" | "warning" | "danger" | "primary";
  className?: string;
}) {
  const clamped = Math.max(0, Math.min(100, value));
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const auto = clamped >= 90 ? "success" : clamped >= 70 ? "primary" : clamped >= 50 ? "warning" : "danger";
  const color = { success: "var(--success)", warning: "var(--warning)", danger: "var(--danger)", primary: "var(--primary)" }[
    tone ?? auto
  ];

  return (
    <div className={cn("relative inline-flex items-center justify-center", className)} style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke="var(--muted)" strokeWidth={stroke} />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={color}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - clamped / 100)}
          style={{ transition: "stroke-dashoffset 0.8s ease", filter: `drop-shadow(0 0 6px ${color})` }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
        <div className="font-mono text-2xl font-semibold tabular-nums leading-none">{label}</div>
        {sublabel && <div className="mt-1 text-[10px] uppercase tracking-wider text-muted-foreground">{sublabel}</div>}
      </div>
    </div>
  );
}
