import { get, getDatabase, ref, serverTimestamp, set } from "firebase/database";
import { getFunctions, httpsCallable } from "firebase/functions";
// The same catalog file the Cloud Functions use, bundled at build time. It is
// the fallback when list_target_roles doesn't send the skill list (for
// example, functions deployed before that field was added).
import skillsData from "../../../functions/skillpath/data/skills.json";
import { selectTargetRole } from "./firebase.jsx";
import { LEVEL_LABELS } from "./levels.js";
import { getSavedResumeDashboard } from "./resumeDashboard.js";

/**
 * Everything the skills, goal and pathway pages share:
 * - the catalog of roles and skills (from the list_target_roles function),
 * - the learner's skill profile: skills found in the resume, with their own
 *   level changes applied, plus skills they added by hand,
 * - small writers for level changes, dismissed phrases and step progress.
 *
 * Where things are stored (all under users/{uid}, writable by the owner):
 * - skillLevels/{skillId}: the level the learner chose (0-5). 0 hides a skill
 *   found in the resume; a skill that is not in the resume is "added".
 * - skillAddedAt/{skillId}: when an added skill was added, so added skills
 *   stay in the order they were added (at the bottom of the list).
 * - dismissedPhrases/{key}: unmatched resume phrases the learner left out.
 * - progress/{analysisId}/{skillId}: when a pathway step was marked done.
 */

export { LEVEL_LABELS };

export const DEFAULT_ADDED_LEVEL = 2;

export const FORMAT_OPTIONS = [
	{ id: "course", label: "Courses" },
	{ id: "interactive", label: "Interactive labs" },
	{ id: "docs", label: "Documentation" },
	{ id: "book", label: "Books" },
	{ id: "certification", label: "Certifications" },
	{ id: "project", label: "Projects" },
];

export const PACE_OPTIONS = [
	{ id: "slow", label: "I take my time" },
	{ id: "steady", label: "Typical" },
	{ id: "fast", label: "I pick things up fast" },
];

const functions = () => getFunctions(undefined, "us-central1");

const BUNDLED_SKILLS = skillsData.skills
	.map((s) => ({
		id: s.id,
		name: s.name,
		category: s.category,
		aliases: (s.aliases ?? []).slice(0, 8),
	}))
	.sort((a, b) => a.name.localeCompare(b.name));
const BUNDLED_CATEGORIES = skillsData.categories;

/**
 * Roles, skills and categories, plus the saved target and latest analysis.
 * Not cached: the saved target changes when the learner builds a pathway.
 */
export async function loadCatalog() {
	const { data } = await httpsCallable(functions(), "list_target_roles")({});
	return {
		roles: data?.roles ?? [],
		skills: data?.skills?.length ? data.skills : BUNDLED_SKILLS,
		categories:
			data?.categories && Object.keys(data.categories).length
				? data.categories
				: BUNDLED_CATEGORIES,
		savedTarget: data?.savedTarget ?? null,
		latestAnalysisId: data?.latestAnalysisId ?? null,
		latestAnalysis: data?.latestAnalysis ?? null,
		// Fingerprint of the skills, roles and resources the server has now.
		catalogVersion: data?.catalogVersion ?? null,
	};
}

