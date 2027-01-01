import { useEffect, useState } from "react";
import { Download, Search, Trash2 } from "lucide-react";
import { Button, Card, ConfirmAction, Pill, Select } from "../components/ui";
import { api } from "../lib/api";

type Installed = { name: string; path: string; kind: string; reason: string };
type Entry = { id: number; name: string; author: string; picture: string; files: string[] };
type Results = { items: Entry[]; total: number; size: number };
type Props = {
  installed: Installed[]; locked: boolean; pending: string;
  submit: (key: string, route: string, body: unknown) => void;
};

export default function PackageCatalog({ installed, locked, pending, submit }: Props) {
  const [online, setOnline] = useState(true);
  const [text, setText] = useState("");
  const [query, setQuery] = useState({ kind: "icons", search: "", page: 0 });
  const [results, setResults] = useState<Results>();
  const [error, setError] = useState("");
  const [file, setFile] = useState<File>();
  useEffect(() => {
    if (!online) return;
    let active = true;
    setResults(undefined);
    setError("");
    const params = new URLSearchParams({ ...query, page: String(query.page) });
    api<Results>(`/api/catalog?${params}`).then(data => {
      if (active) setResults(data);
    }).catch(err => { if (active) setError(err.message); });
    return () => { active = false; };
  }, [online, query]);

  return <Card wide title="Temas, ícones e cursores">
    <div className="flex flex-wrap gap-2">
      <Button aria-pressed={online} variant={online ? "primary" : "ghost"} onClick={() => setOnline(true)}>GNOME-Look</Button>
      <Button aria-pressed={!online} variant={online ? "ghost" : "primary"} onClick={() => setOnline(false)}>Instalados e importação</Button>
    </div>
    {online ? <>
      <form className="flex flex-wrap gap-2" onSubmit={e => {
        e.preventDefault();
        setQuery({ ...query, page: 0, search: text.trim() });
      }}>
        <div><Select aria-label="Categoria" value={query.kind} onChange={e =>
          setQuery({ kind: e.target.value, search: text.trim(), page: 0 })}>
          <option value="icons">Ícones</option><option value="cursors">Cursores</option>
          <option value="shell">GNOME Shell</option><option value="gtk">GTK</option>
        </Select></div>
        <input type="search" aria-label="Pesquisar no GNOME-Look" placeholder="Pesquisar por nome" maxLength={80}
          className="min-w-32 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
          value={text} onChange={e => setText(e.target.value)} />
        <Button type="submit"><Search size={16}/>Buscar</Button>
      </form>
      <p className="text-xs text-slate-400">Pacotes da comunidade de até 128 MB. Confira o autor e a variante. O Vesper aceita GTK 4 e verifica a compatibilidade do Shell.</p>
      {error ? <div role="alert">{error} <Button onClick={() => setQuery({...query})}>Tentar novamente</Button></div>
        : !results ? <p role="status">Consultando o GNOME-Look…</p> : <>
          <div className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,215px),1fr))] gap-3">
            {results.items.map(item => <PackageEntry key={item.id} item={item} locked={locked} pending={pending} submit={submit} />)}
          </div>
          {!results.items.length && <p>Nenhum resultado nesta página.</p>}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Button disabled={!query.page} onClick={() => setQuery({...query, page: query.page - 1})}>Anterior</Button>
            <span className="text-xs text-slate-400">Página {query.page + 1} · {results.total} resultados</span>
            <Button disabled={(query.page + 1) * results.size >= results.total}
              onClick={() => setQuery({...query, page: query.page + 1})}>Próxima</Button>
          </div>
        </>}
    </> : <>
      <div className="flex flex-wrap items-center gap-3 rounded-xl bg-slate-950/50 p-3">
        <label className="grid min-w-0 flex-1 gap-2 text-sm">Arquivo ZIP ou TAR · até 128 MB
          <input type="file" className="w-full text-xs file:mr-3 file:cursor-pointer file:rounded-lg file:bg-slate-700 file:p-2"
            accept=".zip,.tar,.tar.xz,.tar.gz,.tar.bz2,.tgz,.txz,.tbz2" onChange={e => setFile(e.target.files?.[0])}/>
        </label>
        <Button variant="primary" disabled={locked || !file || file.size > 128 * 1024 ** 2}
          onClick={() => file && submit("import", `/api/catalog/import?name=${encodeURIComponent(file.name)}`, file)}>
          {pending === "import" ? "Importando…" : "Importar e instalar"}
        </Button>
      </div>
      <p className="text-xs text-slate-400">Para remover um conjunto em uso, selecione outro em Aparência e aplique a alteração.</p>
      <ul className="divide-y divide-slate-800">
        {installed.map(row => <li key={row.path} className="flex flex-wrap items-center justify-between gap-2 py-3">
          <div className="min-w-0 break-all text-sm">{row.name} <small className="text-slate-400">· {row.kind}</small></div>
          {row.reason ? <Pill>{row.reason}</Pill> :
            <ConfirmAction danger disabled={locked} question={`Enviar ${row.name} à lixeira?`} detail={`A pasta inteira será movida: ${row.path}`}
              action="Enviar à lixeira" onConfirm={() => submit(row.path, "/api/catalog/remove", {path: row.path})}>
              {ask => <Button disabled={locked} onClick={e => ask(e.currentTarget)}><Trash2 size={15}/>Remover</Button>}
            </ConfirmAction>}
        </li>)}
      </ul>
    </>}
  </Card>;
}

function PackageEntry({ item, locked, pending, submit }: Omit<Props, "installed"> & {item: Entry}) {
  const [variant, select] = useState(item.files[0]);
  const key = `download:${item.id}`;
  return <article className="flex min-w-0 flex-col gap-2 overflow-hidden rounded-xl border border-slate-800 bg-slate-950/50 p-3">
    <a href={`https://www.gnome-look.org/p/${item.id}`} target="_blank" rel="noopener noreferrer" className="mb-auto hover:text-indigo-300">
      {item.picture && <img alt="" loading="lazy" referrerPolicy="no-referrer" src={item.picture} className="mb-2 aspect-video w-full rounded-lg object-cover"/>}
      <strong className="block truncate text-sm" title={item.name}>{item.name} ↗</strong>
      <span className="block truncate text-xs text-slate-400">{item.author}</span>
    </a>
    {variant ? <>
      <Select aria-label={`Arquivo de ${item.name}`} value={variant} disabled={locked} onChange={e => select(e.target.value)}>
        {item.files.map(name => <option key={name}>{name}</option>)}
      </Select>
      <Button disabled={locked} onClick={() => submit(key, "/api/catalog/install", {id:item.id, filename:variant})}>
        <Download size={15}/>{pending === key ? "Instalando…" : "Baixar e instalar"}
      </Button>
    </> : <p className="text-xs text-slate-400">Sem pacote direto. Consulte a página do autor.</p>}
  </article>;
}
