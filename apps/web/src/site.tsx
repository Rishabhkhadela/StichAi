"use client";
import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import {
  ArrowRight,
  PanelsTopLeft,
  Folder,
  Layers,
  Download,
  Settings,
  LogOut,
  Plus,
  Upload,
  Play,
  CircleCheck,
  HelpCircle,
  Menu,
} from "lucide-react";
import { auth, Failure, useList, read, request } from "./api";
import { Logo, WorkspaceContext, useAction, Loading, leave } from "./ui";
import { type W, type P, type HistoryRow } from "./domain";
import { Home, Wizard, Project } from "./workspace";
import { Studio } from "./studio";

function PublicNav() {
  return (
    <header className="public">
      <Logo />
      <nav>
        <a href="/help">Help</a>
        <a href="/login">Sign in</a>
        <a className="btn primary" href="/signup">
          Get started <ArrowRight />
        </a>
      </nav>
    </header>
  );
}
function Landing() {
  return (
    <>
      <PublicNav />
      <main className="landing">
        <section className="hero">
          <div>
            <p className="eyebrow">Digital embroidery studio</p>
            <h1>
              From logo to
              <br />
              <em>last stitch.</em>
            </h1>
            <p>
              Turn clean artwork into an embroidery design. Inspect the thread
              paths, play every stitch, and check your design before export.
            </p>
            <div className="row">
              <a className="btn primary" href="/signup">
                Start a design <ArrowRight />
              </a>
              <a className="btn" href="/help">
                How it works
              </a>
            </div>
          </div>
          <div className="showcase">
            <div className="hoop">
              <img
                src="/thread.png"
                alt="Simulated mountain and sunset embroidered with five colors"
              />
            </div>
            <div className="sample">
              <img src="/summit.png" alt="Original mountain artwork" /> Summit ·
              PNG
            </div>
            <span className="caption">Thread preview · 957 stitches</span>
          </div>
        </section>
        <section className="steps">
          {[
            [
              Upload,
              "Upload a logo",
              "Start with a PNG or JPEG. Set the size and set a thread color limit.",
            ],
            [
              Play,
              "Watch the stitches",
              "Compare artwork with real stitch paths. Scrub through the needle movements.",
            ],
            [
              CircleCheck,
              "Check before export",
              "Save a native STAI design. Download DST only when machine checks pass.",
            ],
          ].map(([Icon, title, body]) => {
            const I = Icon as typeof Play;
            return (
              <article key={String(title)}>
                <I />
                <h2>{String(title)}</h2>
                <p>{String(body)}</p>
              </article>
            );
          })}
        </section>
        <p className="muted">
          Digital previews are illustrative. Machine compatibility and physical
          sew-outs are unverified. <a href="/help">Read limitations</a>
        </p>
      </main>
    </>
  );
}
function Help() {
  return (
    <>
      <PublicNav />
      <main className="narrow stack">
        <h1>Working in StitchAI</h1>
        <h2>Prepare your artwork</h2>
        <p>
          Use crisp PNG or JPEG artwork. Transparent backgrounds work best.
          Opaque white is stitched. Choose a workspace, create a project and
          upload the original logo.
        </p>
        <h2>Set up and generate</h2>
        <p>
          Width preserves proportions. Auto chooses a running outline, satin
          column or tatami fill. A new version keeps the earlier settings
          intact. Open the history to return to it. Generation runs in the
          background.
        </p>
        <h2>Inspect your design</h2>
        <p>
          Switch between artwork, technical and thread previews. In simulation,
          press Space to play and arrow keys to step. Select a thread block or
          click a needle point. Dashed travel moves add no thread. Coverage
          measures geometry only.
        </p>
        <h2>Understand the limits</h2>
        <p>
          Review and unsupported designs have no DST. Required trims,
          disconnected colors, hoop limits and rounding can block an otherwise
          supported design. Curved and variable satin, raster arcs, pointed
          ends, lettering, fragmented JPEGs and narrow fill corridors may be
          incomplete. Hidden travel is direct only. Material settings are
          experimental.
        </p>
        <p>
          Standalone DST lacks original artwork, RGB and strategy metadata.
          Static and live shading differ. Playback time and thread appearance
          are approximate. Large scenes can redraw slowly. Approval requires a
          physical test. Hosted authentication, storage, production policies,
          Windows and machine compatibility remain unverified.
        </p>
        <a href="/dashboard" className="btn primary">
          Open workspace
        </a>
      </main>
    </>
  );
}
type Form = { email: string; password: string };
function Login({ page }: { page: string }) {
  const {
    register,
    handleSubmit,
    formState: { isSubmitting },
  } = useForm<Form>();
  const [msg, set] = useState(""),
    router = useRouter();
  const signup = page === "/signup",
    reset = page === "/forgot-password",
    update = page === "/auth/callback";
  const title = signup
    ? "Create your account"
    : reset
      ? "Reset password"
      : update
        ? "Set a new password"
        : "Welcome back";
  async function send({ email, password }: Form) {
    if (!auth)
      return set(
        "Supabase is not configured. Set the public URL and publishable key.",
      );
    try {
      const redirectTo = location.origin + "/auth/callback?recovery=1";
      const res = reset
        ? await auth.resetPasswordForEmail(email, { redirectTo })
        : update
          ? await auth.updateUser({ password })
          : signup
            ? await auth.signUp({
                email,
                password,
                options: {
                  emailRedirectTo: location.origin + "/auth/callback",
                },
              })
            : await auth.signInWithPassword({ email, password });
      if (res.error) return set(res.error.message);
      if (reset) return set("Check your email for a recovery link.");
      if (signup && !(await auth.getSession()).data.session)
        return set("Check your email to confirm your account.");
      router.replace("/dashboard");
    } catch {
      set("Could not connect to sign-in. Please retry.");
    }
  }
  return (
    <main className="login">
      <div className="stack">
        <Logo />
        <h1>{title}</h1>
        <p>
          {signup
            ? "Start your private embroidery workspace."
            : reset
              ? "We’ll send a link to your email."
              : "Sign in to your private workspace."}
        </p>
        <form onSubmit={handleSubmit(send)} className="stack">
          {!update && (
            <label>
              Email address
              <input
                type="email"
                placeholder="you@example.com"
                autoComplete="email"
                required
                {...register("email")}
              />
            </label>
          )}
          {!reset && (
            <label>
              Password
              <input
                type="password"
                required
                minLength={signup || update ? 8 : 1}
                autoComplete={
                  signup || update ? "new-password" : "current-password"
                }
                {...register("password")}
              />
            </label>
          )}
          {msg && <p role="status">{msg}</p>}
          <button disabled={isSubmitting} className="primary">
            {reset
              ? "Send recovery link"
              : update
                ? "Save password"
                : signup
                  ? "Create account"
                  : "Sign in"}{" "}
            <ArrowRight />
          </button>
        </form>
        {page === "/login" && <a href="/forgot-password">Forgot password?</a>}
        <a href={page === "/login" ? "/signup" : "/login"}>
          {page === "/login" ? "Create an account" : "Return to sign in"}
        </a>
      </div>
      <div className="fabric">
        <div className="hoop">
          <img src="/thread.png" alt="Thread preview" />
        </div>
      </div>
    </main>
  );
}
function WorkspaceForm({ done }: { done: (id: string) => void }) {
  const a = useAction();
  return (
    <form
      className="stack panel"
      onSubmit={(e) => {
        e.preventDefault();
        const body = Object.fromEntries(new FormData(e.currentTarget));
        a.run(async () => {
          const w = await request<W>("workspaces", body);
          await a.cache.invalidateQueries({ queryKey: ["workspaces"] });
          done(w.id);
        });
      }}
    >
      <h2>Create a workspace</h2>
      <label>
        Workspace name
        <input name="name" required maxLength={100} placeholder="My studio" />
      </label>
      <label>
        Type
        <select name="kind">
          <option value="personal">Personal</option>
          <option value="business">Business</option>
        </select>
      </label>
      {a.notice}
      <button className="primary" disabled={a.busy}>
        Create workspace
      </button>
    </form>
  );
}
function Offline({ retry }: { retry: () => void }) {
  return (
    <div className="narrow stack" role="alert">
      <h2>Workspace unavailable</h2>Check your connection and retry.
      <button onClick={retry}>Reconnect</button>
    </div>
  );
}
function Shell({ uid, page }: { uid: string; page: string }) {
  const list = useList<W>("workspaces"),
    a = useAction(),
    [menu, toggle] = useState(false);
  const [chosen, set] = useState(() =>
    sessionStorage.getItem("workspace:" + uid),
  );
  const w = list.data?.find((v) => v.id === chosen) || list.data?.[0];
  const projects = useList<P>(
    "projects?workspace_id=" + (w?.id || ""),
    false,
    !!w,
  );
  const jobs = useList<HistoryRow>("workspaces/" + w?.id + "/jobs", true, !!w);
  const me = useQuery({
    queryKey: ["me"],
    queryFn: ({ signal }) =>
      read<{
        experimental: boolean;
        limits: {
          bytes: number;
          side: number;
          pixels: number;
          preview: number;
        };
      }>("me", signal),
  });
  function switchTo(id: string) {
    if (!leave()) return;
    sessionStorage.setItem("workspace:" + uid, id);
    a.cache.removeQueries({
      predicate: (q) => !["workspaces", "me"].includes(String(q.queryKey[0])),
    });
    set(id);
    a.go("/dashboard");
  }
  if (list.error || me.error || projects.error || jobs.error)
    return <Offline retry={() => a.cache.invalidateQueries()} />;
  if (!list.data || !me.data) return <Loading />;
  if (!w)
    return (
      <main className="narrow stack">
        <Logo />
        <h1>Set up your studio</h1>
        <WorkspaceForm done={switchTo} />
      </main>
    );
  if (!projects.data || !jobs.data) return <Loading />;
  const [area, id] = page.slice(1).split("/"),
    job = jobs.data.find((x) => x.id === id),
    p = projects.data.find(
      (x) => x.id === (area === "jobs" ? job?.project_id : id),
    );
  const studio = area === "studio" || (area === "jobs" && id);
  const manage = area === "settings";
  const body = studio ? (
    p ? (
      <Studio key={page} project={p} selected={job} />
    ) : (
      <p className="panel">
        Design unavailable in this workspace.{" "}
        <a href="/dashboard">Return to dashboard</a>
      </p>
    )
  ) : area === "projects" && id === "new" ? (
    <Wizard />
  ) : area === "projects" && id ? (
    p ? (
      <Project project={p} />
    ) : (
      <p>Project unavailable.</p>
    )
  ) : manage ? (
    <div className="narrow stack">
      <h1>{id === "account" ? "Account" : "Workspace settings"}</h1>
      <p>
        {w.name} · {prettyRole(w.role)} · {w.kind}
      </p>
      {id === "account" ? (
        <a href="/forgot-password">Reset password by email</a>
      ) : (
        <WorkspaceForm done={switchTo} />
      )}
      <button onClick={() => auth?.signOut({ scope: "local" })}>
        Sign out
      </button>
    </div>
  ) : (
    <Home key={area} area={area} />
  );
  return (
    <WorkspaceContext.Provider
      key={w.id}
      value={{
        w,
        projects: projects.data,
        jobs: jobs.data,
        limits: me.data.limits,
        experimental: me.data.experimental,
        switchTo,
        workspaces: list.data,
      }}
    >
      {studio ? (
        body
      ) : (
        <div className="shell">
          <header className="mobile">
            <Logo />
            <button aria-label="Menu" onClick={() => toggle(!menu)}>
              <Menu />
            </button>
          </header>
          <aside className={"side " + (menu ? "open" : "")}>
            <Logo />
            <select
              aria-label="Workspace"
              value={w.id}
              onChange={(e) => switchTo(e.target.value)}
            >
              {list.data.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.name}
                </option>
              ))}
            </select>
            {w.role !== "viewer" && (
              <button className="primary" onClick={() => a.go("/projects/new")}>
                <Plus />
                New design
              </button>
            )}
            <small>Workspace</small>
            {(
              [
                ["Dashboard", "dashboard", PanelsTopLeft],
                ["Projects", "projects", Folder],
                ["Jobs", "jobs", Layers],
                ["Exports", "exports", Download],
                ["Workspace settings", "settings/workspace", Settings],
              ] as const
            ).map(([t, path, I]) => (
              <button
                key={path}
                className={page === "/" + path ? "active" : ""}
                onClick={() => {
                  toggle(false);
                  a.go("/" + path);
                }}
              >
                <I />
                {t}
              </button>
            ))}
            <div className="grow" />
            <button onClick={() => a.go("/help")}>
              <HelpCircle />
              Help & limits
            </button>
            <button onClick={() => a.go("/settings/account")}>
              <span className="avatar">{w.name[0]}</span>Account · {w.role}
            </button>
            <button onClick={() => auth?.signOut({ scope: "local" })}>
              <LogOut />
              Sign out
            </button>
          </aside>
          <main className="content">{body}</main>
        </div>
      )}
    </WorkspaceContext.Provider>
  );
}
function prettyRole(s: string) {
  return s[0].toUpperCase() + s.slice(1);
}
function Private({ uid, page }: { uid: string; page: string }) {
  const [qc] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            retry: (n, e) =>
              n < 2 &&
              e instanceof Failure &&
              (e.status === 0 || e.status >= 500),
            staleTime: 15000,
            gcTime: 60000,
            refetchIntervalInBackground: false,
          },
        },
      }),
  );
  useEffect(() => () => qc.clear(), [qc]);
  return (
    <QueryClientProvider client={qc}>
      <Shell uid={uid} page={page} />
    </QueryClientProvider>
  );
}
export function StudioApp() {
  const page = usePathname(),
    router = useRouter(),
    [uid, set] = useState<string | null>();
  useEffect(() => {
    function expired() {
      set(null);
      void auth?.signOut({ scope: "local" });
      router.replace("/login");
    }
    const sub = auth?.onAuthStateChange((event, s) => {
      set(s?.user.id || null);
      if (event === "SIGNED_OUT") router.replace("/login");
    });
    if (!auth) queueMicrotask(() => set(null));
    window.addEventListener("expired", expired);
    return () => {
      sub?.data.subscription.unsubscribe();
      window.removeEventListener("expired", expired);
    };
  }, [router]);
  const pub = [
    "/",
    "/login",
    "/signup",
    "/forgot-password",
    "/help",
    "/auth/callback",
  ].includes(page);
  useEffect(() => {
    if (!pub && uid === null) router.replace("/login");
    if (
      uid &&
      page === "/auth/callback" &&
      !new URLSearchParams(location.search).has("recovery")
    )
      router.replace("/dashboard");
  }, [uid, page, pub, router]);
  if (page === "/") return <Landing />;
  if (page === "/help") return <Help />;
  if (pub) return <Login key={page} page={page} />;
  return uid ? <Private uid={uid} key={uid} page={page} /> : <Loading />;
}
