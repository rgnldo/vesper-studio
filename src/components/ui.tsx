import { clsx } from "clsx";
import { AlertTriangle, ChevronDown, FolderOpen, Info } from "lucide-react";
import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";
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
      {hint && <span className="mt-1.5 block text-xs leading-relaxed text-slate-400">{hint}</span>}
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

/** Chave de ativar/desativar no estilo do GNOME: azul quando ligada. */
export function Switch({
  checked,
  onChange,
  disabled = false,
  label,
  id,
  className,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  disabled?: boolean;
  label: string;
  id?: string;
  className?: string;
}) {
  return (
    <button
      id={id}
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={clsx(
        "relative inline-flex h-7 w-12 shrink-0 cursor-pointer items-center rounded-full p-0.5 transition-colors duration-200 ease-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-400/80 focus-visible:ring-offset-2 focus-visible:ring-offset-slate-900 disabled:cursor-not-allowed disabled:opacity-50",
        checked ? "bg-[#1683ff] hover:bg-[#3094ff]" : "bg-slate-700 hover:bg-slate-600",
        className,
      )}
    >
      <span
        aria-hidden="true"
        className={clsx(
          "pointer-events-none block size-6 rounded-full bg-white shadow-[0_1px_3px_rgba(0,0,0,0.45)] transition-transform duration-200 ease-out",
          checked ? "translate-x-5" : "translate-x-0",
        )}
      />
    </button>
  );
}

/** Linha com rótulo à esquerda e chave à direita, usada em cartões e listas. */
export function SwitchRow({
  checked,
  onChange,
  label,
  description,
  disabled = false,
  className,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  label: ReactNode;
  description?: ReactNode;
  disabled?: boolean;
  className?: string;
}) {
  const id = useId();
  return (
    <div
      className={clsx(
        "flex items-center justify-between gap-3 rounded-xl border border-slate-800/80 bg-slate-950/45 px-3.5 py-2.5",
        disabled && "opacity-60",
        className,
      )}
    >
      <div className="min-w-0 flex-1">
        <label
          htmlFor={id}
          className={clsx(
            "block text-sm text-slate-200 select-none",
            disabled ? "cursor-not-allowed" : "cursor-pointer hover:text-slate-50",
          )}
        >
          {label}
        </label>
        {description && (
          <p className="mt-0.5 text-xs leading-relaxed text-slate-400">{description}</p>
        )}
      </div>
      <Switch
        id={id}
        checked={checked}
        onChange={onChange}
        disabled={disabled}
        label={typeof label === "string" ? label : ""}
      />
    </div>
  );
}

/** Compatibilidade: toda caixa booleana do Vesper usa a mesma chave. */
export function Check({
  checked,
  onChange,
  label,
  disabled = false,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  label: string;
  disabled?: boolean;
}) {
  return <SwitchRow checked={checked} onChange={onChange} label={label} disabled={disabled} />;
}

/** Campo numérico que nunca entrega vazio/NaN: confirma só valores válidos. */
export function NumberInput({
  value,
  onValue,
  min,
  max,
  step = 1,
  integer = false,
  ...props
}: Omit<InputHTMLAttributes<HTMLInputElement>, "value" | "onChange" | "type" | "min" | "max"> & {
  value: number;
  onValue: (value: number) => void;
  min: number;
  max: number;
  integer?: boolean;
}) {
  const [text, setText] = useState(String(value));
  const focused = useRef(false);
  useEffect(() => {
    if (!focused.current) setText(String(value));
  }, [value]);
  const parse = (raw: string) => {
    const number = Number(raw.replace(",", "."));
    if (raw.trim() === "" || !Number.isFinite(number)) return null;
    if (integer && !Number.isInteger(number)) return null;
    return number >= min && number <= max ? number : null;
  };
  const invalid = parse(text) === null;
  return (
    <TextInput
      {...props}
      type="text"
      inputMode={integer ? "numeric" : "decimal"}
      value={text}
      aria-invalid={invalid}
      className={clsx(invalid && "border-rose-500/70 focus:border-rose-400", props.className)}
      onFocus={(event) => {
        focused.current = true;
        props.onFocus?.(event);
      }}
      onChange={(event) => {
        setText(event.target.value);
        const parsed = parse(event.target.value);
        if (parsed !== null) onValue(parsed);
      }}
      onBlur={(event) => {
        focused.current = false;
        setText(String(value));
        props.onBlur?.(event);
      }}
      data-step={step}
      title={props.title ?? `De ${String(min).replace(".", ",")} a ${String(max).replace(".", ",")}`}
    />
  );
}