/** Database key for an unmatched phrase (keys cannot contain . # $ [ ] /). */
export function phraseKey(text) {
	return (
		encodeURIComponent(String(text).toLowerCase().trim().slice(0, 120))
			.replace(/\./g, "%2E")
			.replace(/[#$[\]]/g, "_")
			// Non-English letters encode to up to 9 characters each; the database
			// rules allow keys of at most 400.
			.slice(0, 400)
	);
}

/**
 * Whether an unmatched phrase is worth showing. The skill tagger sometimes
 * returns fragments ("-down") or school names ("air university"), which are
 * not skills.
 */
export function isUsefulPhrase(text) {
	const t = String(text ?? "").trim();
	if (!/^[\p{L}\p{N}]/u.test(t)) return false;
	if ((t.match(/\p{L}/gu) ?? []).length < 3) return false;
	if (/\b(university|college|school|institute|academy|polytechnic)\b/i.test(t))
		return false;
	return true;
}

/** How to name the resume in a sentence: its file name, or "your pasted resume". */
export const resumeLabel = (fileName) =>
	!fileName
		? "your resume"
		: fileName === "Pasted resume"
			? "your pasted resume"
			: fileName;

const isLevel = (value) => Number.isInteger(value) && value >= 0 && value <= 5;

// The function answers not-found when no resume has been read yet.
const noResume = (error) => error?.code === "functions/not-found";

/**
 * The learner's skills.
 *
 * Returns { hasResume, fileName, active, removed, unmapped, catalog, dashboard }
 * where dashboard is the saved resume analysis (skills, education, the file's
 * name and length; never the resume itself) or null,
 * active skills have level 1-5, and removed ones are resume skills set to 0.
 * Each skill: { skillId, name, category, level, estimatedLevel, userSet,
 * added, evidence, levelReasons }.
 */
export async function loadSkillProfile(uid) {
	const database = getDatabase();
	const [catalog, overridesSnap, dismissedSnap, addedAtSnap] =
		await Promise.all([
			loadCatalog(),
			get(ref(database, `users/${uid}/skillLevels`)),
			get(ref(database, `users/${uid}/dismissedPhrases`)),
			get(ref(database, `users/${uid}/skillAddedAt`)),
		]);

	let dashboard = null;
	try {
		dashboard = await getSavedResumeDashboard(uid);
	} catch (error) {
		if (!noResume(error)) throw error;
	}

	const overrides = overridesSnap.val() ?? {};
	const addedAt = addedAtSnap.val() ?? {};
	const dismissed = dismissedSnap.val() ?? {};
	const byId = Object.fromEntries(catalog.skills.map((s) => [s.id, s]));

	// The order never depends on the level the learner picks, so rows stay put
	// while they edit: resume skills by the estimated level, then added skills
	// in the order they were added.
	const fromResume = (dashboard?.skills ?? [])
		.map((skill) => ({ ...skill, added: false }))
		.sort(
			(a, b) =>
				(b.estimatedLevel ?? 0) - (a.estimatedLevel ?? 0) ||
				(b.confidence ?? 0) - (a.confidence ?? 0) ||
				a.name.localeCompare(b.name),
		);
	const found = new Set(fromResume.map((s) => s.skillId));
	const added = Object.entries(overrides)
		.filter(([id, level]) => !found.has(id) && byId[id] && isLevel(level))
		.map(([id, level]) => ({
			skillId: id,
			name: byId[id].name,
			category: byId[id].category,
			level,
			estimatedLevel: null,
			userSet: true,
			added: true,
			evidence: [],
			levelReasons: [],
		}))
		.sort(
			(a, b) =>
				(addedAt[a.skillId] ?? 0) - (addedAt[b.skillId] ?? 0) ||
				a.name.localeCompare(b.name),
		);

	const active = [...fromResume, ...added].filter((s) => s.level > 0);
	const removed = fromResume.filter((s) => s.level === 0);
	const unmapped = (dashboard?.unmapped ?? []).filter(
		(p) => p?.text && isUsefulPhrase(p.text) && !dismissed[phraseKey(p.text)],
	);

	return {
		hasResume: Boolean(dashboard),
		fileName: dashboard?.source?.fileName ?? null,
		active,
		removed,
		unmapped,
		catalog,
		dashboard,
	};
}

/**
 * Save a level for one skill and return the updated skill.
 * For a skill found in the resume, choosing its estimate again clears the
 * override. For an added skill, level 0 deletes it.
 */
export async function saveSkillLevel(uid, skill, level) {
	let value = level;
	if (skill.added) {
		value = level > 0 ? level : null;
	} else if (level === skill.estimatedLevel) {
		value = null;
	}
	const db = getDatabase();
	await set(ref(db, `users/${uid}/skillLevels/${skill.skillId}`), value);
	if (skill.added && value === null) {
		await set(ref(db, `users/${uid}/skillAddedAt/${skill.skillId}`), null);
	}
	return { ...skill, level, userSet: skill.added || value !== null };
}

/** Add a catalog skill at a level (Beginner unless given). */
export async function addSkill(uid, catalogSkill, level = DEFAULT_ADDED_LEVEL) {
	const db = getDatabase();
	await set(ref(db, `users/${uid}/skillLevels/${catalogSkill.id}`), level);
	await set(
		ref(db, `users/${uid}/skillAddedAt/${catalogSkill.id}`),
		serverTimestamp(),
	);
	return {
		skillId: catalogSkill.id,
		name: catalogSkill.name,
		category: catalogSkill.category,
		level,
		estimatedLevel: null,
		userSet: true,
		added: true,
		evidence: [],
		levelReasons: [],
	};
}

/** Hide an unmatched resume phrase for good. */
export function dismissPhrase(uid, text) {
	return set(
		ref(getDatabase(), `users/${uid}/dismissedPhrases/${phraseKey(text)}`),
		true,
	);
}

/** Steps marked done in one analysis: { skillId: timestamp }. */
export async function loadProgress(uid, analysisId) {
	if (!analysisId) return {};
	const snap = await get(
		ref(getDatabase(), `users/${uid}/progress/${analysisId}`),
	);
	return snap.val() ?? {};
}

/** Mark a pathway step done (true) or not done (false). */
export function saveStepDone(uid, analysisId, skillId, done) {
	return set(
		ref(getDatabase(), `users/${uid}/progress/${analysisId}/${skillId}`),
		done ? serverTimestamp() : null,
	);
}

/** The catalog skill whose name or alias is exactly `query`, if any. */
export function exactSkill(skills, query) {
	const q = query.trim().toLowerCase();
	if (!q) return null;
	return (
		skills.find((s) => s.name.toLowerCase() === q) ??
		skills.find((s) => (s.aliases ?? []).some((a) => a.toLowerCase() === q)) ??
		null
	);
}

/**
 * Catalog skills matching a search, best first. Matches the name or an alias
 * ("postgres" finds SQL). `exclude` is a Set of skill ids to leave out.
 */
export function searchSkills(skills, query, exclude = new Set(), limit = 8) {
	const q = query.trim().toLowerCase();
	if (!q) return [];
	const scored = [];
	for (const skill of skills) {
		if (exclude.has(skill.id)) continue;
		const name = skill.name.toLowerCase();
		let score = -1;
		if (name === q) score = 0;
		else if (name.startsWith(q)) score = 1;
		else if (name.includes(q)) score = 2;
		else if ((skill.aliases ?? []).some((a) => a.toLowerCase().startsWith(q)))
			score = 3;
		else if ((skill.aliases ?? []).some((a) => a.toLowerCase().includes(q)))
			score = 4;
		if (score >= 0) scored.push([score, skill]);
	}
	return scored
		.sort((a, b) => a[0] - b[0] || a[1].name.localeCompare(b[1].name))
		.slice(0, limit)
		.map(([, skill]) => skill);
}

/** Whether the skills an analysis was built from differ from the current ones. */
export function skillsChanged(inputSkills, activeSkills) {
	const before =
		inputSkills && typeof inputSkills === "object" ? inputSkills : {};
	const now = Object.fromEntries(
		activeSkills.filter((s) => s.level > 0).map((s) => [s.skillId, s.level]),
	);
	const beforeIds = Object.keys(before).filter((id) => before[id] > 0);
	if (beforeIds.length !== Object.keys(now).length) return true;
	return beforeIds.some((id) => now[id] !== before[id]);
}

const pendingRebuilds = new Map();

/**
 * The learner's current pathway. If their skills changed since it was built,
 * or it was built from older catalog data, it is rebuilt first (same role,
 * preferences and current role), and steps they had marked done carry over
 * when the step is still in the plan.
 *
 * `onRebuild()` is called just before a rebuild starts, so the page can say so.
 * Returns { profile, analysis, analysisId, progress, rebuilt, rebuiltFor,
 * rebuildError }, where rebuiltFor is "skills" or "catalog".
 */
export async function loadPathway(uid, { onRebuild } = {}) {
	const profile = await loadSkillProfile(uid);
	const { latestAnalysis, latestAnalysisId, savedTarget, catalogVersion } =
		profile.catalog;
	const analysis = latestAnalysis;
	const analysisId = latestAnalysisId;
	const progress = await loadProgress(uid, analysisId).catch(() => ({}));

	const canRebuild = Boolean(analysis && savedTarget?.roleId);
	// Rebuild when the learner's skills changed, or when the pathway was made
	// from older catalog data (for example before new resources were added).
	const skillsMoved =
		canRebuild && skillsChanged(analysis.inputSkills, profile.active);
	const catalogMoved =
		canRebuild &&
		Boolean(catalogVersion) &&
		analysis.catalogVersion !== catalogVersion;
	if (!skillsMoved && !catalogMoved) {
		return { profile, analysis, analysisId, progress, rebuilt: false };
	}
	const rebuiltFor = skillsMoved ? "skills" : "catalog";

	onRebuild?.();
	if (!pendingRebuilds.has(uid)) {
		const skills = profile.active.map(({ skillId, level }) => ({
			skillId,
			level,
		}));
		const request = selectTargetRole(
			savedTarget.roleId,
			skills,
			analysis.preferences,
			analysis.currentRole || undefined,
		).finally(() => pendingRebuilds.delete(uid));
		pendingRebuilds.set(uid, request);
	}
	try {
		const result = await pendingRebuilds.get(uid);
		if (!result?.analysis || !result.analysisId) {
			return { profile, analysis, analysisId, progress, rebuilt: false };
		}
		const steps = new Set(
			(result.analysis.pathway?.steps ?? []).map((s) => s.skillId),
		);
		const carried = {};
		await Promise.all(
			Object.keys(progress)
				.filter((skillId) => progress[skillId] && steps.has(skillId))
				.map(async (skillId) => {
					await saveStepDone(uid, result.analysisId, skillId, true);
					carried[skillId] = Date.now();
				}),
		).catch(() => {});
		return {
			profile,
			analysis: result.analysis,
			analysisId: result.analysisId,
			progress: carried,
			rebuilt: true,
			rebuiltFor,
		};
	} catch (error) {
		// Show the older pathway rather than nothing, and say it is out of date.
		return {
			profile,
			analysis,
			analysisId,
			progress,
			rebuilt: false,
			rebuildError: error?.message || "Your pathway couldn't be updated.",
		};
	}
}
