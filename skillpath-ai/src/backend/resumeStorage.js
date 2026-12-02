import { ref as dbRef, getDatabase, update } from "firebase/database";
import "./firebase.jsx"; // makes sure the Firebase app is initialized

/**
 * SkillPath doesn't store resumes. A resume is sent to the
 * get_resume_dashboard Cloud Function, read in memory, and only the results
 * are saved at users/{uid}/resumeAnalysis (see backend/resumeDashboard.js).
 */

// Where an older version of the app kept the resume itself. Cleared here
// too, in case this account was used before the change.
const LEGACY_RESUME_KEYS = [
	"resumePath",
	"resumeFileName",
	"resumeContentType",
	"resumeText",
];

/**
 * Delete what was saved from the user's resume: the results, the skill
 * levels they set, when they added skills, and the resume phrases they left
 * out (those are words from the resume too). Removing a key that doesn't
 * exist is not an error.
 */
export const deleteCurrentResume = async (uid) => {
	const cleared = Object.fromEntries(
		LEGACY_RESUME_KEYS.map((key) => [key, null]),
	);
	await update(dbRef(getDatabase(), `users/${uid}`), {
		...cleared,
		resumeRevision: null,
		resumeAnalysis: null,
		skillLevels: null,
		skillAddedAt: null,
		dismissedPhrases: null,
	});
};
