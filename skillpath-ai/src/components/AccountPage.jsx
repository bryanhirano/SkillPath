import { useId, useState } from "react";
import { useSelector } from "react-redux";
import { deleteAccount, signInMethods } from "../backend/account.js";
import { auth, authErrorMessage } from "../backend/firebase.jsx";
import { Notice } from "./ui.jsx";

/**
 * The signed-in user's account, and the one place to delete it.
 *
 * Deleting removes everything SkillPath keeps (see functions/account.py).
 * The user confirms with their password, or with Google if that's how they
 * sign in, just before; after it succeeds they're signed out.
 */

// What a deleted account loses, in the user's terms.
const DELETED_ITEMS = [
	"Your login",
	"Your name, email and phone number",
	"The skills found in your resume, and the levels you set",
	"Your target role, pathways and the steps you marked done",
];

/** Turn a Firebase auth or function error into a sentence, or "" when the user just closed a window. */
const errorText = (err) => {
	if (["auth/invalid-credential", "auth/wrong-password"].includes(err?.code)) {
		return "That password isn't right.";
	}
	return err?.code?.startsWith("auth/")
		? authErrorMessage(err)
		: err?.message || "Your account couldn't be deleted. Try again.";
};

const DeleteAccount = () => {
	const methods = signInMethods();
	const usePassword = methods.password; // Google-only accounts confirm with Google
	const passwordId = useId();
	const [open, setOpen] = useState(false);
	const [password, setPassword] = useState("");
	const [deleting, setDeleting] = useState(false);
	const [error, setError] = useState("");

	const confirm = async (event) => {
		event.preventDefault();
		if (usePassword && !password) {
			setError("Enter your password to confirm.");
			return;
		}
		setDeleting(true);
		setError("");
		try {
			// On success the user is signed out and the app shows the login page.
			await deleteAccount(usePassword ? password : undefined);
		} catch (err) {
			setError(errorText(err));
			setDeleting(false);
		}
	};

	const cancel = () => {
		setOpen(false);
		setPassword("");
		setError("");
	};

	return (
		<section className="panel danger-zone" aria-labelledby="delete-title">
			<h2 id="delete-title">Delete your account</h2>
			<p>Deleting your account removes everything SkillPath keeps about you:</p>
			<ul>
				{DELETED_ITEMS.map((item) => (
					<li key={item}>{item}</li>
				))}
			</ul>
			<p className="muted">This can't be undone.</p>

			{!open ? (
				<button
					type="button"
					className="btn btn-outline"
					onClick={() => setOpen(true)}
				>
					Delete account
				</button>
			) : (
				<form onSubmit={confirm} className="danger-confirm">
					{usePassword ? (
						<div className="field">
							<label htmlFor={passwordId} className="label">
								Enter your password to confirm
							</label>
							<input
								id={passwordId}
								type="password"
								className="input"
								autoComplete="current-password"
								value={password}
								onChange={(e) => setPassword(e.target.value)}
								disabled={deleting}
							/>
						</div>
					) : (
						<p>You'll confirm it's you in a Google sign-in window.</p>
					)}
					{error && <Notice kind="error">{error}</Notice>}
					<div className="actions">
						<button
							type="submit"
							className="btn btn-danger"
							disabled={deleting}
						>
							{deleting
								? "Deleting…"
								: usePassword
									? "Delete my account"
									: "Confirm with Google and delete"}
						</button>
						<button
							type="button"
							className="link-button"
							onClick={cancel}
							disabled={deleting}
						>
							Keep my account
						</button>
					</div>
				</form>
			)}
		</section>
	);
};

const AccountPage = () => {
	const profile = useSelector((state) => state.user);
	const email = profile?.email || auth.currentUser?.email || "";
	const methods = signInMethods();
	const how = [
		methods.password && "email and password",
		methods.google && "Google",
	]
		.filter(Boolean)
		.join(" or ");

	return (
		<div className="page page-narrow">
			<h1>Your account</h1>
			<dl className="account-details">
				{profile?.name && (
					<div>
						<dt>Name</dt>
						<dd>{profile.name}</dd>
					</div>
				)}
				<div>
					<dt>Email</dt>
					<dd>{email}</dd>
				</div>
				{how && (
					<div>
						<dt>Sign in with</dt>
						<dd>{how[0].toUpperCase() + how.slice(1)}</dd>
					</div>
				)}
			</dl>
			<p className="muted">
				We don't keep your resume. We keep only the skills found in it and the
				lines they were found in, until you replace your resume or delete your
				account.
			</p>
			<DeleteAccount />
		</div>
	);
};

export default AccountPage;
