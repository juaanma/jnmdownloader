import { camelotHue } from "../ui";

const compatible = (code: string) => {
  const n = parseInt(code, 10);
  const l = code.slice(-1);
  return [code, `${(n % 12) + 1}${l}`, `${((n + 10) % 12) + 1}${l}`, `${n}${l === "A" ? "B" : "A"}`];
};
export { compatible };

/** Interactive Camelot wheel: outer ring = majors (B), inner ring = minors (A). 12 at the top, like a clock. */
export default function CamelotWheel({
  selected, onSelect, counts, size = 260,
}: { selected: string | null; onSelect: (code: string | null) => void; counts: Record<string, number>; size?: number }) {
  const c = size / 2;
  const rings = { B: [c - 4, c * 0.66], A: [c * 0.64, c * 0.32] } as const;
  const near = selected ? compatible(selected) : [];

  const arc = (r1: number, r2: number, a0: number, a1: number) => {
    const p = (r: number, a: number) => `${c + r * Math.sin(a)} ${c - r * Math.cos(a)}`;
    return `M ${p(r1, a0)} A ${r1} ${r1} 0 0 1 ${p(r1, a1)} L ${p(r2, a1)} A ${r2} ${r2} 0 0 0 ${p(r2, a0)} Z`;
  };

  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="group" aria-label="Rueda Camelot">
      {(["B", "A"] as const).map((letter) =>
        Array.from({ length: 12 }, (_, i) => {
          const n = i + 1;
          const code = `${n}${letter}`;
          const a0 = ((n - 0.5) * Math.PI) / 6;
          const a1 = ((n + 0.5) * Math.PI) / 6;
          const [r1, r2] = rings[letter];
          const mid = (a0 + a1) / 2;
          const rm = (r1 + r2) / 2;
          const hue = camelotHue(code)!;
          const isSel = selected === code;
          const isNear = near.includes(code);
          const dim = selected && !isNear;
          return (
            <g
              key={code}
              onClick={() => onSelect(isSel ? null : code)}
              className="cursor-pointer"
              role="button"
              aria-pressed={isSel}
              aria-label={`${code}: ${counts[code] ?? 0} temas`}
            >
              <path
                d={arc(r1, r2, a0, a1)}
                fill={`hsl(${hue} 70% ${isSel ? 55 : 45}% / ${dim ? 0.12 : isSel ? 1 : isNear ? 0.6 : 0.32})`}
                stroke="var(--color-zinc-950, #09090b)"
                strokeWidth={2}
                className="transition-all duration-200 hover:brightness-125"
              />
              <text x={c + rm * Math.sin(mid)} y={c - rm * Math.cos(mid) - 3} textAnchor="middle" dominantBaseline="middle" className="pointer-events-none fill-white text-[11px] font-semibold" opacity={dim ? 0.35 : 1}>
                {code}
              </text>
              <text x={c + rm * Math.sin(mid)} y={c - rm * Math.cos(mid) + 9} textAnchor="middle" dominantBaseline="middle" className="pointer-events-none fill-white/70 text-[9px]" opacity={dim ? 0.3 : 1}>
                {counts[code] ?? 0}
              </text>
            </g>
          );
        }),
      )}
      <text x={c} y={c} textAnchor="middle" dominantBaseline="middle" className="fill-zinc-500 text-[11px]">
        {selected ? "compatibles" : "Camelot"}
      </text>
    </svg>
  );
}
