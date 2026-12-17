import { useEffect, useRef, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from "react";
import { X } from "lucide-react";

const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");
export { cx };

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" | "danger" | "soft"; size?: "sm" | "md" | "icon" };

export function Button({ variant = "soft", size = "md", className, ...props }: BtnProps) {
  return (
    <button
      {...props}
      className={cx(
        "inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-all duration-150 select-none",
        "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:pointer-events-none disabled:opacity-40",
        size === "md" && "h-9 px-4 text-sm",
        size === "sm" && "h-7 px-2.5 text-xs",
        size === "icon" && "size-8",
        variant === "primary" && "bg-brand text-white shadow-lg shadow-accent/30 hover:shadow-accent/50 hover:brightness-110 active:scale-[.98]",
        variant === "soft" && "bg-zinc-200/70 text-zinc-800 hover:bg-zinc-300/70 dark:bg-zinc-800 dark:text-zinc-200 dark:hover:bg-zinc-700",
        variant === "ghost" && "text-zinc-500 hover:bg-zinc-200/60 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-zinc-800 dark:hover:text-zinc-100",
        variant === "danger" && "text-red-500 hover:bg-red-500/10",
        className,
      )}
    />
  );
}

const field =
  "h-9 rounded-lg border border-zinc-300 bg-white px-3 text-sm outline-none transition-colors placeholder:text-zinc-400 " +
  "focus:border-accent focus:ring-2 focus:ring-accent/20 dark:border-zinc-700/80 dark:bg-zinc-900 dark:placeholder:text-zinc-600";

export function Input({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={cx(field, className)} />;
}

export function Select({ className, children, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select {...props} className={cx(field, "pr-8", className)}>
      {children}
    </select>
  );
}

export function Switch({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: ReactNode }) {
  return (
    <label className="flex cursor-pointer items-center gap-3 text-sm">
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        onClick={() => onChange(!checked)}
        className={cx(
          "relative h-5 w-9 shrink-0 rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-accent",
          checked ? "bg-brand" : "bg-zinc-300 dark:bg-zinc-700",
        )}
      >
        <span className={cx("absolute top-0.5 size-4 rounded-full bg-white shadow transition-all", checked ? "left-[18px]" : "left-0.5")} />
      </button>
      <span>{label}</span>
    </label>
  );
}

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <div className={cx("rounded-2xl border border-zinc-200 bg-white p-5 dark:border-white/[.08] dark:bg-zinc-900/60 dark:backdrop-blur-md", className)}>
      {children}
    </div>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-xs font-medium tracking-wide text-zinc-500 uppercase dark:text-zinc-400">{label}</span>
      {children}
      {hint && <span className="text-xs text-zinc-500">{hint}</span>}
    </label>
  );
}

export function Progress({ value, className }: { value: number; className?: string }) {
  return (
    <div
      className={cx("h-1.5 overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800", className)}
      role="progressbar"
      aria-valuenow={Math.round(value * 100)}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <div className="h-full rounded-full bg-brand transition-[width] duration-300" style={{ width: `${Math.min(100, value * 100)}%` }} />
    </div>
  );
}

export function Page({ title, subtitle, actions, children }: { title: string; subtitle?: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex h-full flex-col">
      <header className="flex items-end justify-between gap-4 px-8 pt-8 pb-5">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">{title}</h1>
          {subtitle && <p className="mt-1 text-sm text-zinc-500">{subtitle}</p>}
        </div>
        <div className="flex items-center gap-2">{actions}</div>
      </header>
      <div className="min-h-0 flex-1 overflow-auto px-8 pb-8">{children}</div>
    </div>
  );
}

export function Dialog({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (open && !ref.current?.open) ref.current?.showModal();
    if (!open && ref.current?.open) ref.current?.close();
  }, [open]);
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onClick={(e) => e.target === ref.current && onClose()}
      className={cx(
        "m-auto rounded-2xl border border-zinc-200 bg-white p-0 text-zinc-900 shadow-2xl shadow-black/50 backdrop:bg-black/60 backdrop:backdrop-blur-sm",
        "dark:border-white/[.08] dark:bg-zinc-900 dark:text-zinc-100",
        wide ? "w-[min(860px,92vw)]" : "w-[min(520px,92vw)]",
      )}
    >
      {open && (
        <div className="flex max-h-[85vh] flex-col">
          <div className="flex items-center justify-between border-b border-zinc-200 px-5 py-4 dark:border-zinc-800">
            <h2 className="font-semibold">{title}</h2>
            <Button variant="ghost" size="icon" onClick={onClose} aria-label="Cerrar">
              <X className="size-4" />
            </Button>
          </div>
          <div className="overflow-auto p-5">{children}</div>
        </div>
      )}
    </dialog>
  );
}

export const QUALITY_STYLE: Record<string, string> = {
  Lossless: "bg-accent-3/20 text-accent-3 dark:text-violet-300",
  Alta: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400",
  Media: "bg-amber-500/15 text-amber-600 dark:text-amber-400",
  Baja: "bg-orange-500/15 text-orange-600 dark:text-orange-400",
  Sospechoso: "bg-red-500/15 text-red-600 dark:text-red-400",
};

export function QualityBadge({ quality, note }: { quality: string; note?: string }) {
  return (
    <span title={note} className={cx("inline-flex rounded-md px-2 py-0.5 text-xs font-medium", QUALITY_STYLE[quality] ?? "bg-zinc-500/15 text-zinc-500")}>
      {quality || "—"}
    </span>
  );
}

/** Camelot colour: same hue for the same wheel number, like the printed wheels DJs use. */
export function camelotHue(code?: string) {
  const n = parseInt(code ?? "", 10);
  return isNaN(n) ? null : ((n - 1) * 30 + 200) % 360;
}

export function CamelotPill({ code }: { code: string }) {
  const hue = camelotHue(code);
  if (hue == null) return <span className="text-zinc-500">—</span>;
  return (
    <span className="inline-flex w-10 justify-center rounded-md py-0.5 text-xs font-semibold" style={{ background: `hsl(${hue} 70% 50% / .18)`, color: `hsl(${hue} 75% 60%)` }}>
      {code}
    </span>
  );
}

export const mmss = (s?: number | null) => {
  const t = Math.round(s ?? 0);
  const h = Math.floor(t / 3600);
  const m = Math.floor((t % 3600) / 60);
  const sec = String(t % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${sec}` : `${m}:${sec}`;
};
