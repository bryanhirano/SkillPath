import { initializeApp } from "firebase/app";
import {
	browserSessionPersistence,
	connectAuthEmulator,
	createUserWithEmailAndPassword,
	GoogleAuthProvider,
	getAdditionalUserInfo,
	getAuth,
	onAuthStateChanged,
	sendPasswordResetEmail,
	setPersistence,
	signInWithEmailAndPassword,
	signInWithPopup,
	signOut,
	updateProfile,
} from "firebase/auth";
import {
	child,
	connectDatabaseEmulator,
	get,
	getDatabase,
	onValue,
	ref,
	update,
} from "firebase/database";
import {
	connectFunctionsEmulator,
	getFunctions,
	httpsCallable,
} from "firebase/functions";

const firebaseConfig = {
	apiKey: import.meta.env.VITE_FIREBASE_API_KEY,
	authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
	databaseURL: import.meta.env.VITE_FIREBASE_DATABASE_URL,
	projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID,
	storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET,
	messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID,
	appId: import.meta.env.VITE_FIREBASE_APP_ID,
	measurementId: import.meta.env.VITE_FIREBASE_MEASUREMENT_ID,
};

const app = initializeApp(firebaseConfig);
const data = getDatabase(app);
export const auth = getAuth(app);
const functions = getFunctions(app, "us-central1");

// Use local services during development, never production services by accident.
if (
	import.meta.env.DEV &&
	import.meta.env.VITE_USE_FIREBASE_EMULATORS === "true"
) {
	connectAuthEmulator(auth, "http://127.0.0.1:9099");
	connectDatabaseEmulator(data, "127.0.0.1", 9000);
	connectFunctionsEmulator(functions, "127.0.0.1", 5001);
}
const dbRef = ref(data);

const persistenceReady = setPersistence(auth, browserSessionPersistence).catch(
	(error) => console.error("Could not set auth persistence:", error),
);

export function authErrorMessage(error) {
	switch (error?.code) {
		case "auth/invalid-credential":
		case "auth/invalid-login-credentials":
		case "auth/wrong-password":
		case "auth/user-not-found":
			return "Wrong email or password.";
		case "auth/invalid-email":
			return "That email address is not valid.";
		case "auth/missing-password":
			return "Enter your password.";
		case "auth/user-disabled":
			return "This account has been disabled.";
		case "auth/too-many-requests":
			return "Too many attempts. Wait a moment and try again.";
		case "auth/email-already-in-use":
			return "An account with this email already exists. Try logging in instead.";
		case "auth/weak-password":
			return "Password must be at least 6 characters.";
		case "auth/popup-closed-by-user":
		case "auth/cancelled-popup-request":
			return "";
		case "auth/popup-blocked":
			return "Your browser blocked the Google sign-in window. Allow pop-ups for this site and try again.";
		case "auth/account-exists-with-different-credential":
			return "This email is already registered with a password. Log in with email and password instead.";
		case "auth/operation-not-allowed":
			return "This sign-in method is not enabled in the Firebase console yet.";
		case "auth/unauthorized-domain":
			return "This website's domain is not authorized for sign-in in the Firebase console.";
		case "auth/user-mismatch":
			return "That isn't the account you're signed in with. Use the same account.";
		case "auth/requires-recent-login":
			return "Confirm it's you by signing in again, then try once more.";
		case "auth/network-request-failed":
			return "Network error. Check your connection and try again.";
		default:
			return "Something went wrong. Please try again.";
	}
}

function saveProfile(uid, profile) {
	return update(ref(data, `users/${uid}`), profile).catch((error) =>
		console.error(
			"Signed in, but the profile could not be saved. Check the Realtime Database rules for users/<uid>.",
			error,
		),
	);
}

// Fixed: Now returns a Promise so the UI can dispatch to Redux
export const signInUser = (email, password) => {
	return setPersistence(auth, browserSessionPersistence)
		.then(() => signInWithEmailAndPassword(auth, email, password))
		.then((userCredential) => {
			return userCredential.user; // Return the user data to the caller
		});
};

export function signInWithGoogle() {
	const provider = new GoogleAuthProvider();
	provider.setCustomParameters({ prompt: "select_account" });

	return signInWithPopup(auth, provider).then((result) => {
		const { user } = result;
		if (getAdditionalUserInfo(result)?.isNewUser) {
			return saveProfile(user.uid, {
				name: user.displayName || "",
				email: user.email || "",
			}).then(() => user.uid);
		}
		return user.uid;
	});
}

export function createAccount(email, password, profile = {}) {
	return persistenceReady
		.then(() => createUserWithEmailAndPassword(auth, email, password))
		.then(({ user }) => {
			const name = [profile.firstName, profile.lastName]
				.filter(Boolean)
				.join(" ");

			return Promise.all([
				updateProfile(user, { displayName: name }).catch((error) =>
					console.error(error),
				),
				saveProfile(user.uid, { name, email }),
			]).then(() => user.uid);
		});
}

