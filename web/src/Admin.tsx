import { useState, type FormEvent } from "react";
import { api, can, type Account, type Me } from "./api";
import { useI18n } from "./i18n";
import { Computer } from "./Personal";
import { Async, Badge, useLoad } from "./ui";

const ROLES = ["analyst", "reviewer", "decision_maker", "administrator"];

function Users({ personal }: { personal: boolean }) {
  const { t, tk } = useI18n();
  const [users, reload] = useLoad(api.users, []);
  const roles = personal ? ["evaluator", "analyst", "reviewer", "decision_maker"] : ROLES;
  const [username, setUsername] = useState("");
  const [role, setRole] = useState("analyst");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const add = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    try {
      await api.addUser(username, role, password);
      setUsername(""); setPassword("");
      reload();
    } catch (caught) { setError((caught as Error).message); }
  };
  const change = async (user: Account, patch: { role?: string; active?: boolean }) => {
    setError("");
    try { await api.patchUser(user.id, patch); reload(); } catch (caught) { setError((caught as Error).message); }
  };
  return (
    <>
      <section className="card">
        <Async value={users}>{(list) => (
          <div className="table-wrap">
            <table data-testid="users">
              <thead><tr><th>{t("username")}</th><th>{t("role")}</th><th>{t("active")}</th><th /></tr></thead>
              <tbody>
                {list.map((user) => (
                  <tr key={user.id}>
                    <td>{user.username}</td>
                    <td>
                      <select value={user.role} aria-label={t("role")} onChange={(e) => change(user, { role: e.target.value })}>
                        {roles.map((name) => <option key={name} value={name}>{tk("role_", name)}</option>)}
                      </select>
                    </td>
                    <td><Badge tone={user.active ? "validated" : "rejected"}>{t(user.active ? "yes" : "no")}</Badge></td>
                    <td><button type="button" onClick={() => change(user, { active: !user.active })}>
                      {t(user.active ? "deactivate" : "activate")}</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}</Async>
        {error && <p className="error" role="alert">{error}</p>}
      </section>
      <form className="card form" onSubmit={add} data-testid="add-user">
        <h2>{t("addUser")}</h2>
        <label>{t("username")}<input name="username" value={username} required onChange={(e) => setUsername(e.target.value)} /></label>
        <label>{t("role")}
          <select name="role" value={role} onChange={(e) => setRole(e.target.value)}>
            {roles.map((name) => <option key={name} value={name}>{tk("role_", name)}</option>)}
          </select>
        </label>
        <label>{t("password")}
          <input name="password" type="password" autoComplete="new-password" value={password} required minLength={12}
                 onChange={(e) => setPassword(e.target.value)} />
          <small>{t("passwordRule")}</small>
        </label>
        <div className="actions"><button type="submit" className="primary">{t("create")}</button></div>
      </form>
    </>
  );
}

function AuditLog() {
  const { t, date } = useI18n();
  const [offset, setOffset] = useState(0);
  const size = 50;
  const [log] = useLoad(() => api.audit(size, offset), [offset]);
  return (
    <section className="card">
      <p className="note">{t("auditNote")}</p>
      <Async value={log}>{(data) => (
        <>
          <div className="table-wrap">
            <table data-testid="audit">
              <thead><tr><th>{t("when")}</th><th>{t("who")}</th><th>{t("role")}</th><th>{t("action")}</th>
                <th>{t("study")}</th><th>{t("run")}</th><th>{t("detail")}</th></tr></thead>
              <tbody>
                {data.events.map((event) => (
                  <tr key={event.id}>
                    <td>{date(event.at.endsWith("Z") || event.at.includes("+") ? event.at : `${event.at}Z`)}</td>
                    <td>{event.actor}</td><td>{event.role}</td><td><code>{event.action}</code></td>
                    <td className="num">{event.study ?? ""}</td><td className="num">{event.run ?? ""}</td>
                    <td><code className="detail">{Object.keys(event.detail).length ? JSON.stringify(event.detail) : ""}</code></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="actions">
            <button type="button" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - size))}>{t("newer")}</button>
            <span className="muted">{offset + 1}–{Math.min(offset + size, data.total)} / {data.total}</span>
            <button type="button" disabled={offset + size >= data.total} onClick={() => setOffset(offset + size)}>{t("older")}</button>
          </div>
        </>
      )}</Async>
    </section>
  );
}

function LanguageModel() {
  const { t } = useI18n();
  const [current, reload] = useLoad(api.llm, []);
  const [baseUrl, setBaseUrl] = useState("");
  const [model, setModel] = useState("");
  const [embedding, setEmbedding] = useState("");
  const [error, setError] = useState("");
  const [check, setCheck] = useState<{ usable: boolean | null; lines: string[] } | null>(null);
  const [checking, setChecking] = useState(false);
  const runCheck = async () => {
    await api.checkLlm();
    setChecking(true);
    try {
      let found = await api.llmChecked();
      while (found.running) {
        await new Promise((resolve) => setTimeout(resolve, 1000));
        found = await api.llmChecked();
      }
      setCheck(found);
    } finally { setChecking(false); }
  };
  const guard = async (action: () => Promise<unknown>) => {
    setError(""); setCheck(null);
    try { await action(); reload(); } catch (caught) { setError((caught as Error).message); }
  };
  return (
    <section className="card form">
      <p className="note">{t("llmNote")}</p>
      <Async value={current}>{(settings) => (
        <p data-testid="llm-current">{settings.base_url
          ? <><code>{settings.base_url}</code> · <code>{settings.model}</code>{settings.embedding_model && <> · <code>{settings.embedding_model}</code></>}</>
          : <span className="muted">{t("notConfigured")}</span>}</p>
      )}</Async>
      <label>{t("baseUrl")}
        <input name="base_url" value={baseUrl} placeholder="http://127.0.0.1:11434/v1" dir="ltr"
               onChange={(e) => setBaseUrl(e.target.value)} />
      </label>
      <label>{t("modelTag")}<input name="model" value={model} dir="ltr" onChange={(e) => setModel(e.target.value)} /></label>
      <label>{t("embeddingModel")}<input name="embedding_model" value={embedding} dir="ltr" onChange={(e) => setEmbedding(e.target.value)} /></label>
      {error && <p className="error" role="alert" data-testid="llm-error">{error}</p>}
      <div className="actions">
        <button type="button" className="primary" onClick={() => guard(() => api.setLlm(baseUrl, model, embedding))} data-testid="llm-save">{t("save")}</button>
        <button type="button" disabled={checking} data-testid="llm-check" onClick={() => guard(runCheck)}>{t("check")}</button>
        <button type="button" onClick={() => guard(api.clearLlm)}>{t("remove")}</button>
      </div>
      {checking && <p className="progress" role="status"><span className="spinner" aria-hidden="true" />{t("checkingModel")}</p>}
      {check && (
        <div data-testid="llm-checked">
          <Badge tone={check.usable ? "validated" : "rejected"}>{t(check.usable ? "usable" : "notUsable")}</Badge>
          <pre>{check.lines.join("\n")}</pre>
        </div>
      )}
    </section>
  );
}

/** Raw files that analysts sent: what is there, since when, and a way to remove it. Never what they hold. */
function Uploads() {
  const { t, num, day } = useI18n();
  const [state, reload] = useLoad(api.uploads, []);
  const [error, setError] = useState("");
  return (
    <section className="card" data-testid="uploads">
      <p className="note">{t("uploadsAdmin")}</p>
      <Async value={state}>{(data) => (
        <>
          <p>{t("uploadsAre")} <Badge tone={data.enabled ? "candidate" : "validated"}>{t(data.enabled ? "uploadsOn" : "uploadsClosed")}</Badge> <span className="muted">{t("uploadsSetting")}</span></p>
          {data.files.length === 0 ? <p className="muted">{t("noUploads")}</p> : (
            <div className="table-wrap"><table>
              <thead><tr><th>{t("study")}</th><th>{t("file")}</th><th className="num">{t("size")}</th><th className="num">{t("age")}</th><th /></tr></thead>
              <tbody>{data.files.map((file) => (
                <tr key={`${file.draft}-${file.name}`}><td>{file.title}</td><td dir="ltr">{file.name}</td>
                  <td className="num">{num(Math.ceil(file.size / 1024), 0)} kB</td><td className="num">{day(file.at)}</td>
                  <td><button type="button" onClick={async () => {
                    setError("");
                    try { await api.deleteFile(file.draft, file.name); reload(); } catch (caught) { setError((caught as Error).message); }
                  }}>{t("delete")}</button></td></tr>))}</tbody></table></div>)}
        </>)}</Async>
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  );
}

export function Admin({ me, tab }: { me: Me; tab: string }) {
  const { t } = useI18n();
  const personal = me.personal && can(me, "analyst");
  const tabs: [string, string][] = [...(personal ? [["computer", t("thisComputer")] as [string, string]] : []), ["users", t("users")], ["audit", t("auditLog")], ["llm", t("languageModel")],
    ["uploads", t("uploadedFiles")]];
  const current = tabs.some(([name]) => name === tab) ? tab : tabs[0][0];
  return (
    <>
      <div className="page-head"><h1>{t(personal ? "thisComputer" : "administration")}</h1></div>
      {!personal && <p className="note">{t("adminNoContent")}</p>}
      <nav className="tabs" aria-label={t("administration")}>
        {tabs.map(([name, label]) => (
          <a key={name} href={`#/admin/${name}`} aria-current={name === current ? "page" : undefined}
             data-testid={`tab-${name}`}>{label}</a>
        ))}
      </nav>
      {current === "computer" && <Computer version={me.version} />}
      {current === "users" && <Users personal={personal} />}
      {current === "audit" && <AuditLog />}
      {current === "llm" && <LanguageModel />}
      {current === "uploads" && <Uploads />}
    </>
  );
}
