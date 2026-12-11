import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import {
  Link,
  NavLink,
  Navigate,
  Route,
  Routes,
  useLocation,
  useNavigate,
  useParams,
} from "react-router-dom";
import {
  Activity,
  ArrowDownLeft,
  ArrowDownUp,
  ArrowLeftRight,
  ArrowRight,
  ArrowUpRight,
  Bell,
  BriefcaseBusiness,
  Building2,
  Check,
  ChevronDown,
  CircleHelp,
  CreditCard,
  Download,
  Eye,
  EyeOff,
  FileText,
  Fingerprint,
  Gauge,
  HandCoins,
  Landmark,
  LayoutDashboard,
  LifeBuoy,
  LogOut,
  Menu,
  Plus,
  Search,
  Settings,
  ShieldCheck,
  Smartphone,
  Sparkles,
  UserRound,
  Wallet,
  X,
  Zap,
} from "lucide-react";
import api, { messageOf } from "./services/api.js";
const CashflowChart = lazy(() => import("./components/CashflowChart.jsx"));

const nav = [
  { label: "Overview", path: "/", icon: LayoutDashboard },
  { label: "Accounts", path: "/accounts", icon: Wallet },
  { label: "Cash desk", path: "/cash", icon: ArrowDownLeft },
  { label: "Transfer", path: "/transfer", icon: ArrowLeftRight },
  { label: "Beneficiaries", path: "/beneficiaries", icon: UserRound },
  { label: "Transactions", path: "/transactions", icon: Activity },
  { label: "Bill payments", path: "/bills", icon: FileText },
  { label: "Loans", path: "/loans", icon: HandCoins },
  { label: "Fixed deposits", path: "/deposits", icon: Landmark },
  { label: "My cards", path: "/cards", icon: CreditCard },
  { label: "Notifications", path: "/notifications", icon: Bell },
  { label: "My profile", path: "/profile", icon: Fingerprint },
];
const money = (n) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(n || 0));
const date = (d) =>
  d
    ? new Date(d).toLocaleDateString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
      })
    : "—";
const titleCase = (s) =>
  (s || "").replaceAll("_", " ").replace(/\b\w/g, (x) => x.toUpperCase());
