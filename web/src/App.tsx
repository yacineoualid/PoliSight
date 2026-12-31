import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Admin } from "./Admin";
import { Builder } from "./Builder";
import { api, ApiError, can, type Lang, type Me } from "./api";
import { DIRECTION, I18nContext, LANGS, makeI18n, useI18n } from "./i18n";
import { Welcome } from "./Personal";
import { Recommendations } from "./Recommendations";
import { RunView } from "./RunView";
import { Setup } from "./Setup";
import { Studies } from "./Studies";

const useRoute = (): string[] => {
  const read = () => window.location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const onChange = () => setRoute(read());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
};

function Login({ onDone }: { onDone: () => void }) {
  const { t } = useI18n();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await api.login(username, password);
      onDone();
    } catch (caught) {
      setError(caught instanceof ApiError && caught.status === 401 ? t("signInFailed") : (caught as Error).message);
    }
  };
  return (
    <main className="login">
      <form className="card" onSubmit={submit}>
        <h1>PoliSight</h1>
        <p className="muted">{t("appTagline")}</p>
        <label>{t("username")}
          <input name="username" autoComplete="username" value={username} required
                 onChange={(e) => setUsername(e.target.value)} />
        </label>
        <label>{t("password")}
          <input name="password" type="password" autoComplete="current-password" value={password} required
                 onChange={(e) => setPassword(e.target.value)} />
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <button type="submit" className="primary">{t("signIn")}</button>
        <p className="note">{t("onPremise")}</p>
      </form>
    </main>
  );
}

function LanguageSwitch({ lang, setLang }: { lang: Lang; setLang: (lang: Lang) => void }) {
  const { t } = useI18n();
  return (
    <div className="lang" role="group" aria-label={t("language")}>
      {LANGS.map((code) => (
        <button key={code} type="button" aria-pressed={lang === code} data-testid={`lang-${code}`}
                onClick={() => setLang(code)}>{code.toUpperCase()}</button>
      ))}
    </div>
  );
}

export function App() {
  const [lang, setLangState] = useState<Lang>(() => {
    const stored = window.localStorage.getItem("polisight.lang");
    if (stored === "en" || stored === "fr") return stored;
    return navigator.language.toLowerCase().startsWith("fr") ? "fr" : "en";
  });
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const i18n = useMemo(() => makeI18n(lang), [lang]);
  const route = useRoute();

  const setLang = (next: Lang) => {
    window.localStorage.setItem("polisight.lang", next);
    setLangState(next);
  };
  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = DIRECTION[lang];
  }, [lang]);

  const refresh = useCallback(() => {
    api.me().then(setMe).catch(() => setMe(null));
  }, []);
  useEffect(refresh, [refresh]);

  const signOut = async () => {
    await api.logout().catch(() => undefined);
    window.location.hash = "#/";
    setMe(null);
  };

  let page = null;
  if (me) {
    if (me.role === "administrator" || (route[0] === "admin" && can(me, "administrator"))) page = <Admin me={me} tab={route[1] ?? ""} />;
    // A page of its own for each run: nothing stays of the one before, whose name a picture would carry.
    else if (route[0] === "runs" && route[1]) page = <RunView key={route[1]} me={me} run={Number(route[1])} tab={route[2] ?? ""} />;
    else if (route[0] === "drafts" && route[1] && can(me, "analyst")) page = <Builder key={route[1]} draft={Number(route[1])} />;
    else if (route[0] === "recommendations") page = <Recommendations />;
    else page = <Studies me={me} />;
  }

  return (
    <I18nContext.Provider value={i18n}>
      {route[0] === "setup" && route[1] ? (
        <>
          <header className="top"><span className="brand">PoliSight</span><span className="spacer" /><LanguageSwitch lang={lang} setLang={setLang} /></header>
          <Setup code={route[1]} />
        </>
      ) : me === undefined ? null : me === null ? (
        <>
          <div className="login-lang"><LanguageSwitch lang={lang} setLang={setLang} /></div>
          {route[0] === "welcome" && route[1] ? <Welcome code={route[1]} onDone={refresh} /> : <Login onDone={refresh} />}
        </>
      ) : (
        <>
          <header className="top">
            <a className="brand" href="#/">PoliSight</a>
            <nav aria-label="main">
              {me.role === "administrator"
                ? <a href="#/admin/users" aria-current="page">{i18n.t("administration")}</a>
                : <>
                    <a href="#/" aria-current={route.length === 0 ? "page" : undefined}>{i18n.t("studies")}</a>
                    <a href="#/recommendations" data-testid="nav-recommendations"
                       aria-current={route[0] === "recommendations" ? "page" : undefined}>{i18n.t("recommendations")}</a>
                    {can(me, "administrator") && <a href="#/admin/computer" data-testid="nav-computer"
                       aria-current={route[0] === "admin" ? "page" : undefined}>{i18n.t("thisComputer")}</a>}</>}
            </nav>
            <span className="spacer" />
            <LanguageSwitch lang={lang} setLang={setLang} />
            <span className="who" data-testid="who">{me.username} · {i18n.tk("role_", me.role)}</span>
            <button type="button" onClick={signOut} data-testid="sign-out">{i18n.t("signOut")}</button>
          </header>
          <main className="page">{page}</main>
          <footer className="foot">PoliSight {me.version} · {i18n.t(me.personal ? "onComputer" : "onPremise")}</footer>
        </>
      )}
    </I18nContext.Provider>
  );
}
