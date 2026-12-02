import { useSelector } from "react-redux";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { _signOut, auth } from "../backend/firebase";
import { BrandMark } from "./ui.jsx";

// Pages in the order a learner works through them, then the overview.
const PAGES = [
	{ to: "/resume", label: "Resume" },
	{ to: "/skills", label: "Skills" },
	{ to: "/goal", label: "Goal" },
	{ to: "/training", label: "Pathway" },
	{ to: "/dashboard", label: "Dashboard" },
];

const Toolbar = () => {
	const navigate = useNavigate();
	const profile = useSelector((state) => state.user);
	const email = profile?.email || auth.currentUser?.email || "";

	const handleSignOut = () => {
		_signOut().then(() => navigate("/login"));
	};

	return (
		<header className="topbar">
			<div className="topbar-inner">
				<Link className="brand" to="/dashboard">
					<BrandMark />
					<span>SkillPath</span>
				</Link>
				<nav className="topnav" aria-label="Main">
					{PAGES.map((page) => (
						<NavLink
							key={page.to}
							to={page.to}
							className={({ isActive }) =>
								`topnav-link ${isActive ? "is-active" : ""}`
							}
						>
							{page.label}
						</NavLink>
					))}
				</nav>
				<div className="topbar-account">
					{email && <span className="topbar-email">{email}</span>}
					<NavLink
						to="/account"
						className={({ isActive }) =>
							`topnav-link ${isActive ? "is-active" : ""}`
						}
					>
						Account
					</NavLink>
					<button type="button" className="link-button" onClick={handleSignOut}>
						Sign out
					</button>
				</div>
			</div>
		</header>
	);
};

export default Toolbar;