function useApi(path, initial = []) {
  const [data, setData] = useState(initial),
    [loading, setLoading] = useState(true),
    [error, setError] = useState("");
  const refresh = async () => {
    setLoading(true);
    try {
      const r = await api.get(path);
      setData(r.data);
      setError("");
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => {
    refresh();
  }, [path]);
  return { data, setData, loading, error, refresh };
}
function Toast({ text, onClose }) {
  useEffect(() => {
    if (text) {
      const t = setTimeout(onClose, 4500);
      return () => clearTimeout(t);
    }
  }, [text]);
  return text ? (
    <div className="toast" role="status">
      <Check size={17} />
      {text}
      <button onClick={onClose} aria-label="Dismiss">
        <X size={16} />
      </button>
    </div>
  ) : null;
}
function App() {
  const [token, setToken] = useState(() =>
      localStorage.getItem("bankpro.access"),
    ),
    [user, setUser] = useState(null),
    [toast, setToast] = useState(""),
    [sidebar, setSidebar] = useState(false),
    [offline, setOffline] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  useEffect(() => {
    if (!token) return;
    api
      .get("/me/")
      .then((r) => {
        setUser(r.data);
        setOffline(false);
      })
      .catch(() => {
        setToken(null);
        setUser(null);
        localStorage.removeItem("bankpro.access");
        localStorage.removeItem("bankpro.refresh");
      });
  }, [token]);
  const login = async (email, password) => {
    const { data } = await api.post("/auth/token/", {
      username: email,
      password,
    });
    localStorage.setItem("bankpro.access", data.access);
    localStorage.setItem("bankpro.refresh", data.refresh);
    setToken(data.access);
    const me = await api.get("/me/");
    setUser(me.data);
    setOffline(false);
  };
  const logout = async () => {
    try {
      await api.post("/auth/logout/", {
        refresh: localStorage.getItem("bankpro.refresh"),
      });
    } catch {}
    localStorage.removeItem("bankpro.access");
    localStorage.removeItem("bankpro.refresh");
    setToken(null);
    setUser(null);
    navigate("/login");
  };
  useEffect(() => {
    api.get("/dashboard/").catch(() => setOffline(true));
  }, []);
  if (!token)
    return (
      <Routes>
        <Route
          path="/register"
          element={<AuthPage onLogin={login} register />}
        />
        <Route path="/forgot-password" element={<RecoveryPage />} />
        <Route
          path="/reset-password/:uid/:token"
          element={<RecoveryPage reset />}
        />
        <Route path="*" element={<AuthPage onLogin={login} />} />
      </Routes>
    );
  if (!user)
    return (
      <div className="loading">
        <div className="loader" />
        Securing your session…
      </div>
    );
  return (
    <div className="app-shell">
      <aside className={`sidebar ${sidebar ? "show" : ""}`}>
        <Link to="/" className="logo">
          <span className="logo-icon">
            <Landmark size={21} />
          </span>
          <span>
            bank<span>pro</span>
            <small>DEMO BANKING</small>
          </span>
        </Link>
        <div className="profile-mini">
          <div className="avatar">
            {(user.name || user.email).slice(0, 1).toUpperCase()}
          </div>
          <div>
            <strong>{user.name || user.email.split("@")[0]}</strong>
            <span>Personal account</span>
          </div>
          <ChevronDown size={15} />
        </div>
        <nav className="side-nav">
          {[
            ...nav,
            ...(user.is_staff
              ? [{ label: "Admin overview", path: "/admin", icon: Gauge }]
              : []),
          ].map(({ label, path, icon: Icon }) => (
            <NavLink
              key={path}
              to={path}
              onClick={() => setSidebar(false)}
              className={({ isActive }) => (isActive ? "active" : "")}
            >
              <Icon size={17} />
              {label}
              {label === "Notifications" && <NotifDot />}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-spacer" />
        <div className="help-card">
          <div className="help-icon">
            <LifeBuoy size={17} />
          </div>
          <strong>Need a hand?</strong>
          <p>Explore the demo guide and API docs.</p>
          <a
            href="http://127.0.0.1:8000/api/docs/"
            target="_blank"
            rel="noreferrer"
          >
            View API docs <ArrowUpRight size={13} />
          </a>
        </div>
        <button className="logout" onClick={logout}>
          <LogOut size={17} />
          Sign out
        </button>
        <div className="sidebar-foot">
          <ShieldCheck size={13} /> SECURE DEMO ENVIRONMENT
        </div>
      </aside>
      <div className="main-area">
        <header className="topbar">
          <button
            className="mobile-menu"
            onClick={() => setSidebar(!sidebar)}
            aria-label="Toggle menu"
          >
            <Menu />
          </button>
          <div className="breadcrumbs">
            BankPro <span>/</span>{" "}
            <b>
              {nav.find((n) => n.path === location.pathname)?.label ||
                "Overview"}
            </b>
          </div>
          <div className="top-actions">
            <span className="demo-badge">
              <span />
              SIMULATION
            </span>
            <Link
              to="/notifications"
              className="icon-btn"
              aria-label="Notifications"
            >
              <Bell size={18} />
              <NotifDot />
            </Link>
            <button className="top-avatar" onClick={() => navigate("/profile")}>
              {(user.name || user.email).slice(0, 1).toUpperCase()}
            </button>
          </div>
        </header>
        {offline && (
          <div className="offline-banner">
            <CircleHelp size={15} /> API server is offline. Start the backend to
            load your banking data. <code>python manage.py runserver</code>
            <button onClick={() => setOffline(false)}>
              <X size={14} />
            </button>
          </div>
        )}
        <main className="content">
          <Routes>
            <Route
              path="/"
              element={<Dashboard toast={setToast} user={user} />}
            />
            <Route path="/accounts" element={<Accounts toast={setToast} />} />
            <Route path="/cash" element={<CashDesk toast={setToast} />} />
            <Route path="/transfer" element={<Transfer toast={setToast} />} />
            <Route
              path="/beneficiaries"
              element={<Beneficiaries toast={setToast} />}
            />
            <Route path="/transactions" element={<Transactions />} />
            <Route path="/bills" element={<Bills toast={setToast} />} />
            <Route path="/loans" element={<Loans toast={setToast} />} />
            <Route path="/deposits" element={<Deposits toast={setToast} />} />
            <Route path="/cards" element={<Cards toast={setToast} />} />
            <Route
              path="/notifications"
              element={<Notifications toast={setToast} />}
            />
            <Route
              path="/profile"
              element={
                <Profile
                  toast={setToast}
                  user={user}
                  setUser={setUser}
                  onLogout={logout}
                />
              }
            />
            <Route
              path="/admin"
              element={user.is_staff ? <AdminOverview /> : <Navigate to="/" />}
            />
            <Route path="*" element={<NotFound />} />
          </Routes>
        </main>
        <footer className="app-footer">
          <span>© 2026 BankPro · Demo digital banking environment</span>
          <span>
            <ShieldCheck size={13} /> SIMULATED TRANSACTIONS · NO REAL FUNDS
          </span>
        </footer>
      </div>
      <Toast text={toast} onClose={() => setToast("")} />
    </div>
  );
}
function NotifDot() {
  return <i className="notif-dot" />;
}
function AuthPage({ onLogin, register = false }) {
  const [form, setForm] = useState({
      email: "customer1@demobank.test",
      password: "Demo@123",
      first_name: "",
      last_name: "",
      phone: "",
      address: "",
      date_of_birth: "",
      gender: "",
      pan_number: "",
      confirm_password: "",
      transaction_pin: "",
      confirm_transaction_pin: "",
    }),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [show, setShow] = useState(false),
    nav = useNavigate();
  const change = (e) => setForm({ ...form, [e.target.name]: e.target.value });
  const submit = async (e) => {
    e.preventDefault();
    if (register && form.transaction_pin !== form.confirm_transaction_pin) {
      setError("Transaction PIN and confirmation do not match.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      if (register) {
        await api.post("/auth/register/", { ...form });
        await onLogin(form.email, form.password);
      } else await onLogin(form.email, form.password);
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="auth-layout">
      <section className="auth-promo">
        <Link to="/login" className="logo light">
          <span className="logo-icon">
            <Landmark size={21} />
          </span>
          <span>
            bank<span>pro</span>
            <small>DEMO BANKING</small>
          </span>
        </Link>
        <div className="promo-content">
          <span className="eyebrow">
            <Sparkles size={14} /> YOUR MONEY, IN GOOD HANDS
          </span>
          <h1>
            Banking made
            <br />
            clearer<span>.</span>
          </h1>
          <p>
            A smarter way to explore your everyday banking. All transactions
            here are safely simulated.
          </p>
          <div className="promo-stats">
            <div>
              <strong>01</strong>
              <span>YOUR ACCOUNTS</span>
            </div>
            <div>
              <strong>24/7</strong>
              <span>ALWAYS IN CONTROL</span>
            </div>
          </div>
        </div>
        <div className="promo-orb orb-one" />
        <div className="promo-orb orb-two" />
        <div className="promo-foot">
          BANKPRO DIGITAL · SIMULATED FINANCIAL EXPERIENCE
        </div>
      </section>
      <section className="auth-form-wrap">
        <form className="auth-form" onSubmit={submit}>
          <span className="eyebrow">
            {register ? "GET STARTED" : "WELCOME BACK"}
          </span>
          <h2>{register ? "Create your account" : "Sign in to BankPro"}</h2>
          <p>
            {register
              ? "Set up your secure demo profile in a minute."
              : "Access your personal banking dashboard."}
          </p>
          {register && (
            <div className="field-row">
              <Field label="First name">
                <input
                  required
                  name="first_name"
                  value={form.first_name}
                  onChange={change}
                />
              </Field>
              <Field label="Last name">
                <input
                  required
                  name="last_name"
                  value={form.last_name}
                  onChange={change}
                />
              </Field>
            </div>
          )}
          <Field label="Email address">
            <input
              required
              type="email"
              name="email"
              value={form.email}
              onChange={change}
              autoComplete="username"
            />
          </Field>
          {register && (
            <Field label="Phone number">
              <input
                name="phone"
                value={form.phone}
                onChange={change}
                autoComplete="tel"
              />
            </Field>
          )}
          {register && (
            <>
              <Field label="Date of birth">
                <input
                  type="date"
                  name="date_of_birth"
                  value={form.date_of_birth}
                  onChange={change}
                />
              </Field>
              <Field label="Address">
                <textarea
                  rows="2"
                  name="address"
                  value={form.address}
                  onChange={change}
                />
              </Field>
              <div className="field-row">
                <Field label="Gender (optional)">
                  <select name="gender" value={form.gender} onChange={change}>
                    <option value="">Prefer not to say</option>
                    <option>Female</option>
                    <option>Male</option>
                    <option>Non-binary</option>
                    <option>Self-described</option>
                  </select>
                </Field>
                <Field label="PAN (demo only)">
                  <input
                    name="pan_number"
                    value={form.pan_number}
                    maxLength={10}
                    onChange={change}
                    placeholder="ABCDE1234F"
                  />
                </Field>
              </div>
            </>
          )}
          <Field label="Password">
            <div className="password-field">
              <input
                required
                minLength={8}
                type={show ? "text" : "password"}
                name="password"
                value={form.password}
                onChange={change}
                autoComplete={register ? "new-password" : "current-password"}
              />
              <button
                type="button"
                onClick={() => setShow(!show)}
                aria-label="Toggle password visibility"
              >
                {show ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>
          </Field>
          {register && (
            <>
              <Field label="Confirm password">
                <input
                  required
                  type="password"
                  name="confirm_password"
                  value={form.confirm_password}
                  onChange={change}
                />
              </Field>
              <Field label="Transaction PIN (6 digits)">
                <input
                  required
                  type="password"
                  inputMode="numeric"
                  pattern="[0-9]{6}"
                  minLength={6}
                  maxLength={6}
                  name="transaction_pin"
                  value={form.transaction_pin}
                  onChange={change}
                />
              </Field>
              <Field label="Confirm transaction PIN">
                <input
                  required
                  type="password"
                  inputMode="numeric"
                  pattern="[0-9]{6}"
                  minLength={6}
                  maxLength={6}
                  name="confirm_transaction_pin"
                  value={form.confirm_transaction_pin}
                  onChange={change}
                />
              </Field>
            </>
          )}
          {error && (
            <div className="error-box" role="alert">
              {error}
            </div>
          )}
          <button className="btn-primary full" disabled={busy}>
            {busy
              ? "Please wait…"
              : register
                ? "Create secure account"
                : "Sign in securely"}
            <ArrowRight size={16} />
          </button>
          {!register && (
            <Link className="text-action" to="/forgot-password">
              Forgot your password?
            </Link>
          )}
          {!register && (
            <div className="demo-hint">
              <Sparkles size={15} />
              <span>
                <b>Try the demo account</b>
                <br />
                customer1@demobank.test · Demo@123
              </span>
              <button
                type="button"
                onClick={() =>
                  setForm({
                    ...form,
                    email: "customer1@demobank.test",
                    password: "Demo@123",
                  })
                }
              >
                Use demo
              </button>
            </div>
          )}
          <p className="auth-switch">
            {register ? "Already have an account?" : "New to BankPro?"}{" "}
            <button
              type="button"
              onClick={() => nav(register ? "/login" : "/register")}
            >
              {register ? "Sign in" : "Create an account"}
            </button>
          </p>
          <p className="legal-note">
            <ShieldCheck size={13} /> Demo only. No real bank, money transfer,
            or deposit service.
          </p>
        </form>
      </section>
    </div>
  );
}
function Field({ label, children }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
    </label>
  );
}
function RecoveryPage({ reset = false }) {
  const { uid, token } = useParams();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      if (reset) {
        await api.post("/auth/password/reset/", { uid, token, password });
        setMessage(
          "Password reset. You can now sign in with your new password.",
        );
      } else {
        const { data } = await api.post("/auth/password/forgot/", { email });
        setMessage(
          data.detail + " In local demo mode, check the Django server console.",
        );
      }
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="recovery-page">
      <Link to="/login" className="logo">
        <span className="logo-icon">
          <Landmark size={21} />
        </span>
        <span>
          bank<span>pro</span>
          <small>DEMO BANKING</small>
        </span>
      </Link>
      <form className="auth-form" onSubmit={submit}>
        <span className="eyebrow">ACCOUNT RECOVERY</span>
        <h2>{reset ? "Choose a new password" : "Reset your password"}</h2>
        <p>
          {reset
            ? "Set a new password for your BankPro demo account."
            : "Enter your email and we’ll send a reset link if the account exists."}
        </p>
        {reset ? (
          <Field label="New password">
            <input
              required
              type="password"
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </Field>
        ) : (
          <Field label="Email address">
            <input
              required
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </Field>
        )}
        {error && <div className="error-box">{error}</div>}
        {message && <div className="success-box">{message}</div>}
        <button className="btn-primary full" disabled={busy}>
          {busy ? "Working…" : reset ? "Update password" : "Send reset link"}
          <ArrowRight size={16} />
        </button>
        <button
          className="btn-link"
          type="button"
          onClick={() => navigate("/login")}
        >
          Back to sign in
        </button>
      </form>
    </div>
  );
}
function Heading({ eyebrow, title, sub, action }) {
  return (
    <div className="page-heading">
      <div>
        <span className="eyebrow">{eyebrow}</span>
        <h1>{title}</h1>
        {sub && <p>{sub}</p>}
      </div>
      {action}
    </div>
  );
}
function Panel({ title, sub, action, children, className = "" }) {
  return (
    <section className={`panel ${className}`}>
      <div className="panel-heading">
        <div>
          <h3>{title}</h3>
          {sub && <p>{sub}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}
function Loading({ error, retry }) {
  return (
    <div className="empty-state">
      {error ? (
        <>
          <CircleHelp />
          <p>{error}</p>
          {retry && (
            <button className="btn-soft" onClick={retry}>
              Try again
            </button>
          )}
        </>
      ) : (
        <div className="loader" />
      )}
    </div>
  );
}
function Dashboard({ user }) {
  const { data: d, loading, error, refresh } = useApi("/dashboard/", {});
  const chart = useMemo(() => {
    return (d.weekly_cashflow || []).map((day) => ({
      key: new Date(`${day.date}T12:00:00`).toLocaleDateString("en", {
        weekday: "short",
      }),
      incoming: Number(day.incoming),
      outgoing: Number(day.outgoing),
    }));
  }, [d.weekly_cashflow]);
  const quick = [
    ["Transfer money", "/transfer", ArrowUpRight],
    ["Pay a bill", "/bills", FileText],
    ["Deposit or withdraw", "/cash", ArrowDownLeft],
    ["Open deposit", "/deposits", Plus],
    ["View statement", "/transactions", ArrowDownUp],
  ];
  return (
    <>
      <div className="welcome-row">
        <div>
          <span className="eyebrow">
            {new Date()
              .toLocaleDateString("en-IN", {
                weekday: "long",
                day: "2-digit",
                month: "long",
                year: "numeric",
              })
              .toUpperCase()}
          </span>
          <h1>
            Good morning,{" "}
            {d.customer_name || user.name?.split(" ")[0] || "there"}{" "}
            <span>✳</span>
          </h1>
          <p>
            Customer ID {d.customer_id || "—"} ·{" "}
            {d.account_status || "Loading account status"}
          </p>
        </div>
        <Link className="btn-soft" to="/accounts">
          <Wallet size={16} /> Manage accounts
        </Link>
      </div>
      {error && <div className="error-box">{error}</div>}
      <div className="balance-grid">
        <div className="balance-card total">
          <div className="card-label">
            <span>TOTAL ACCOUNT BALANCE</span>
            <span className="balance-card-icon">
              <Wallet size={18} />
            </span>
          </div>
          <strong>{money(d.total_balance)}</strong>
          <div className="balance-foot">
            <span>
              <span className="status-live" /> Across {d.accounts?.length || 0}{" "}
              accounts
            </span>
            <span>Updated just now</span>
          </div>
          <div className="balance-decoration" />
        </div>
        <StatCard
          label="Savings balance"
          value={money(d.savings_balance)}
          icon={Wallet}
          tone="mint"
          foot="Interest earning accounts"
        />
        <StatCard
          label="Current balance"
          value={money(d.current_balance)}
          icon={Building2}
          tone="blue"
          foot="Current accounts"
        />
        <StatCard
          label="Monthly income"
          value={money(d.monthly_income)}
          icon={ArrowDownLeft}
          tone="purple"
          foot="Received this month"
        />
      </div>
      <div className="dashboard-total-grid">
        <StatCard
          label="Total deposits"
          value={money(d.total_deposits)}
          icon={ArrowDownLeft}
          tone="mint"
          foot="All completed deposits"
        />
        <StatCard
          label="Total withdrawals"
          value={money(d.total_withdrawals)}
          icon={ArrowUpRight}
          tone="blue"
          foot="All completed withdrawals"
        />
        <StatCard
          label="Transfers sent"
          value={money(d.total_transfers_sent)}
          icon={ArrowLeftRight}
          tone="purple"
          foot="Completed external transfers"
        />
      </div>
      <div className="dashboard-grid">
        <Panel
          title="Cash flow"
          sub="Your account activity over the last 7 days"
          action={
            <button className="select-chip">
              This week <ChevronDown size={13} />
            </button>
          }
          className="cashflow-panel"
        >
          <div className="legend">
            <span>
              <i className="legend-in" /> Money in
            </span>
            <span>
              <i className="legend-out" /> Money out
            </span>
            <b>
              {money(d.monthly_expenses)} <small>spent this month</small>
            </b>
          </div>
          <div className="chart">
            <Suspense
              fallback={
                <div className="chart-loading">
                  <div className="loader" />
                </div>
              }
            >
              <CashflowChart data={chart} money={money} />
            </Suspense>
          </div>
        </Panel>
        <Panel
          title="Quick actions"
          sub="What would you like to do?"
          className="quick-panel"
        >
          <div className="quick-grid">
            {quick.map(([n, p, I]) => (
              <Link to={p} key={n}>
                <span>
                  <I size={18} />
                </span>
                <b>{n}</b>
                <ArrowRight size={14} />
              </Link>
            ))}
          </div>
          <div className="safe-note">
            <ShieldCheck size={15} /> All operations are simulated in this demo.
          </div>
        </Panel>
      </div>
      <Panel
        title="Recent transactions"
        sub="A quick look at your latest activity"
        action={
          <Link className="text-action" to="/transactions">
            View all <ArrowRight size={14} />
          </Link>
        }
      >
        <TransactionTable
          rows={
            Array.isArray(d.recent_transactions) ? d.recent_transactions : []
          }
          compact
        />
      </Panel>
    </>
  );
}
function StatCard({ label, value, icon: Icon, tone, foot }) {
  return (
    <div className="stat-card">
      <div className={`stat-icon ${tone}`}>
        <Icon size={18} />
      </div>
      <span>{label}</span>
      <strong>{value || money(0)}</strong>
      <small>{foot}</small>
    </div>
  );
}
function TransactionTable({ rows = [], compact = false }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>TRANSACTION</th>
            <th>DATE</th>
            <th>REFERENCE</th>
            <th>STATUS</th>
            <th className="align-right">AMOUNT</th>
          </tr>
        </thead>
        <tbody>
          {rows.length ? (
            rows.map((t) => (
              <tr key={t.id}>
                <td>
                  <div className="transaction-cell">
                    <span
                      className={`transaction-icon ${t.direction === "credit" ? "credit" : "debit"}`}
                    >
                      {t.direction === "credit" ? (
                        <ArrowDownLeft size={16} />
                      ) : (
                        <ArrowUpRight size={16} />
                      )}
                    </span>
                    <span>
                      <b>{titleCase(t.description || t.kind)}</b>
                      <small>{titleCase(t.kind)}</small>
                    </span>
                  </div>
                </td>
                <td>{date(t.created_at)}</td>
                <td className="mono">{t.reference}</td>
                <td>
                  <span className={`pill ${t.status}`}>
                    {titleCase(t.status)}
                  </span>
                </td>
                <td
                  className={`align-right amount ${t.direction === "credit" ? "positive" : ""}`}
                >
                  {t.direction === "credit" ? "+" : "−"}
                  {money(t.amount)}
                </td>
              </tr>
            ))
          ) : (
            <tr>
              <td colSpan="5">
                <div className="table-empty">
                  <Activity size={19} />
                  <span>
                    {compact
                      ? "Your activity will show up here."
                      : "No transactions match these filters."}
                  </span>
                </div>
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
function Accounts({ toast }) {
  const { data: accounts, loading, error, refresh } = useApi("/accounts/");
  const [modal, setModal] = useState(false),
    [kind, setKind] = useState("savings"),
    [busy, setBusy] = useState(false);
  const create = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post("/accounts/", { account_type: kind });
      toast("New " + kind + " account opened.");
      setModal(false);
      refresh();
    } catch (e) {
      toast(messageOf(e));
    } finally {
      setBusy(false);
    }
  };
  const close = async (id) => {
    if (!confirm("Request closure of this zero-balance demo account?")) return;
    try {
      await api.delete(`/accounts/${id}/`);
      toast("Account closed.");
      refresh();
    } catch (e) {
      toast(messageOf(e));
    }
  };
  return (
    <>
      <Heading
        eyebrow="YOUR MONEY, ORGANIZED"
        title="My accounts"
        sub="Manage your savings and current accounts in one place."
        action={
          <button className="btn-primary" onClick={() => setModal(true)}>
            <Plus size={16} /> Open an account
          </button>
        }
      />
      {error && <Loading error={error} retry={refresh} />}
      <div className="account-grid">
        {accounts.map((a) => (
          <article className="account-card" key={a.id}>
            <div className="account-top">
              <span className={`account-type-icon ${a.account_type}`}>
                <Wallet size={20} />
              </span>
              <span className={`pill ${a.status}`}>{titleCase(a.status)}</span>
            </div>
            <span className="account-type">
              {titleCase(a.account_type)} account
            </span>
            <strong>{money(a.balance)}</strong>
            <div className="account-number">
              Account number <b>•••• {a.account_number.slice(-4)}</b>
              <button
                onClick={() =>
                  navigator.clipboard
                    ?.writeText(a.account_number)
                    .then(() => toast("Account number copied."))
                }
              >
                <Eye size={14} /> Show / copy
              </button>
            </div>
            <div className="account-meta">
              <span>
                IFSC <b>{a.ifsc}</b>
              </span>
              <span>
                Opened <b>{date(a.created_at)}</b>
              </span>
            </div>
            <div className="account-actions">
              <Link to="/transactions">
                Statement <ArrowRight size={14} />
              </Link>
              <button onClick={() => close(a.id)}>Close request</button>
            </div>
          </article>
        ))}
      </div>
      {loading && !accounts.length && <Loading />}
      {modal && (
        <Modal title="Open a new account" close={() => setModal(false)}>
          <p className="modal-copy">
            Add another demo account to organize your funds.
          </p>
          <form onSubmit={create}>
            <Field label="Account type">
              <select value={kind} onChange={(e) => setKind(e.target.value)}>
                <option value="savings">Savings account</option>
                <option value="current">Current account</option>
              </select>
            </Field>
            <p className="helper">A new account opens with a ₹0.00 balance.</p>
            <button className="btn-primary full" disabled={busy}>
              Open account <ArrowRight size={16} />
            </button>
          </form>
        </Modal>
      )}
    </>
  );
}
function Modal({ title, close, children }) {
  return (
    <div
      className="modal-backdrop"
      onMouseDown={(e) => e.target === e.currentTarget && close()}
    >
      <section className="modal">
        <header>
          <h2>{title}</h2>
          <button className="icon-btn" onClick={close} aria-label="Close">
            <X size={18} />
          </button>
        </header>
        {children}
      </section>
    </div>
  );
}
function AccountSelect({ accounts, value, onChange }) {
  return (
    <Field label="Pay from">
      <select required value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Choose an account</option>
        {accounts.map((a) => (
          <option key={a.id} value={a.id}>
            {titleCase(a.account_type)} •••• {a.account_number.slice(-4)} ·{" "}
            {money(a.balance)}
          </option>
        ))}
      </select>
    </Field>
  );
}
function PinField({ value, onChange }) {
  return (
    <Field label="Transaction PIN">
      <input
        type="password"
        required
        inputMode="numeric"
        minLength={6}
        maxLength={6}
        pattern="[0-9]{6}"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="6 digit PIN"
      />
    </Field>
  );
}
function CashDesk({ toast }) {
  const { data: accounts, refresh: refreshAccounts } = useApi("/accounts/");
  const [form, setForm] = useState({
    kind: "deposit",
    channel: "cash",
    account_id: "",
    amount: "",
    transaction_pin: "",
  });
  const [busy, setBusy] = useState(false);
  const [receipt, setReceipt] = useState(null);
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      const { data } = await api.post("/cash/", {
        ...form,
        amount: Number(form.amount),
        idempotency_key: crypto.randomUUID(),
      });
      if (data.status !== "completed") {
        toast(`This action was not completed. Reference ${data.reference}.`);
        return;
      }
      setReceipt(data);
      toast(`${titleCase(form.kind)} simulated successfully.`);
      refreshAccounts();
      setForm({ ...form, amount: "", transaction_pin: "" });
    } catch (e) {
      toast(messageOf(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <Heading
        eyebrow="CASH SERVICES · SIMULATED"
        title="Deposit or withdraw"
        sub="Record a demo cash, counter, bank, or ATM action against one of your accounts."
      />
      <div className="form-layout">
        <Panel
          title="Cash desk"
          sub="No real cash or banking network is involved."
        >
          <form className="bank-form" onSubmit={submit}>
            <Field label="Action">
              <select
                value={form.kind}
                onChange={(e) =>
                  setForm({ ...form, kind: e.target.value, channel: "cash" })
                }
              >
                <option value="deposit">Deposit</option>
                <option value="withdrawal">Withdrawal</option>
              </select>
            </Field>
            <Field label="Channel">
              <select
                value={form.channel}
                onChange={(e) => setForm({ ...form, channel: e.target.value })}
              >
                {(form.kind === "deposit"
                  ? ["cash", "bank", "upi"]
                  : ["cash", "ATM"]
                ).map((x) => (
                  <option key={x} value={x}>
                    {titleCase(x)}
                  </option>
                ))}
              </select>
            </Field>
            <AccountSelect
              accounts={accounts}
              value={form.account_id}
              onChange={(v) => setForm({ ...form, account_id: v })}
            />
            <Field label="Amount">
              <div className="money-input">
                <span>₹</span>
                <input
                  type="number"
                  min="0.01"
                  step="0.01"
                  required
                  value={form.amount}
                  onChange={(e) => setForm({ ...form, amount: e.target.value })}
                  placeholder="0.00"
                />
              </div>
            </Field>
            <PinField
              value={form.transaction_pin}
              onChange={(v) => setForm({ ...form, transaction_pin: v })}
            />
            <div className="limit-note">
              <ShieldCheck size={14} /> The amount and account balance update
              atomically in the demo ledger.
            </div>
            <button className="btn-primary full" disabled={busy}>
              {busy ? "Processing…" : `Confirm ${form.kind}`}
              <ArrowRight size={16} />
            </button>
          </form>
        </Panel>
        <Panel title="How this works" sub="A safe local demonstration">
          <div className="security-list">
            <div>
              <ArrowDownLeft />
              <span>
                <b>Deposits</b>
                <small>
                  Add simulated cash, bank, or UPI funds to the selected
                  account.
                </small>
              </span>
            </div>
            <div>
              <ArrowUpRight />
              <span>
                <b>Withdrawals</b>
                <small>
                  Check available balance, account status, minimum balance, and
                  daily limits before recording a debit.
                </small>
              </span>
            </div>
            <div>
              <Activity />
              <span>
                <b>Audit trail</b>
                <small>
                  Each action creates a unique reference, ledger entry, and
                  notification.
                </small>
              </span>
            </div>
          </div>
        </Panel>
      </div>
      {receipt && (
        <Modal title="Cash action receipt" close={() => setReceipt(null)}>
          <div className="receipt">
            <span className="receipt-success">
              <Check size={22} />
            </span>
            <h3>{titleCase(receipt.kind)} complete</h3>
            <strong>{money(receipt.amount)}</strong>
            <p>{receipt.description}</p>
            <div>
              <span>Reference</span>
              <b className="mono">{receipt.reference}</b>
            </div>
            <div>
              <span>Status</span>
              <b className="pill completed">Completed</b>
            </div>
            <button className="btn-soft full" onClick={() => setReceipt(null)}>
              Done
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}
function Transfer({ toast }) {
  const { data: accounts, refresh: refreshAccounts } = useApi("/accounts/"),
    { data: bens } = useApi("/beneficiaries/");
  const [form, setForm] = useState({
      from_account_id: "",
      recipient: "",
      amount: "",
      remarks: "",
      method: "IMPS",
      transaction_pin: "",
    }),
    [busy, setBusy] = useState(false),
    [receipt, setReceipt] = useState(null);
  const change = (e) => setForm({ ...form, [e.target.name]: e.target.value });
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      const [targetType, targetId] = form.recipient.split(":");
      const destination =
        targetType === "beneficiary"
          ? { beneficiary_id: Number(targetId) }
          : { to_account_id: Number(targetId) };
      const { data } = await api.post("/transfer/", {
        from_account_id: form.from_account_id,
        ...destination,
        amount: Number(form.amount),
        remarks: form.remarks,
        method: form.method,
        transaction_pin: form.transaction_pin,
        idempotency_key: crypto.randomUUID(),
      });
      if (data.status !== "completed") {
        toast(`This transfer was not completed. Reference ${data.reference}.`);
        return;
      }
      setReceipt(data);
      toast("Transfer simulated successfully.");
      refreshAccounts();
      setForm({
        ...form,
        amount: "",
        recipient: "",
        remarks: "",
        transaction_pin: "",
      });
    } catch (e) {
      toast(messageOf(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <Heading
        eyebrow="MOVE MONEY, MINDFULLY"
        title="Transfer money"
        sub="Send funds to your own account or a saved BankPro beneficiary."
      />
      <div className="form-layout">
        <Panel
          title="Transfer details"
          sub="Transfers are simulated and do not use real banking networks."
          className="form-panel"
        >
          <form onSubmit={submit} className="bank-form">
            <AccountSelect
              accounts={accounts}
              value={form.from_account_id}
              onChange={(v) => setForm({ ...form, from_account_id: v })}
            />
            <Field label="Send to">
              <select
                required
                name="recipient"
                value={form.recipient}
                onChange={change}
              >
                <option value="">
                  Choose your account or a saved beneficiary
                </option>
                <optgroup label="My accounts">
                  {accounts
                    .filter((a) => a.status === "active")
                    .map((a) => (
                      <option key={a.id} value={`account:${a.id}`}>
                        {titleCase(a.account_type)} ••••{" "}
                        {a.account_number.slice(-4)}
                      </option>
                    ))}
                </optgroup>
                <optgroup label="Saved beneficiaries">
                  {bens.map((b) => (
                    <option key={b.id} value={`beneficiary:${b.id}`}>
                      {b.nickname || b.name || "BankPro customer"} ·{" "}
                      {b.masked_account}
                    </option>
                  ))}
                </optgroup>
              </select>
            </Field>
            <Field label="Transfer amount">
              <div className="money-input">
                <span>₹</span>
                <input
                  required
                  min="0.01"
                  step="0.01"
                  type="number"
                  name="amount"
                  value={form.amount}
                  onChange={change}
                  placeholder="0.00"
                />
              </div>
            </Field>
            <div className="field-row">
              <Field label="Transfer method">
                <select name="method" value={form.method} onChange={change}>
                  <option>IMPS</option>
                  <option>NEFT</option>
                  <option>RTGS</option>
                </select>
              </Field>
              <Field label="Remarks">
                <input
                  name="remarks"
                  value={form.remarks}
                  onChange={change}
                  maxLength={180}
                  placeholder="What is it for?"
                />
              </Field>
            </div>
            <PinField
              value={form.transaction_pin}
              onChange={(v) => setForm({ ...form, transaction_pin: v })}
            />
            <div className="limit-note">
              <ShieldCheck size={15} /> Demo transfer limit: ₹1,00,000 per
              transaction.
            </div>
            <button className="btn-primary full" disabled={busy}>
              {busy ? "Processing…" : "Review & transfer"}{" "}
              <ArrowRight size={16} />
            </button>
          </form>
        </Panel>
        <aside className="transfer-aside">
          <div className="aside-highlight">
            <div>
              <ArrowLeftRight size={19} />
            </div>
            <h3>Fast, secure, simulated.</h3>
            <p>
              BankPro transfers run within this demo database. No money moves
              through a real bank.
            </p>
          </div>
          <Panel title="Saved beneficiaries" sub={`${bens.length} saved`}>
            <div className="beneficiary-mini">
              {bens.slice(0, 4).map((b) => (
                <div key={b.id}>
                  <span className="avatar small">
                    {(b.name || "B").slice(0, 1)}
                  </span>
                  <span>
                    <b>{b.nickname || b.name || "Beneficiary"}</b>
                    <small>{b.masked_account}</small>
                  </span>
                  <ChevronDown size={14} />
                </div>
              ))}
              {!bens.length && (
                <p className="empty-inline">
                  Add a beneficiary before sending money.
                </p>
              )}
              <Link to="/beneficiaries" className="text-action">
                Manage beneficiaries <ArrowRight size={13} />
              </Link>
            </div>
          </Panel>
        </aside>
      </div>
      {receipt && (
        <Modal title="Transfer receipt" close={() => setReceipt(null)}>
          <div className="receipt">
            <span className="receipt-success">
              <Check size={22} />
            </span>
            <h3>Transfer completed</h3>
            <strong>{money(receipt.amount)}</strong>
            <p>{receipt.description}</p>
            <div>
              <span>Reference</span>
              <b className="mono">{receipt.reference}</b>
            </div>
            <div>
              <span>Status</span>
              <b className="pill completed">Completed</b>
            </div>
            <div>
              <span>Method</span>
              <b>{receipt.channel}</b>
            </div>
            <button className="btn-soft full" onClick={() => setReceipt(null)}>
              Done
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}
function Beneficiaries({ toast }) {
  const { data: rows, loading, error, refresh } = useApi("/beneficiaries/");
  const [form, setForm] = useState({
      account_number: "",
      confirm_account_number: "",
      nickname: "",
    }),
    [busy, setBusy] = useState(false);
  const add = async (e) => {
    e.preventDefault();
    if (form.account_number !== form.confirm_account_number) {
      toast("The account numbers do not match.");
      return;
    }
    setBusy(true);
    try {
      await api.post("/beneficiaries/", {
        account_number: form.account_number,
        nickname: form.nickname,
      });
      setForm({ account_number: "", confirm_account_number: "", nickname: "" });
      toast("Beneficiary added securely.");
      refresh();
    } catch (e) {
      toast(messageOf(e));
    } finally {
      setBusy(false);
    }
  };
  const del = async (id) => {
    if (!confirm("Remove this beneficiary?")) return;
    try {
      await api.delete(`/beneficiaries/${id}/`);
      toast("Beneficiary removed.");
      refresh();
    } catch (e) {
      toast(messageOf(e));
    }
  };
  return (
    <>
      <Heading
        eyebrow="PEOPLE YOU PAY"
        title="Beneficiaries"
        sub="Manage trusted BankPro recipients before sending money."
      />
      <div className="form-layout">
        <Panel
          title="Add beneficiary"
          sub="Enter and confirm another BankPro customer's account number."
        >
          <form className="bank-form" onSubmit={add}>
            <Field label="Account number">
              <input
                required
                minLength={12}
                maxLength={14}
                pattern="[0-9]{12,14}"
                value={form.account_number}
                onChange={(e) =>
                  setForm({ ...form, account_number: e.target.value })
                }
                placeholder="12–14 digit account number"
              />
            </Field>
            <Field label="Confirm account number">
              <input
                required
                minLength={12}
                maxLength={14}
                pattern="[0-9]{12,14}"
                value={form.confirm_account_number}
                onChange={(e) =>
                  setForm({ ...form, confirm_account_number: e.target.value })
                }
                placeholder="Re-enter account number"
              />
            </Field>
            <Field label="Nickname (optional)">
              <input
                maxLength={80}
                value={form.nickname}
                onChange={(e) => setForm({ ...form, nickname: e.target.value })}
                placeholder="e.g. Rent, Family"
              />
            </Field>
            <button className="btn-primary full" disabled={busy}>
              Add beneficiary <Plus size={16} />
            </button>
          </form>
        </Panel>
        <Panel
          title="Your saved beneficiaries"
          sub={`${rows.length} recipients`}
          className="beneficiary-list"
        >
          {error ? (
            <Loading error={error} />
          ) : rows.length ? (
            rows.map((b) => (
              <div className="beneficiary-row" key={b.id}>
                <span className="avatar">
                  {(b.nickname || b.name || "B").slice(0, 1).toUpperCase()}
                </span>
                <div>
                  <b>{b.nickname || b.name || "BankPro customer"}</b>
                  <small>
                    {b.masked_account} · {b.name}
                  </small>
                </div>
                <button
                  className="icon-btn danger"
                  aria-label="Delete beneficiary"
                  onClick={() => del(b.id)}
                >
                  <X size={16} />
                </button>
              </div>
            ))
          ) : (
            <div className="empty-inline">
              Your saved recipients will appear here.
            </div>
          )}
        </Panel>
      </div>
    </>
  );
}
function Transactions() {
  const { data: accounts } = useApi("/accounts/");
  const [filters, setFilters] = useState({
      search: "",
      account_id: "",
      type: "",
      status: "",
      from: "",
      to: "",
      ordering: "-created_at",
    }),
    [rows, setRows] = useState([]),
    [page, setPage] = useState(1),
    [resultCount, setResultCount] = useState(0),
    [hasNext, setHasNext] = useState(false),
    [hasPrevious, setHasPrevious] = useState(false),
    [loading, setLoading] = useState(true),
    [error, setError] = useState("");
  const load = async () => {
    setLoading(true);
    try {
      const { data } = await api.get("/transactions/", {
        params: {
          ...Object.fromEntries(Object.entries(filters).filter(([, v]) => v)),
          page,
          page_size: 25,
        },
      });
      setRows(Array.isArray(data) ? data : data.results || []);
      setResultCount(Array.isArray(data) ? data.length : data.count || 0);
      setHasNext(Boolean(data.next));
      setHasPrevious(Boolean(data.previous));
      setError("");
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => {
    load();
  }, [JSON.stringify(filters), page]);
  const updateFilter = (key, value) => {
    setPage(1);
    setFilters({ ...filters, [key]: value });
  };
  const downloadStatement = async (format) => {
    try {
      const r = await api.get("/statement/", {
        params: {
          ...(format === "pdf" ? { output: "pdf" } : {}),
          from: filters.from || undefined,
          to: filters.to || undefined,
          account_id: filters.account_id || undefined,
        },
        responseType: "blob",
      });
      const url = URL.createObjectURL(r.data);
      const a = document.createElement("a");
      a.href = url;
      a.download =
        format === "pdf"
          ? "bankpro-demo-statement.pdf"
          : "bankpro-statement.csv";
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      alert(messageOf(e));
    }
  };
  return (
    <>
      <Heading
        eyebrow="YOUR MONEY, ACCOUNTED FOR"
        title="Transactions"
        sub="Search and filter your account activity."
        action={
          <div className="export-actions">
            <button
              className="btn-soft"
              onClick={() => downloadStatement("csv")}
            >
              <Download size={15} /> CSV
            </button>
            <button
              className="btn-soft"
              onClick={() => downloadStatement("pdf")}
            >
              <Download size={15} /> PDF
            </button>
          </div>
        }
      />
      <div className="filter-bar">
        <label className="search-field">
          <Search size={16} />
          <input
            placeholder="Search reference or description"
            value={filters.search}
            onChange={(e) => updateFilter("search", e.target.value)}
          />
        </label>
        <select
          value={filters.account_id}
          onChange={(e) => updateFilter("account_id", e.target.value)}
          aria-label="Filter by account"
        >
          <option value="">All accounts</option>
          {accounts.map((a) => (
            <option key={a.id} value={a.id}>
              {titleCase(a.account_type)} ···· {a.account_number.slice(-4)}
            </option>
          ))}
        </select>
        <select
          value={filters.type}
          onChange={(e) => updateFilter("type", e.target.value)}
        >
          <option value="">All types</option>
          {["transfer", "deposit", "withdrawal", "bill_payment"].map((x) => (
            <option key={x} value={x}>
              {titleCase(x)}
            </option>
          ))}
        </select>
        <select
          value={filters.status}
          onChange={(e) => updateFilter("status", e.target.value.toLowerCase())}
        >
          <option value="">All status</option>
          {["completed", "pending", "failed"].map((x) => (
            <option key={x}>{titleCase(x)}</option>
          ))}
        </select>
        <input
          type="date"
          value={filters.from}
          onChange={(e) => updateFilter("from", e.target.value)}
          aria-label="From date"
        />
        <input
          type="date"
          value={filters.to}
          onChange={(e) => updateFilter("to", e.target.value)}
          aria-label="To date"
        />
        <select
          value={filters.ordering}
          onChange={(e) => updateFilter("ordering", e.target.value)}
        >
          <option value="-created_at">Newest first</option>
          <option value="created_at">Oldest first</option>
          <option value="-amount">Largest first</option>
          <option value="amount">Smallest first</option>
        </select>
      </div>
      <Panel
        title="All activity"
        sub={`${resultCount} results · page ${page}`}
        className="table-panel"
      >
        {error ? (
          <Loading error={error} retry={load} />
        ) : loading ? (
          <Loading />
        ) : (
          <>
            <TransactionTable rows={rows} />
            <div className="pagination-controls">
              <button
                className="btn-soft"
                disabled={!hasPrevious || loading}
                onClick={() => setPage((value) => Math.max(1, value - 1))}
              >
                Previous
              </button>
              <span>{resultCount} transactions</span>
              <button
                className="btn-soft"
                disabled={!hasNext || loading}
                onClick={() => setPage((value) => value + 1)}
              >
                Next
              </button>
            </div>
          </>
        )}
      </Panel>
    </>
  );
}
function Bills({ toast }) {
  const { data: accounts } = useApi("/accounts/");
  const { data: history, refresh } = useApi("/bills/");
  const [form, setForm] = useState({
      category: "electricity",
      consumer_number: "",
      account_id: "",
      amount: "",
      scheduled_for: "",
    }),
    [busy, setBusy] = useState(false);
  const cancelSchedule = async (id) => {
    if (!confirm("Cancel this pending scheduled payment?")) return;
    try {
      await api.post(`/bills/${id}/cancel/`);
      toast("Scheduled bill cancelled.");
      refresh();
    } catch (e) {
      toast(messageOf(e));
    }
  };
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post("/bills/", {
        ...form,
        amount: Number(form.amount),
        scheduled_for: form.scheduled_for || null,
      });
      toast("Simulated bill payment complete.");
      setForm({ ...form, consumer_number: "", amount: "" });
      refresh();
    } catch (e) {
      toast(messageOf(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <Heading
        eyebrow="EVERYDAY PAYMENTS"
        title="Bill payments"
        sub="Pay recurring household bills in the BankPro simulation."
      />
      <div className="form-layout">
        <Panel
          title="Pay a bill"
          sub="Review details carefully before confirming."
        >
          <form className="bank-form" onSubmit={submit}>
            <Field label="Bill category">
              <select
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
              >
                {[
                  "electricity",
                  "water",
                  "mobile",
                  "broadband",
                  "gas",
                  "dth",
                  "credit_card",
                ].map((c) => (
                  <option key={c} value={c}>
                    {titleCase(c)}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Consumer / account number">
              <input
                required
                value={form.consumer_number}
                onChange={(e) =>
                  setForm({ ...form, consumer_number: e.target.value })
                }
                placeholder="Enter bill account reference"
              />
            </Field>
            <Field label="Payment amount">
              <div className="money-input">
                <span>₹</span>
                <input
                  type="number"
                  required
                  min="1"
                  step="0.01"
                  value={form.amount}
                  onChange={(e) => setForm({ ...form, amount: e.target.value })}
                  placeholder="0.00"
                />
              </div>
            </Field>
            <AccountSelect
              accounts={accounts}
              value={form.account_id}
              onChange={(v) => setForm({ ...form, account_id: v })}
            />
            <Field label="Schedule for (optional)">
              <input
                type="date"
                value={form.scheduled_for}
                onChange={(e) =>
                  setForm({ ...form, scheduled_for: e.target.value })
                }
              />
            </Field>
            <p className="limit-note">
              <Zap size={14} /> Bill payment is simulated; scheduled date is
              recorded for demo purposes.
            </p>
            <button className="btn-primary full" disabled={busy}>
              Confirm payment <ArrowRight size={16} />
            </button>
          </form>
        </Panel>
        <Panel title="Payment history" sub="Recent simulated bill payments">
          {history.length ? (
            history.map((x) => (
              <div className="simple-row" key={x.id}>
                <span className="stat-icon blue">
                  <FileText size={17} />
                </span>
                <span>
                  <b>{titleCase(x.category)}</b>
                  <small>
                    {x.consumer_number} · {date(x.created_at)} ·{" "}
                    <span className={`pill ${x.status}`}>
                      {titleCase(x.status)}
                    </span>
                  </small>
                </span>
                <strong>{money(x.amount)}</strong>
                {x.status === "pending" && (
                  <button
                    className="btn-link"
                    onClick={() => cancelSchedule(x.id)}
                  >
                    Cancel
                  </button>
                )}
              </div>
            ))
          ) : (
            <div className="empty-inline">
              Your bill payments will appear here.
            </div>
          )}
        </Panel>
      </div>
    </>
  );
}
function Loans({ toast }) {
  const { data: loans, refresh } = useApi("/loans/");
  const [f, setF] = useState({
      loan_type: "personal",
      amount: "500000",
      tenure_months: "36",
    }),
    [busy, setBusy] = useState(false);
  const p = Number(f.amount) || 0,
    n = Number(f.tenure_months) || 1,
    r = 0.105 / 12,
    emi = (p * r * (1 + r) ** n) / ((1 + r) ** n - 1);
  const apply = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post("/loans/", { ...f, amount: p, tenure_months: n });
      toast("Demo loan application submitted for review.");
      refresh();
    } catch (e) {
      toast(messageOf(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <Heading
        eyebrow="PLAN AHEAD"
        title="Loans"
        sub="Estimate monthly repayments and submit a demo application."
      />
      <div className="form-layout">
        <Panel
          title="Loan eligibility calculator"
          sub="Illustrative estimate only. Final terms are not offered by a real lender."
        >
          <form className="bank-form" onSubmit={apply}>
            <Field label="Loan type">
              <select
                value={f.loan_type}
                onChange={(e) => setF({ ...f, loan_type: e.target.value })}
              >
                {["personal", "home", "education", "vehicle"].map((x) => (
                  <option key={x} value={x}>
                    {titleCase(x)} loan
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Loan amount">
              <div className="money-input">
                <span>₹</span>
                <input
                  type="number"
                  min="1000"
                  step="1000"
                  value={f.amount}
                  onChange={(e) => setF({ ...f, amount: e.target.value })}
                />
              </div>
            </Field>
            <Field label={`Tenure · ${f.tenure_months} months`}>
              <input
                type="range"
                min="3"
                max="360"
                step="3"
                value={f.tenure_months}
                onChange={(e) => setF({ ...f, tenure_months: e.target.value })}
              />
            </Field>
            <div className="emi-summary">
              <span>
                Illustrative annual rate <b>10.50%</b>
              </span>
              <span>
                Estimated monthly EMI <strong>{money(emi)}</strong>
              </span>
            </div>
            <button className="btn-primary full" disabled={busy}>
              Apply for demo loan <ArrowRight size={16} />
            </button>
          </form>
        </Panel>
        <Panel title="Your applications" sub="Application status and details">
          {loans.length ? (
            loans.map((l) => (
              <div className="loan-record" key={l.id}>
                <div className="simple-row">
                  <span className="stat-icon purple">
                    <HandCoins size={17} />
                  </span>
                  <span>
                    <b>
                      {titleCase(l.loan_type)} loan · {money(l.amount)}
                    </b>
                    <small>
                      {l.tenure_months} months · EMI {money(l.monthly_emi)} ·{" "}
                      {date(l.created_at)}
                    </small>
                  </span>
                  <span className={`pill ${l.status}`}>
                    {titleCase(l.status)}
                  </span>
                </div>
                <details className="schedule-details">
                  <summary>View repayment schedule</summary>
                  <div className="schedule-table">
                    <div>
                      <b>Month</b>
                      <b>EMI</b>
                      <b>Principal</b>
                      <b>Interest</b>
                      <b>Balance</b>
                    </div>
                    {(l.repayment_schedule || []).slice(0, 12).map((row) => (
                      <div key={row.month}>
                        <span>{row.month}</span>
                        <span>{money(row.emi)}</span>
                        <span>{money(row.principal)}</span>
                        <span>{money(row.interest)}</span>
                        <span>{money(row.balance)}</span>
                      </div>
                    ))}
                  </div>
                  {l.repayment_schedule?.length > 12 && (
                    <small>
                      Showing first 12 of {l.repayment_schedule.length} monthly
                      payments.
                    </small>
                  )}
                </details>
              </div>
            ))
          ) : (
            <div className="empty-inline">
              Applications you submit will show here.
            </div>
          )}
        </Panel>
      </div>
    </>
  );
}
function Deposits({ toast }) {
  const { data: accounts } = useApi("/accounts/"),
    { data: items, refresh } = useApi("/deposits/");
  const [f, setF] = useState({
      product_type: "fixed",
      account_id: "",
      principal: "",
      tenure_months: "12",
    }),
    [busy, setBusy] = useState(false);
  const rate = 0.065,
    amount = Number(f.principal) || 0,
    months = Number(f.tenure_months),
    maturity = amount * Math.pow(1 + rate / 12, months);
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post("/deposits/", {
        ...f,
        principal: amount,
        tenure_months: months,
      });
      toast("Demo deposit opened.");
      refresh();
    } catch (e) {
      toast(messageOf(e));
    } finally {
      setBusy(false);
    }
  };
  const close = async (id) => {
    if (
      !confirm(
        "Close this deposit early? Demo closure returns principal only with no interest.",
      )
    )
      return;
    try {
      await api.delete(`/deposits/${id}/`);
      toast("Deposit closed; principal returned.");
      refresh();
    } catch (e) {
      toast(messageOf(e));
    }
  };
  return (
    <>
      <Heading
        eyebrow="SAVE FOR WHAT’S NEXT"
        title="Fixed & recurring deposits"
        sub="Open a simulated deposit and track its estimated maturity."
      />
      <div className="form-layout">
        <Panel
          title="Open a deposit"
          sub="Demo rate: 6.50% p.a., compounded monthly for estimate."
        >
          <form className="bank-form" onSubmit={submit}>
            <Field label="Deposit type">
              <select
                value={f.product_type}
                onChange={(e) => setF({ ...f, product_type: e.target.value })}
              >
                <option value="fixed">Fixed deposit</option>
                <option value="recurring">Recurring deposit (demo)</option>
              </select>
            </Field>
            <Field label="Deposit principal">
              <div className="money-input">
                <span>₹</span>
                <input
                  required
                  type="number"
                  min="1"
                  step="0.01"
                  value={f.principal}
                  onChange={(e) => setF({ ...f, principal: e.target.value })}
                />
              </div>
            </Field>
            <Field label="Tenure">
              <select
                value={f.tenure_months}
                onChange={(e) => setF({ ...f, tenure_months: e.target.value })}
              >
                {[3, 6, 12, 24, 36, 60].map((m) => (
                  <option key={m} value={m}>
                    {m} months
                  </option>
                ))}
              </select>
            </Field>
            <AccountSelect
              accounts={accounts}
              value={f.account_id}
              onChange={(v) => setF({ ...f, account_id: v })}
            />
            <div className="maturity-card">
              <span>ESTIMATED MATURITY VALUE</span>
              <strong>{money(maturity)}</strong>
              <small>Illustrative, not a guaranteed return.</small>
            </div>
            <button className="btn-primary full" disabled={busy}>
              Open deposit <ArrowRight size={16} />
            </button>
          </form>
        </Panel>
        <Panel title="Your deposits" sub="Active and closed deposits">
          {items.length ? (
            items.map((x) => (
              <div className="simple-row" key={x.id}>
                <span className="stat-icon mint">
                  <Landmark size={17} />
                </span>
                <span>
                  <b>
                    {titleCase(x.product_type)} · {money(x.principal)}
                  </b>
                  <small>
                    {x.tenure_months} months · Matures {date(x.maturity_date)} ·
                    Est. {money(x.estimated_maturity)}
                  </small>
                </span>
                {x.status === "active" && (
                  <button className="btn-link" onClick={() => close(x.id)}>
                    Close
                  </button>
                )}
              </div>
            ))
          ) : (
            <div className="empty-inline">Your deposits will appear here.</div>
          )}
        </Panel>
      </div>
    </>
  );
}
function Cards({ toast }) {
  const { data: cards, refresh } = useApi("/cards/");
  const { data: accounts } = useApi("/accounts/");
  const [limits, setLimits] = useState({});
  const [pins, setPins] = useState({});
  const toggle = async (id) => {
    try {
      await api.post(`/cards/${id}/toggle/`);
      toast("Card status updated.");
      refresh();
    } catch (e) {
      toast(messageOf(e));
    }
  };
  const setLimit = async (id) => {
    try {
      await api.post(`/cards/${id}/set_limit/`, {
        daily_limit: limits[id],
        transaction_pin: pins[id],
      });
      toast("Daily card limit updated.");
      refresh();
    } catch (e) {
      toast(messageOf(e));
    }
  };
  const replace = async (id) => {
    if (!confirm("Request a simulated replacement card?")) return;
    try {
      await api.post(`/cards/${id}/replacement/`);
      toast("Replacement card issued.");
      refresh();
    } catch (e) {
      toast(messageOf(e));
    }
  };
  const requestCard = async () => {
    const account = accounts.find((a) => a.status === "active");
    if (!account) {
      toast("Open an active account before requesting a card.");
      return;
    }
    try {
      await api.post("/cards/request_card/", { account_id: account.id });
      toast("Virtual demo card issued.");
      refresh();
    } catch (e) {
      toast(messageOf(e));
    }
  };
  return (
    <>
      <Heading
        eyebrow="PAYMENTS ON THE GO"
        title="My cards"
        sub="Manage your virtual demo debit cards."
        action={
          <button className="btn-primary" onClick={requestCard}>
            <Plus size={15} /> Request a virtual card
          </button>
        }
      />
      <div className="card-grid">
        {cards.map((c) => (
          <article className="debit-card" key={c.id}>
            <div className="debit-top">
              <span>
                BANKPRO <small>VISA · DEBIT</small>
              </span>
              <Landmark size={23} />
            </div>
            <div className="chip" />
            <div className="debit-number">{c.masked_number}</div>
            <div className="debit-bottom">
              <span>
                DEMO CARD HOLDER
                <b>
                  {c.account_suffix
                    ? `ACCOUNT •••• ${c.account_suffix}`
                    : "BANKPRO CUSTOMER"}
                </b>
              </span>
              <span>
                EXPIRES
                <b>
                  {String(c.expiry_month).padStart(2, "0")}/
                  {String(c.expiry_year).slice(-2)}
                </b>
              </span>
              <span className="visa">VISA</span>
            </div>
          </article>
        ))}
        {!cards.length && (
          <div className="empty-state card-empty">
            <CreditCard />
            <b>No demo cards yet</b>
            <p>Request a virtual card to pair with an active account.</p>
          </div>
        )}
        {cards.map((c) => (
          <Panel
            key={"panel" + c.id}
            title="Card controls"
            sub="Security controls for this simulated card"
          >
            <div className="card-controls">
              <div>
                <span className="stat-icon mint">
                  <ShieldCheck size={17} />
                </span>
                <span>
                  <b>Card status</b>
                  <small>Block your card if you need to pause usage.</small>
                </span>
                <span className={`pill ${c.status}`}>
                  {titleCase(c.status)}
                </span>
              </div>
              <button
                className={c.status === "active" ? "btn-danger" : "btn-primary"}
                onClick={() => toggle(c.id)}
              >
                {c.status === "active" ? "Block card" : "Unblock card"}
              </button>
              <div className="card-limit">
                <span>DAILY TRANSACTION LIMIT</span>
                <b>{money(c.daily_limit)}</b>
              </div>
              <div className="field-row card-limit-form">
                <Field label="New daily limit">
                  <input
                    type="number"
                    min="1000"
                    max="200000"
                    step="1000"
                    value={limits[c.id] || c.daily_limit}
                    onChange={(e) =>
                      setLimits({ ...limits, [c.id]: e.target.value })
                    }
                  />
                </Field>
                <Field label="Transaction PIN">
                  <input
                    type="password"
                    inputMode="numeric"
                    value={pins[c.id] || ""}
                    onChange={(e) =>
                      setPins({ ...pins, [c.id]: e.target.value })
                    }
                    placeholder="6 digits"
                  />
                </Field>
              </div>
              <button className="btn-soft" onClick={() => setLimit(c.id)}>
                Update card limit
              </button>
              <button className="btn-link" onClick={() => replace(c.id)}>
                Request replacement card
              </button>
              <div className="limit-note">
                CVV and full card numbers are never stored or displayed.
              </div>
            </div>
          </Panel>
        ))}
      </div>
    </>
  );
}
function Notifications({ toast }) {
  const { data: items, refresh } = useApi("/notifications/");
  const read = async (id) => {
    await api.post(`/notifications/${id}/read/`);
    refresh();
  };
  const all = async () => {
    await api.post("/notifications/read_all/");
    toast("All notifications marked read.");
    refresh();
  };
  return (
    <>
      <Heading
        eyebrow="STAY IN THE LOOP"
        title="Notifications"
        sub="Updates about your accounts and activity."
        action={
          <button className="btn-soft" onClick={all}>
            <Check size={16} /> Mark all read
          </button>
        }
      />
      <Panel
        title="Recent updates"
        sub={`${items.filter((i) => !i.is_read).length} unread`}
        className="notification-list"
      >
        {items.length ? (
          items.map((x) => (
            <article
              key={x.id}
              className={`notification-row ${x.is_read ? "read" : ""}`}
            >
              <span className={`notification-symbol ${x.category}`}>
                <Bell size={17} />
              </span>
              <div>
                <b>{x.title}</b>
                <p>{x.message}</p>
                <small>{new Date(x.created_at).toLocaleString("en-IN")}</small>
              </div>
              {!x.is_read && (
                <button className="btn-link" onClick={() => read(x.id)}>
                  Mark read
                </button>
              )}
            </article>
          ))
        ) : (
          <div className="empty-state">
            <Bell />
            <b>All caught up</b>
            <p>New activity updates will show here.</p>
          </div>
        )}
      </Panel>
    </>
  );
}
function Profile({ toast, user, setUser, onLogout }) {
  const [f, setF] = useState({
      first_name: "",
      last_name: "",
      phone: "",
      address: "",
      date_of_birth: "",
      gender: "",
      pan_number: "",
    }),
    [loading, setLoading] = useState(true),
    [busy, setBusy] = useState(false),
    [verificationCode, setVerificationCode] = useState(""),
    [security, setSecurity] = useState({
      current_password: "",
      new_password: "",
      confirm_password: "",
      current_pin: "",
      new_pin: "",
      confirm_pin: "",
      pin_reset_code: "",
    });
  const [pinResetSent, setPinResetSent] = useState(false);
  useEffect(() => {
    api
      .get("/profile/")
      .then(({ data }) =>
        setF({ ...f, ...data, date_of_birth: data.date_of_birth || "" }),
      )
      .catch((e) => toast(messageOf(e)))
      .finally(() => setLoading(false));
  }, []);
  const change = (e) => setF({ ...f, [e.target.name]: e.target.value });
  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      const { data } = await api.patch("/profile/", f);
      setUser({ ...user, name: `${data.first_name} ${data.last_name}`.trim() });
      toast("Profile updated.");
    } catch (e) {
      toast(messageOf(e));
    } finally {
      setBusy(false);
    }
  };
  const updatePassword = async (e) => {
    e.preventDefault();
    if (security.new_password !== security.confirm_password) {
      toast("New passwords do not match.");
      return;
    }
    try {
      await api.post("/auth/password/change/", {
        current_password: security.current_password,
        new_password: security.new_password,
      });
      toast("Password changed. Please sign in again.");
      await onLogout();
    } catch (e) {
      toast(messageOf(e));
    }
  };
  const sendVerification = async () => {
    try {
      const { data } = await api.post("/auth/email/send-verification/");
      toast(
        data.detail + " Check the Django server console in local demo mode.",
      );
    } catch (e) {
      toast(messageOf(e));
    }
  };
  const verifyEmail = async (e) => {
    e.preventDefault();
    try {
      await api.post("/auth/email/verify/", { token: verificationCode });
      setUser({ ...user, email_verified: true });
      setVerificationCode("");
      toast("Email verified.");
    } catch (e) {
      toast(messageOf(e));
    }
  };
  const changePin = async (e) => {
    e.preventDefault();
    if (security.new_pin !== security.confirm_pin) {
      toast("Transaction PIN and confirmation do not match.");
      return;
    }
    try {
      await api.post(
        user.transaction_pin_set ? "/auth/pin/change/" : "/auth/pin/setup/",
        {
          current_pin: security.current_pin,
          new_pin: security.new_pin,
          confirm_pin: security.confirm_pin,
        },
      );
      setUser({ ...user, transaction_pin_set: true });
      setSecurity({
        ...security,
        current_pin: "",
        new_pin: "",
        confirm_pin: "",
      });
      toast(
        user.transaction_pin_set
          ? "Transaction PIN changed."
          : "Transaction PIN set.",
      );
    } catch (e) {
      toast(messageOf(e));
    }
  };
  const requestPinReset = async () => {
    try {
      const { data } = await api.post("/auth/pin/forgot/");
      setPinResetSent(true);
      toast(
        data.detail + " Check the Django server console in local demo mode.",
      );
    } catch (e) {
      toast(messageOf(e));
    }
  };
  const resetPin = async (e) => {
    e.preventDefault();
    if (security.new_pin !== security.confirm_pin) {
      toast("Transaction PIN and confirmation do not match.");
      return;
    }
    try {
      await api.post("/auth/pin/reset/", {
        reset_code: security.pin_reset_code,
        new_pin: security.new_pin,
        confirm_pin: security.confirm_pin,
      });
      setUser({ ...user, transaction_pin_set: true });
      setSecurity({
        ...security,
        new_pin: "",
        confirm_pin: "",
        pin_reset_code: "",
      });
      setPinResetSent(false);
      toast("Transaction PIN reset.");
    } catch (e) {
      toast(messageOf(e));
    }
  };
  return (
    <>
      <Heading
        eyebrow="YOUR PERSONAL DETAILS"
        title="My profile"
        sub="Keep your personal and contact information up to date."
      />
      <div className="form-layout">
        <Panel
          title="Personal information"
          sub="Only your own profile is accessible to you."
        >
          <form className="bank-form" onSubmit={save}>
            <div className="field-row">
              <Field label="First name">
                <input
                  name="first_name"
                  value={f.first_name || ""}
                  onChange={change}
                />
              </Field>
              <Field label="Last name">
                <input
                  name="last_name"
                  value={f.last_name || ""}
                  onChange={change}
                />
              </Field>
            </div>
            <Field label="Email address">
              <input type="email" value={f.email || user.email} disabled />
            </Field>
            <Field label="Phone number">
              <input name="phone" value={f.phone || ""} onChange={change} />
            </Field>
            <Field label="Address">
              <textarea
                rows="3"
                name="address"
                value={f.address || ""}
                onChange={change}
              />
            </Field>
            <div className="field-row">
              <Field label="Date of birth">
                <input
                  type="date"
                  name="date_of_birth"
                  value={f.date_of_birth || ""}
                  onChange={change}
                />
              </Field>
              <Field label="Gender (optional)">
                <select name="gender" value={f.gender || ""} onChange={change}>
                  <option value="">Prefer not to say</option>
                  <option>Female</option>
                  <option>Male</option>
                  <option>Non-binary</option>
                  <option>Self-described</option>
                </select>
              </Field>
            </div>
            <Field label="PAN (demo validation only)">
              <input
                name="pan_number"
                value={f.pan_number || ""}
                onChange={change}
                maxLength={10}
                placeholder="ABCDE1234F"
              />
            </Field>
            <button className="btn-primary" disabled={busy || loading}>
              Save profile <Check size={16} />
            </button>
          </form>
        </Panel>
        <Panel
          title="Security & privacy"
          sub="Manage your email verification, password, and transaction PIN."
        >
          <div className="verify-box">
            <div>
              <b>Email verification</b>
              <span
                className={`pill ${user.email_verified ? "completed" : "pending"}`}
              >
                {user.email_verified ? "Verified" : "Not verified"}
              </span>
            </div>
            {!user.email_verified && (
              <>
                <button
                  type="button"
                  className="btn-soft"
                  onClick={sendVerification}
                >
                  Send verification code
                </button>
                <form className="verify-form" onSubmit={verifyEmail}>
                  <input
                    required
                    value={verificationCode}
                    onChange={(e) => setVerificationCode(e.target.value)}
                    placeholder="Paste code from Django console"
                  />
                  <button className="btn-primary">Verify</button>
                </form>
              </>
            )}
          </div>
          <form className="security-form" onSubmit={updatePassword}>
            <h4>Change password</h4>
            <Field label="Current password">
              <input
                type="password"
                required
                value={security.current_password}
                onChange={(e) =>
                  setSecurity({ ...security, current_password: e.target.value })
                }
              />
            </Field>
            <div className="field-row">
              <Field label="New password">
                <input
                  type="password"
                  minLength={8}
                  required
                  value={security.new_password}
                  onChange={(e) =>
                    setSecurity({ ...security, new_password: e.target.value })
                  }
                />
              </Field>
              <Field label="Confirm new password">
                <input
                  type="password"
                  required
                  value={security.confirm_password}
                  onChange={(e) =>
                    setSecurity({
                      ...security,
                      confirm_password: e.target.value,
                    })
                  }
                />
              </Field>
            </div>
            <button className="btn-soft">Change password</button>
          </form>
          <form className="security-form" onSubmit={changePin}>
            <h4>
              {user.transaction_pin_set
                ? "Change transaction PIN"
                : "Set transaction PIN"}
            </h4>
            {!user.transaction_pin_set && (
              <p>
                Use a separate 6-digit PIN; it must not match your login
                password.
              </p>
            )}
            {user.transaction_pin_set && (
              <Field label="Current transaction PIN">
                <input
                  type="password"
                  inputMode="numeric"
                  pattern="[0-9]{6}"
                  required
                  minLength={6}
                  maxLength={6}
                  value={security.current_pin}
                  onChange={(e) =>
                    setSecurity({ ...security, current_pin: e.target.value })
                  }
                />
              </Field>
            )}
            <div className="field-row">
              <Field label="New transaction PIN">
                <input
                  type="password"
                  inputMode="numeric"
                  pattern="[0-9]{6}"
                  required
                  minLength={6}
                  maxLength={6}
                  value={security.new_pin}
                  onChange={(e) =>
                    setSecurity({ ...security, new_pin: e.target.value })
                  }
                />
              </Field>
              <Field label="Confirm transaction PIN">
                <input
                  type="password"
                  inputMode="numeric"
                  pattern="[0-9]{6}"
                  required
                  minLength={6}
                  maxLength={6}
                  value={security.confirm_pin}
                  onChange={(e) =>
                    setSecurity({ ...security, confirm_pin: e.target.value })
                  }
                />
              </Field>
            </div>
            <button className="btn-soft">
              {user.transaction_pin_set ? "Update PIN" : "Set PIN"}
            </button>
            {user.transaction_pin_set && !pinResetSent && (
              <button
                type="button"
                className="btn-link"
                onClick={requestPinReset}
              >
                Forgot transaction PIN?
              </button>
            )}
          </form>
          {pinResetSent && (
            <form className="security-form" onSubmit={resetPin}>
              <h4>Reset transaction PIN</h4>
              <p>Enter the code sent to your verified email address.</p>
              <Field label="PIN reset code">
                <input
                  required
                  autoComplete="one-time-code"
                  value={security.pin_reset_code}
                  onChange={(e) =>
                    setSecurity({ ...security, pin_reset_code: e.target.value })
                  }
                />
              </Field>
              <div className="field-row">
                <Field label="New transaction PIN">
                  <input
                    type="password"
                    inputMode="numeric"
                    pattern="[0-9]{6}"
                    required
                    minLength={6}
                    maxLength={6}
                    value={security.new_pin}
                    onChange={(e) =>
                      setSecurity({ ...security, new_pin: e.target.value })
                    }
                  />
                </Field>
                <Field label="Confirm transaction PIN">
                  <input
                    type="password"
                    inputMode="numeric"
                    pattern="[0-9]{6}"
                    required
                    minLength={6}
                    maxLength={6}
                    value={security.confirm_pin}
                    onChange={(e) =>
                      setSecurity({ ...security, confirm_pin: e.target.value })
                    }
                  />
                </Field>
              </div>
              <button className="btn-soft">Reset PIN</button>
            </form>
          )}
          <div className="security-list">
            <div>
              <ShieldCheck />
              <span>
                <b>JWT session</b>
                <small>
                  Access tokens are short lived and refreshed automatically.
                </small>
              </span>
            </div>
            <div>
              <Fingerprint />
              <span>
                <b>PIN protected</b>
                <small>
                  Your transaction PIN is stored as a one-way password hash.
                </small>
              </span>
            </div>
            <div>
              <Settings />
              <span>
                <b>Demo data only</b>
                <small>
                  Never enter real bank credentials or sensitive payment
                  details.
                </small>
              </span>
            </div>
          </div>
          <div className="limit-note">
            Local verification codes and reset links print to the Django
            console. Configure an email backend in .env for delivery.
          </div>
        </Panel>
      </div>
    </>
  );
}
function AdminOverview() {
  const { data, error, loading, refresh } = useApi("/admin/overview/", {});
  return (
    <>
      <Heading
        eyebrow="RESTRICTED ADMIN AREA"
        title="Admin overview"
        sub="Staff-only metrics for the simulated banking environment."
        action={
          <a
            href="http://127.0.0.1:8000/admin/"
            target="_blank"
            rel="noreferrer"
            className="btn-soft"
          >
            Open Django Admin <ArrowUpRight size={15} />
          </a>
        }
      />
      {error ? (
        <Loading error={error} retry={refresh} />
      ) : loading ? (
        <Loading />
      ) : (
        <div className="balance-grid admin-stats">
          {[
            ["Customers", data.customers, UserRound],
            ["Accounts", data.accounts, Wallet],
            ["Active accounts", data.active_accounts, Check],
            ["Transactions", data.transactions, Activity],
            ["Transfers", data.transfers, ArrowLeftRight],
            ["Transaction volume", money(data.transaction_volume), ArrowDownUp],
            ["Deposits", money(data.deposits), Landmark],
            ["Withdrawals", money(data.withdrawals), ArrowUpRight],
            ["Pending loans", data.pending_loans, HandCoins],
          ].map(([l, v, I]) => (
            <StatCard
              key={l}
              label={l}
              value={v}
              icon={I}
              tone="blue"
              foot="All demo records"
            />
          ))}
        </div>
      )}
      <p className="limit-note">
        <ShieldCheck size={15} /> Customer records and operations are protected
        by staff permissions.
      </p>
    </>
  );
}
function NotFound() {
  return (
    <div className="not-found">
      <CircleHelp size={25} />
      <h1>Page not found</h1>
      <Link to="/">Return to overview</Link>
    </div>
  );
}

export default App;
