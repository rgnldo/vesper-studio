import { clsx } from "clsx";
import { Check as CheckIcon, ChevronDown } from "lucide-react";
import { useId, useLayoutEffect, useRef, useState } from "react";
import type {
  ButtonHTMLAttributes,
  InputHTMLAttributes,
  ReactNode,
  SelectHTMLAttributes,
} from "react";

export function Card({
  title,
  subtitle,
  aside,
  wide,
  children,
}: {
  title?: ReactNode;
  subtitle?: ReactNode;
  aside?: ReactNode;
  wide?: boolean;
  children: ReactNode;
}) {
  return (
    <section
      className={clsx(
        "min-w-0 rounded-2xl border border-slate-800 bg-slate-900/65 p-4 shadow-lg shadow-black/10 sm:p-5",
        wide && "md:col-span-2",
      )}
    >
      {(title || aside) && (
        <header className="mb-4 flex flex-col items-start justify-between gap-2 sm:flex-row sm:gap-3">
          <div className="min-w-0 flex-1">
            {title && <h2 className="text-base font-semibold text-slate-100">{title}</h2>}
            {subtitle && (
              <p className="mt-1 max-w-3xl text-sm leading-relaxed text-slate-400">{subtitle}</p>
            )}
          </div>
          {aside && <div className="shrink-0">{aside}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

export function Pill({
  children,
  tone = "subtle",
}: {
  children: ReactNode;
  tone?: "subtle" | "ok" | "warn" | "danger";
}) {
  const tones = {
    subtle: "border-slate-700 bg-slate-800/70 text-slate-300",
    ok: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
    warn: "border-amber-500/40 bg-amber-500/10 text-amber-300",
    danger: "border-rose-500/40 bg-rose-500/10 text-rose-300",
  };
  return (
    <span
      className={clsx(
        "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap",
        tones[tone],
      )}
    >
      {children}
    </span>
  );
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "ghost" | "danger";
};

export function Button({ variant = "ghost", className, ...props }: ButtonProps) {
  const styles = {
    primary: "bg-indigo-500 text-white hover:bg-indigo-400",
    ghost:
      "border border-slate-700 bg-slate-900/60 text-slate-200 hover:border-slate-500 hover:bg-slate-800/60",
    danger: "bg-rose-600 text-white hover:bg-rose-500",
  };
  return (
    <button
      type="button"
      className={clsx(
        "inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-lg px-3.5 py-2 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-50",
        styles[variant],
        className,
      )}
      {...props}
    />
  );
}

export function ConfirmAction({
  question, detail, action, onConfirm, disabled, danger, children,
}: {
  question: string;
  detail?: string;
  action: string;
  onConfirm: () => void;
  disabled?: boolean;
  danger?: boolean;
  children: (request: (button: HTMLButtonElement) => void) => ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const label = useId();
  const trigger = useRef<HTMLButtonElement | null>(null);
  // O Activity preserva rascunhos entre abas, mas a confirmação é temporária.
  useLayoutEffect(() => () => {
    trigger.current = null;
    setOpen(false);
  }, []);
  useLayoutEffect(() => {
    if (!open && trigger.current) {
      trigger.current.focus();
      trigger.current = null;
    }
  }, [open]);
  const cancel = () => setOpen(false);
  return (
    <>
      <div className={open ? "hidden" : "contents"}>
        {children((button) => { trigger.current = button; setOpen(true); })}
      </div>
      {open && (
        <div role="group" aria-labelledby={label} className="flex w-full flex-wrap items-center gap-3"
          onKeyDown={(event) => { if (event.key === "Escape") cancel(); }}>
          <div className="min-w-0 flex-auto" id={label}>
            <p className="text-sm font-medium text-slate-100">{question}</p>
            {detail && <Note tone="warn">{detail}</Note>}
          </div>
          <div className="ml-auto flex flex-wrap gap-2">
            <Button autoFocus onClick={cancel}>Cancelar</Button>
            <Button variant={danger ? "danger" : "primary"} disabled={disabled}
              onClick={() => { setOpen(false); onConfirm(); }}>
              {action}
            </Button>
          </div>
        </div>
      )}
    </>
  );
}

export function Select({ className, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  // appearance-none + seta própria: o <select> nativo do WebKitGTK usa o cinza
  // do tema GTK e destoa do restante da interface.
  return (
    <span className="relative block">
      <select
        className={clsx(
          "w-full cursor-pointer appearance-none rounded-lg border border-slate-700 bg-slate-950/80 py-2 pr-9 pl-3 text-sm text-slate-100 outline-none transition focus:border-indigo-500 [&>option]:bg-slate-900 [&>option]:text-slate-100",
          className,
        )}
        {...props}
      />
      <ChevronDown
        aria-hidden="true"
        className="pointer-events-none absolute top-1/2 right-3 h-4 w-4 -translate-y-1/2 text-slate-400"
      />
    </span>
  );
}

/** Campo de texto/número/busca com a mesma aparência do Select. */
export function TextInput({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={clsx(
        "w-full rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-sm text-slate-100 outline-none transition placeholder:text-slate-500 focus:border-indigo-500 disabled:opacity-50",
        className,
      )}
      {...props}
    />
  );
}

export function Field({
  label,
  hint,
  children,
}: {
  label: ReactNode;
  hint?: ReactNode;
  children: ReactNode;
}) {
  return (
    <label className="block min-w-0">
      <span className="mb-1.5 block text-xs font-medium tracking-wide text-slate-400 uppercase">
        {label}
      </span>
      {children}
      {hint && <span className="mt-1.5 block text-xs leading-relaxed text-slate-500">{hint}</span>}
    </label>
  );
}

export function Note({
  children,
  tone = "muted",
}: {
  children: ReactNode;
  tone?: "muted" | "ok" | "warn";
}) {
  const tones = {
    muted: "text-slate-400",
    ok: "text-emerald-300",
    warn: "text-amber-300",
  };
  return <p className={clsx("text-xs leading-relaxed", tones[tone])}>{children}</p>;
}

/** Cabeçalho padrão de cada aba (título + descrição), alinhado entre as seções. */
export function PageHeader({
  title,
  description,
}: {
  title: ReactNode;
  description?: ReactNode;
}) {
  return (
    <div className="pb-1 md:col-span-2">
      <h2 className="text-2xl font-semibold tracking-tight text-slate-50">{title}</h2>
      {description && (
        <p className="mt-1.5 max-w-3xl text-sm leading-relaxed text-slate-400">{description}</p>
      )}
    </div>
  );
}

/** Linha de caixa de seleção usada nos ajustes de janela, vídeo e barra superior. */
export function Check({
  checked,
  onChange,
  label,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  label: string;
}) {
  // Caixa própria na paleta da interface (o checkbox nativo varia por tema).
  return (
    <label className="group flex cursor-pointer items-center gap-2.5 text-sm text-slate-300 select-none">
      <input
        type="checkbox"
        className="peer sr-only"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
      />
      <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded border border-slate-600 bg-slate-950/80 text-transparent transition peer-checked:border-indigo-400 peer-checked:bg-indigo-500 peer-checked:text-white peer-focus-visible:ring-2 peer-focus-visible:ring-indigo-400/60 peer-hover:border-slate-400">
        <CheckIcon className="h-3 w-3" strokeWidth={3} aria-hidden="true" />
      </span>
      <span className="transition group-hover:text-slate-100 peer-checked:text-slate-100">
        {label}
      </span>
    </label>
  );
}
