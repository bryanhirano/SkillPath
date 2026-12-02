import { useState } from "react";
import { Link } from "react-router-dom";
import {
	authErrorMessage,
	resetPass,
	signInUser,
	signInWithGoogle,
} from "../backend/firebase";
import { takeAccountDeletedNote } from "../backend/account.js";
import AuthLayout from "./AuthLayout.jsx";
import { Notice } from "./ui.jsx";

// After a successful sign-in, the auth listener in App.jsx updates Redux and
// swaps these pages for the app. No navigation needed here.
const Login = () => {
	const [email, setEmail] = useState("");
	const [pass, setPass] = useState("");
	const [error, setError] = useState("");
	const [busy, setBusy] = useState(false);
	// Shown once, right after the user deleted their account.
	const [deleted] = useState(takeAccountDeletedNote);

	const logIn = (e) => {
		e.preventDefault();
		setError("");
		if (email.trim() === "" || pass === "") {
			setError("Enter your email and password.");
			return;
		}
		setBusy(true);
		signInUser(email.trim(), pass)
			.catch((err) => setError(authErrorMessage(err)))
			.finally(() => setBusy(false));
	};

	const googleLogIn = () => {
		setError("");
		setBusy(true);
		signInWithGoogle()
			.catch((err) => setError(authErrorMessage(err)))
			.finally(() => setBusy(false));
	};

	const forgotPassword = () => {
		if (email.trim() === "") {
			setError(
				"Enter your email above, then choose “Forgot your password?” again.",
			);
			return;
		}
		setError("");
		resetPass(email.trim());
	};

	return (
		<AuthLayout title="Sign in">
			{deleted && (
				<Notice>Your account and everything saved with it were deleted.</Notice>
			)}
			{error && <Notice kind="error">{error}</Notice>}
			<form onSubmit={logIn} noValidate>
				<div className="field">
					<label htmlFor="email" className="label">
						Email
					</label>
					<input
						id="email"
						type="email"
						className="input"
						autoComplete="email"
						value={email}
						onChange={(e) => setEmail(e.target.value)}
					/>
				</div>
				<div className="field">
					<label htmlFor="password" className="label">
						Password
					</label>
					<input
						id="password"
						type="password"
						className="input"
						autoComplete="current-password"
						value={pass}
						onChange={(e) => setPass(e.target.value)}
					/>
				</div>
				<div className="actions auth-actions">
					<button type="submit" className="btn btn-primary" disabled={busy}>
						{busy ? "Signing in…" : "Sign in"}
					</button>
					<Link to="/new">Create an account</Link>
				</div>
			</form>
			<div className="divider" role="separator">
				<span>or</span>
			</div>
			<button
				type="button"
				className="btn btn-outline btn-block"
				onClick={googleLogIn}
				disabled={busy}
			>
				Continue with Google
			</button>
			<p className="auth-footnote">
				<button type="button" className="link-button" onClick={forgotPassword}>
					Forgot your password?
				</button>
			</p>
		</AuthLayout>
	);
};

export default Login;
