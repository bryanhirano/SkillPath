import { useState } from "react";
import { Link } from "react-router-dom";
import {
	authErrorMessage,
	createAccount,
	signInWithGoogle,
} from "../backend/firebase";
import AuthLayout from "./AuthLayout.jsx";
import { Notice } from "./ui.jsx";

// Creating the account also signs the user in. The auth listener in App.jsx
// then updates Redux and shows the app.
const NewUser = () => {
	const [firstName, setFirstName] = useState("");
	const [lastName, setLastName] = useState("");
	const [email, setEmail] = useState("");
	const [password, setPassword] = useState("");
	const [confirmPassword, setConfirmPassword] = useState("");
	const [error, setError] = useState("");
	const [busy, setBusy] = useState(false);

	const saveUser = (e) => {
		e.preventDefault();
		setError("");
		if (
			firstName.trim() === "" ||
			lastName.trim() === "" ||
			email.trim() === "" ||
			password === "" ||
			confirmPassword === ""
		) {
			setError("Fill in every field to create your account.");
			return;
		}
		if (password.length < 6) {
			setError("Use a password of at least 6 characters.");
			return;
		}
		if (password !== confirmPassword) {
			setError("The two passwords don't match.");
			return;
		}
		setBusy(true);
		createAccount(email.trim(), password, {
			firstName: firstName.trim(),
			lastName: lastName.trim(),
		}).catch((err) => {
			setError(authErrorMessage(err));
			setBusy(false);
		});
	};

	const googleSignUp = () => {
		setError("");
		setBusy(true);
		signInWithGoogle()
			.catch((err) => setError(authErrorMessage(err)))
			.finally(() => setBusy(false));
	};

	return (
		<AuthLayout title="Create your account">
			{error && <Notice kind="error">{error}</Notice>}
			<form onSubmit={saveUser} noValidate>
				<div className="field-row">
					<div className="field">
						<label htmlFor="firstName" className="label">
							First name
						</label>
						<input
							id="firstName"
							className="input"
							autoComplete="given-name"
							value={firstName}
							onChange={(e) => setFirstName(e.target.value)}
						/>
					</div>
					<div className="field">
						<label htmlFor="lastName" className="label">
							Last name
						</label>
						<input
							id="lastName"
							className="input"
							autoComplete="family-name"
							value={lastName}
							onChange={(e) => setLastName(e.target.value)}
						/>
					</div>
				</div>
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
						autoComplete="new-password"
						aria-describedby="passwordHelp"
						value={password}
						onChange={(e) => setPassword(e.target.value)}
					/>
					<span id="passwordHelp" className="hint">
						At least 6 characters.
					</span>
				</div>
				<div className="field">
					<label htmlFor="confirmPassword" className="label">
						Confirm password
					</label>
					<input
						id="confirmPassword"
						type="password"
						className="input"
						autoComplete="new-password"
						value={confirmPassword}
						onChange={(e) => setConfirmPassword(e.target.value)}
					/>
				</div>
				<div className="actions auth-actions">
					<button type="submit" className="btn btn-primary" disabled={busy}>
						{busy ? "Creating your account…" : "Create account"}
					</button>
					<Link to="/login">I already have an account</Link>
				</div>
			</form>
			<div className="divider" role="separator">
				<span>or</span>
			</div>
			<button
				type="button"
				className="btn btn-outline btn-block"
				onClick={googleSignUp}
				disabled={busy}
			>
				Continue with Google
			</button>
		</AuthLayout>
	);
};

export default NewUser;
