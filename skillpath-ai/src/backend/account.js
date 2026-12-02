import {
	EmailAuthProvider,
	GoogleAuthProvider,
	reauthenticateWithCredential,
	reauthenticateWithPopup,
	signOut,
} from "firebase/auth";
import { getFunctions, httpsCallable } from "firebase/functions";
import { auth } from "./firebase.jsx";

/**
 * Deleting an account. The work happens in the delete_my_account Cloud
 * Function (functions/account.py), which removes users/{uid} from the
 * database, any files an older version stored, and the login itself.
 * The function only accepts a fresh sign-in, so the user confirms who they
 * are (password or Google) right before.
 */

// Set just before signing out, so the login page can say the account is gone.
const DELETED_FLAG = "skillpath:accountDeleted";

/** How the signed-in user logs in: "password", "google" or both. */
export function signInMethods() {
	const ids = auth.currentUser?.providerData.map((p) => p.providerId) ?? [];
	return {
		password: ids.includes("password"),
		google: ids.includes("google.com"),
	};
}

/** Ask the user to prove it's them: with their password, or the Google sign-in window. */
async function confirmIdentity(password) {
	const user = auth.currentUser;
	if (!user) throw new Error("Please sign in first.");
	if (password) {
		await reauthenticateWithCredential(
			user,
			EmailAuthProvider.credential(user.email, password),
		);
	} else {
		await reauthenticateWithPopup(user, new GoogleAuthProvider());
	}
	// A new ID token carries the new sign-in time the function checks.
	await user.getIdToken(true);
}

/**
 * Delete the account and everything saved for it, then sign out.
 * password: the user's password, or omit to confirm with Google instead.
 */
export async function deleteAccount(password) {
	await confirmIdentity(password);
	const callable = httpsCallable(
		getFunctions(undefined, "us-central1"),
		"delete_my_account",
	);
	await callable({});
	try {
		sessionStorage.setItem(DELETED_FLAG, "1");
	} catch {
		/* storage unavailable: the login page just won't show the note */
	}
	await signOut(auth);
}

/** True once after an account was deleted in this tab; clears the note. */
export function takeAccountDeletedNote() {
	try {
		const deleted = sessionStorage.getItem(DELETED_FLAG) === "1";
		sessionStorage.removeItem(DELETED_FLAG);
		return deleted;
	} catch {
		return false;
	}
}