export const resetPass = (email) => {
	return sendPasswordResetEmail(auth, email)
		.then(() => {
			alert("Password reset link sent");
		})
		.catch((error) => {
			console.error(error.message);
		});
};

export const _signOut = () => {
	return signOut(auth).catch((error) => {
		console.error(error);
	});
};

export function updateUserInfo(userInfo) {
	return new Promise((resolve) => {
		const updates = {};
		const location = `users/${userInfo.uid}/`;
		updates[`${location}color`] = userInfo.color;
		updates[`${location}phone`] = userInfo.phone;

		update(ref(data), updates);
		setTimeout(() => resolve(null), 1000);
	});
}

export function getInfo(parent) {
	return new Promise((resolve, reject) => {
		get(child(dbRef, parent))
			.then((snapshot) => {
				resolve(snapshot.val());
			})
			.catch((error) => {
				reject(error);
			});
	});
}

export async function identifyResumeSkills() {
	const user = auth.currentUser;
	if (!user) {
		throw new Error("Please sign in first.");
	}

	await user.getIdToken();
	const callable = httpsCallable(functions, "identify_resume_skills", {
		timeout: 300000,
	});
	const result = await callable({});
	return result.data;
}

// NEW: list the jobs the user can choose on the Resume Dashboard.
// Calls the list_target_roles Cloud Function (functions/target_job.py), which
// reads the role catalog. Returns:
//   { status: "success",
//     roles: [{ id, title, onetCode, onetTitle, requirementCount }],  // sorted by title
//     savedTarget: { roleId, resolvedTitle, custom } | null,         // job chosen last time
//     latestAnalysis: <analysis from select_target_role> | null }   // its latest result
export async function listTargetRoles() {
	const user = auth.currentUser;
	if (!user) {
		throw new Error("Please sign in first.");
	}

	await user.getIdToken();
	const callable = httpsCallable(functions, "list_target_roles");
	const result = await callable({});
	return result.data;
}

// Whether the signed-in user has results saved from a resume. The resume
// itself is never stored, only what was found in it (users/{uid}/resumeAnalysis).
export async function userHasResumeUploaded() {
	const user = auth.currentUser;
	if (!user) {
		throw new Error("Please sign in first.");
	}

	try {
		const snapshot = await get(
			child(dbRef, `users/${user.uid}/resumeAnalysis/source`),
		);
		return snapshot.exists();
	} catch (error) {
		console.error("Could not check for saved resume results:", error);
		return false;
	}
}

// Watch whether the signed-in user has results saved from a resume.
// onChange(hasResume) is called once with the current status and then only
// when the status actually flips - after a resume is read, the results are
// deleted, or the user signs in or out.
// Returns a function that stops watching; return it from a useEffect.
export function subscribeToResumeStatus(onChange) {
	let last;
	const emit = (hasResume) => {
		if (hasResume === last) return;
		last = hasResume;
		onChange(hasResume);
	};

	let stopData = () => {};
	const stopAuth = onAuthStateChanged(auth, (user) => {
		stopData();
		stopData = () => {};
		if (!user) {
			emit(false);
			return;
		}
		stopData = onValue(
			ref(data, `users/${user.uid}/resumeAnalysis/source`),
			(snapshot) => emit(snapshot.exists()),
			(error) => {
				console.error("Could not watch the saved resume results:", error);
				emit(false);
			},
		);
	});

	return () => {
		stopAuth();
		stopData();
	};
}

// NEW: save the job the user chose and compare their skills with it.
// Calls the select_target_role Cloud Function, which looks up the skills the
// role requires in the catalog and runs the gap analysis.
//   roleId - an id from listTargetRoles().roles
//   skills - [{ skillId, level }], e.g. built from identifyResumeSkills()
// Returns { status: "success", target, analysisId, analysis }. analysis holds
// readiness (0-100), gaps (status "missing" or "partial"), strengths (skills
// already at the required level), summary and pathway. It is null when no
// skills are sent: the job is still saved, but there is nothing to compare.
//   preferences - optional { hoursPerWeek, pace, formats, freeOnly, interests }
//   currentRole - optional job title the learner has today
export async function selectTargetRole(
	roleId,
	skills,
	preferences,
	currentRole,
) {
	const user = auth.currentUser;
	if (!user) {
		throw new Error("Please sign in first.");
	}

	await user.getIdToken();
	const callable = httpsCallable(functions, "select_target_role", {
		timeout: 300000,
	});
	const payload = { target: { roleId }, skills };
	if (preferences) payload.preferences = preferences;
	if (currentRole) payload.currentRole = currentRole;
	const result = await callable(payload);
	return result.data;
}
