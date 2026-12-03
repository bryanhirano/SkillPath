import { LEVEL_LABELS } from "./levels.js";

/**
 * Where the learner is now, given the pathway steps they marked done.
 *
 * The saved analysis (from functions/skillpath/gap.py and pathway.py)
 * describes the plan on the day it was built. A finished step means the
 * learner reached that step's level in its skill, so this recomputes, in
 * the browser and with the same formulas as the server:
 *
 * - readiness: each required skill counts min(level, required) x importance,
 *   out of required x importance (gap.py readiness())
 * - the time left: the hours of the steps not done yet, at the learner's
 *   hours per week, scheduled from today in the pathway's order
 * - "Where you stand": each required skill's level, raised by finished steps
 * - the projected-readiness line and the phase targets, from today
 * - how much of the plan is done, by study hours (readiness instead weighs
 *   each skill by how much the role needs it, so the two can differ)
 *
 * Nothing here is saved; the plan itself only changes when it's rebuilt.
 */

/** Importance-weighted share of required proficiency covered, 0-100 (one decimal). */
export function readinessFor(levels, rows) {
	let total = 0;
	let covered = 0;
	for (const row of rows) {
		total += row.required * row.importance;
		covered +=
			Math.min(levels[row.skillId] ?? 0, row.required) * row.importance;
	}
	return total ? Math.round((1000 * covered) / total) / 10 : 100;
}

/**
 * Apply finished steps to a saved analysis.
 *
 * analysis - the saved analysis (gaps, strengths, pathway)
 * progress - { skillId: timestamp } for the steps marked done
 *
 * Returns { readiness, startReadiness, hoursLeft, hoursDone, planPercent,
 * weeksLeft, stepsDone, stepTimes, rows, projection, milestones }, where
 * stepTimes maps each remaining step's skillId to { startWeek, endWeek }
 * counted from today, and planPercent is the share of the plan's study
 * hours in finished steps.
 */
export function applyProgress(analysis, progress = {}) {
	const pathway = analysis?.pathway ?? {};
	const steps = pathway.steps ?? [];
	const hoursPerWeek = pathway.hoursPerWeek || 1;
	const required = [...(analysis?.gaps ?? []), ...(analysis?.strengths ?? [])];
	const isDone = (step) => Boolean(progress?.[step.skillId]);

	// Levels before the plan started, raised by every finished step.
	const levels = Object.fromEntries(
		required.map((r) => [r.skillId, r.current]),
	);
	const startReadiness = readinessFor(levels, required);
	for (const step of steps.filter(isDone)) {
		levels[step.skillId] = Math.max(levels[step.skillId] ?? 0, step.toLevel);
	}
	const readiness = readinessFor(levels, required);

	// Reschedule the steps that are left, from today, in the same order.
	const remaining = steps.filter((step) => !isDone(step));
	const stepTimes = {};
	const readinessAfter = {};
	const projection = [{ week: 0, readiness }];
	const running = { ...levels };
	let elapsed = 0;
	for (const step of remaining) {
		const start = elapsed;
		elapsed += step.hours;
		stepTimes[step.skillId] = {
			startWeek: Math.floor(start / hoursPerWeek) + 1,
			endWeek: Math.max(1, Math.ceil(elapsed / hoursPerWeek)),
		};
		running[step.skillId] = Math.max(running[step.skillId] ?? 0, step.toLevel);
		readinessAfter[step.order] = readinessFor(running, required);
		projection.push({
			week: stepTimes[step.skillId].endWeek,
			readiness: readinessAfter[step.order],
		});
	}
	const weeksLeft = remaining.length ? Math.ceil(elapsed / hoursPerWeek) : 0;
	const hoursTotal = steps.reduce((sum, step) => sum + step.hours, 0);
	const hoursDone = hoursTotal - elapsed;
	const planPercent = hoursTotal
		? Math.round((100 * hoursDone) / hoursTotal)
		: 0;

	// Phases: when each finishes from today, and the readiness it reaches.
	const byOrder = Object.fromEntries(steps.map((s) => [s.order, s]));
	const milestones = (pathway.milestones ?? []).map((phase) => {
		const left = (phase.stepOrders ?? [])
			.map((n) => byOrder[n])
			.filter((s) => s && !isDone(s));
		if (!left.length) return { ...phase, done: true, week: 0, readiness };
		const last = left.at(-1);
		return {
			...phase,
			done: false,
			week: stepTimes[last.skillId].endWeek,
			readiness: readinessAfter[last.order],
		};
	});

	const rows = required.map((row) => {
		const current = Math.max(row.current, levels[row.skillId] ?? 0);
		return {
			...row,
			current,
			currentLabel: LEVEL_LABELS[current],
			gap: Math.max(0, row.required - current),
			raised: current > row.current, // a finished step moved it up
		};
	});

	return {
		readiness,
		startReadiness,
		hoursLeft: Math.round(elapsed),
		hoursDone: Math.round(hoursDone),
		planPercent,
		weeksLeft,
		stepsDone: steps.length - remaining.length,
		stepTimes,
		rows,
		projection,
		milestones,
	};
}
