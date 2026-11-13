import { Link, Outlet, useLocation } from "react-router-dom";
import "./appShell.css";

const CENTER_LINKS = [
  { to: "/communities", label: "Communities" },
  { to: "/matches", label: "Matches" },
  { to: "/pitch-lab", label: "Pitch Lab" },
];

function AppShell() {
  const location = useLocation();
  const isActive = (to) => location.pathname === to || location.pathname.startsWith(`${to}/`);

  return (
    <div className="app-shell">
      <header className="app-navbar">
        <div className="app-navbar-left">
          <span className="app-brand">Prometheus</span>
        </div>

        <nav className="app-navbar-center">
          {CENTER_LINKS.map((item) => (
            <Link
              key={item.to}
              to={item.to}
              className={`app-navbar-link ${isActive(item.to) ? "active" : ""}`}
            >
              {item.label}
            </Link>
          ))}
        </nav>

        <div className="app-navbar-right">
          <Link to="/you" className={`app-navbar-link ${isActive("/you") ? "active" : ""}`}>
            You
          </Link>
        </div>
      </header>

      <main className="app-content">
        <Outlet />
      </main>
    </div>
  );
}

export default AppShell;
