import { get, getDatabase, ref } from "firebase/database";
import { getFunctions, httpsCallable } from "firebase/functions";
import { auth } from "./firebase.jsx";

/**
 * The saved results of reading a resume, and sending a new resume to be read.
 *
 * Resumes are never stored. A new one goes straight to the
 * get_resume_dashboard Cloud Function inside the request; the function reads
 * it in memory and saves only the results to users/{uid}/resumeAnalysis.
 */

// Keep in sync with DASHBOARD_CACHE_VERSION in functions/main.py.
const CACHE_VERSION = 2;
const ANALYSIS_TIMEOUT_MS = 300000; // the first read loads the models

const dashboardFunction = () =>
	httpsCallable(
		getFunctions(undefined, "us-central1"),
		"get_resume_dashboard",
		{
			timeout: ANALYSIS_TIMEOUT_MS,
		},
	);

/** Apply the user's latest manual level choices to saved model estimates. */
export function applyDashboardLevels(skills, overrides) {
	const choices = overrides && typeof overrides === "object" ? overrides : {};
	return (skills ?? [])
		.map((skill) => {
			const estimatedLevel = skill.estimatedLevel ?? skill.level;
			const chosen = choices[skill.skillId];
			const userSet = Number.isInteger(chosen) && chosen >= 0 && chosen <= 5;
			return {
				...skill,
				estimatedLevel,
				level: userSet ? chosen : estimatedLevel,
				userSet,
			};
		})
		.sort(
			(a, b) =>
				b.level - a.level ||
				(b.confidence ?? 0) - (a.confidence ?? 0) ||
				a.name.localeCompare(b.name),
		);
}

const isCurrent = (saved) =>
	saved &&
	saved.cacheVersion === CACHE_VERSION &&
	(saved.skills == null || Array.isArray(saved.skills)) &&
	saved.source &&
	saved.analysis;

/**
 * The saved results, read straight from the database.
 *
 * Results saved by an older version of the app still contain the resume
 * text; for those the function is called once, which removes the text and
 * returns the rest. With nothing saved it fails with code functions/not-found.
 */
export async function getSavedResumeDashboard(uid) {
	if (!uid || auth.currentUser?.uid !== uid) {
		throw new Error("Please sign in to view your own dashboard.");
	}

	const database = getDatabase();
	const [savedSnap, overridesSnap] = await Promise.all([
		get(ref(database, `users/${uid}/resumeAnalysis`)),
		get(ref(database, `users/${uid}/skillLevels`)),
	]);
	const saved = savedSnap.val();
	if (isCurrent(saved)) {
		return {
			...saved,
			skills: applyDashboardLevels(saved.skills, overridesSnap.val()),
		};
	}

	const { data } = await dashboardFunction()({});
	if (data?.status !== "success") {
		throw new Error("Your saved results couldn't be loaded. Please try again.");
	}
	return data;
}

/** Read a File as base64, without the "data:...;base64," prefix. */
const toBase64 = (file) =>
	new Promise((resolve, reject) => {
		const reader = new FileReader();
		reader.onload = () => resolve(String(reader.result).split(",", 2)[1] ?? "");
		reader.onerror = () =>
			reject(reader.error ?? new Error("The file couldn't be read."));
		reader.readAsDataURL(file);
	});

/**
 * Send a resume to be read. Nothing is uploaded to Storage: the file or text
 * travels in this one request and only the results are saved.
 *
 *   resume - { file: File } or { text: string }
 *   acceptNonResume - true after the learner saw "This doesn't look like a
 *     resume" and chose to continue with the same document
 *
 * Throws the function's error; a document that doesn't look like a resume
 * has err.details.reason === "not_a_resume" and err.details.reasons.
 */
export async function analyzeResume(resume, { acceptNonResume = false } = {}) {
	if (!auth.currentUser) throw new Error("Please sign in first.");
	const payload = resume.file
		? { fileName: resume.file.name, file: await toBase64(resume.file) }
		: { text: resume.text };
	const { data } = await dashboardFunction()({
		resume: payload,
		acceptNonResume,
	});
	if (data?.status !== "success") {
		throw new Error("Your resume wasn't read. Please try again.");
	}
	return data;
}