/** Alternador de seções no estilo AdwViewSwitcher (abas internas da página). */
export function Segmented<T extends string>({
  value,
  onChange,
  items,
  label,
}: {
  value: T;
  onChange: (value: T) => void;
  items: { id: T; label: string; icon?: typeof Info; badge?: ReactNode }[];
  label: string;
}) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const move = (index: number) => {
    const next = (index + items.length) % items.length;
    onChange(items[next].id);
    refs.current[next]?.focus();
  };
  return (
    <div
      role="tablist"
      aria-label={label}
      className="flex w-full gap-1 overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/70 p-1 md:col-span-2"
    >
      {items.map(({ id, label: text, icon: Icon, badge }, index) => {
        const selected = id === value;
        return (
          <button
            key={id}
            ref={(node) => {
              refs.current[index] = node;
            }}
            type="button"
            role="tab"
            aria-selected={selected}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(id)}
            onKeyDown={(event) => {
              if (event.key === "ArrowRight") move(index + 1);
              if (event.key === "ArrowLeft") move(index - 1);
            }}
            className={clsx(
              "inline-flex min-w-0 flex-1 cursor-pointer items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-medium whitespace-nowrap transition",
              selected
                ? "bg-indigo-500/20 text-indigo-50 ring-1 ring-inset ring-indigo-400/40"
                : "text-slate-300 hover:bg-slate-800/60 hover:text-slate-50",
            )}
          >
            {Icon && <Icon className="size-4 shrink-0" aria-hidden="true" />}
            <span className="truncate">{text}</span>
            {badge}
          </button>
        );
      })}
    </div>
  );
}

/** Aviso persistente dentro da página (não some como um toast). */
export function Banner({
  tone = "info",
  title,
  children,
  action,
}: {
  tone?: "info" | "warn";
  title: ReactNode;
  children?: ReactNode;
  action?: ReactNode;
}) {
  const Icon = tone === "warn" ? AlertTriangle : Info;
  return (
    <div
      role={tone === "warn" ? "alert" : "status"}
      className={clsx(
        "flex flex-col gap-3 rounded-2xl border p-4 sm:flex-row sm:items-center md:col-span-2",
        tone === "warn"
          ? "border-amber-500/40 bg-amber-500/10 text-amber-100"
          : "border-sky-500/30 bg-sky-500/10 text-sky-100",
      )}
    >
      <Icon
        aria-hidden="true"
        className={clsx("size-5 shrink-0", tone === "warn" ? "text-amber-300" : "text-sky-300")}
      />
      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold">{title}</p>
        {children && <div className="mt-0.5 text-sm leading-relaxed opacity-90">{children}</div>}
      </div>
      {action && <div className="flex shrink-0 flex-wrap gap-2">{action}</div>}
    </div>
  );
}

/**
 * Barra de rascunho: todo conjunto de campos que só vale após "Salvar" usa a
 * mesma barra (Descartar/Salvar) e o mesmo indicador de alterações pendentes.
 */
export function DraftBar({
  dirty,
  busy,
  onDiscard,
  onSave,
  saveLabel = "Salvar",
  busyLabel = "Salvando…",
  disabled,
  sticky = false,
  hint,
  saveEnabled,
}: {
  dirty: boolean;
  busy?: boolean;
  onDiscard: () => void;
  onSave: () => void;
  saveLabel?: string;
  busyLabel?: string;
  disabled?: boolean;
  sticky?: boolean;
  hint?: ReactNode;
  /** Permite salvar sem alterações (ex.: ativar uma rotação já configurada). */
  saveEnabled?: boolean;
}) {
  return (
    <div
      className={clsx(
        "flex flex-wrap items-center gap-3 rounded-xl border p-3",
        sticky && "sticky bottom-3 z-10 shadow-xl backdrop-blur md:col-span-2",
        dirty ? "border-amber-500/40 bg-slate-900/95" : "border-slate-800 bg-slate-900/80",
      )}
    >
      <span className="flex items-center gap-2 text-sm text-slate-300" aria-live="polite">
        <span
          aria-hidden="true"
          className={clsx("size-2 rounded-full", dirty ? "bg-amber-400" : "bg-emerald-400")}
        />
        {dirty ? "Alterações pendentes" : hint ?? "Sem alterações pendentes"}
      </span>
      <div className="ml-auto flex flex-wrap gap-2">
        <Button onClick={onDiscard} disabled={!dirty || busy}>
          Descartar
        </Button>
        <Button variant="primary" onClick={onSave} disabled={!(saveEnabled ?? dirty) || busy || disabled}>
          {busy ? busyLabel : saveLabel}
        </Button>
      </div>
    </div>
  );
}

/** Selo para controles que aplicam na hora, sem rascunho. */
export function LiveBadge() {
  return <Pill>Aplica na hora</Pill>;
}

/** Botão com o caminho da pasta, que abre o seletor de pastas. */
export function FolderField({
  label,
  hint,
  path,
  onPick,
}: {
  label: string;
  hint?: ReactNode;
  path: string;
  onPick: () => void;
}) {
  return (
    <Field label={label} hint={hint}>
      <button
        type="button"
        onClick={onPick}
        className="flex w-full cursor-pointer items-center justify-between gap-2 rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-left text-sm text-slate-100 transition hover:border-slate-500"
      >
        <span className="min-w-0 truncate" title={path}>
          {path ? shortHome(path) : "Escolher pasta…"}
        </span>
        <FolderOpen className="size-4 shrink-0 text-slate-400" aria-hidden="true" />
      </button>
    </Field>
  );
}

export function shortHome(path: string): string {
  return path.replace(/^\/home\/[^/]+/, "~").replace(/^\/var\/home\/[^/]+/, "~");
}
