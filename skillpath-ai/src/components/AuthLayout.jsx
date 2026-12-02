import { BrandMark, PathArt } from "./ui.jsx";

/** Shared frame for the sign-in and sign-up pages: the idea on the left, the form on the right. */
const AuthLayout = ({ title, children }) => (
	<div className="auth">
		<header className="auth-brand">
			<BrandMark />
			<span>SkillPath</span>
		</header>
		<div className="auth-grid">
			<section className="auth-hero">
				<h1>Know the way from your role to the next one.</h1>
				<p className="auth-lead">
					Upload your resume, pick the role you want, and see the skills,
					resources and milestones in between.
				</p>
				<PathArt />
			</section>
			<section className="auth-card" aria-labelledby="auth-title">
				<h2 id="auth-title">{title}</h2>
				{children}
			</section>
		</div>
	</div>
);

export default AuthLayout;
