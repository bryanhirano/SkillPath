import { describe, expect, it } from "vitest";
import fixture from "./progress.fixture.json";
import { applyProgress, readinessFor } from "./progress.js";

// progress.fixture.json is a real analysis from the Python engine
// (information-security-analyst, 6 h/week) with the numbers the server's own
// formulas give after finishing different sets of steps.
const { analysis, cases } = fixture;
const steps = analysis.pathway.steps;
const doneMap = (ids) => Object.fromEntries(ids.map((id) => [id, 1]));

describe("applyProgress", () => {
	it("matches the saved plan when nothing is done", () => {
		const live = applyProgress(analysis, {});
		expect(live.readiness).toBe(analysis.readiness);
		expect(live.weeksLeft).toBe(analysis.pathway.totalWeeks);
		for (const step of steps) {
			expect(live.stepTimes[step.skillId]).toEqual({
				startWeek: step.startWeek,
				endWeek: step.endWeek,
			});
		}
		expect(live.projection.map((p) => p.week)).toEqual(
			analysis.pathway.projection.map((p) => p.week),
		);
		for (const [i, phase] of live.milestones.entries()) {
			const saved = analysis.pathway.milestones[i];
			expect(phase.week).toBe(saved.week);
			expect(phase.readiness).toBeCloseTo(saved.readiness, 1);
			expect(phase.done).toBe(false);
		}
	});

	for (const [name, { done, expected }] of Object.entries(cases)) {
		it(`matches the server's numbers with ${name} steps done`, () => {
			const live = applyProgress(analysis, doneMap(done));
			expect(live.readiness).toBeCloseTo(expected.readiness, 1);
			expect(live.weeksLeft).toBe(expected.weeksLeft);
			expect(live.stepsDone).toBe(expected.stepsDone);
		});
	}

	it("counts plan progress by study hours, separately from readiness", () => {
		const total = steps.reduce((sum, s) => sum + s.hours, 0);
		const first = steps[0];
		const live = applyProgress(analysis, doneMap([first.skillId]));
		expect(live.hoursDone).toBe(first.hours);
		expect(live.planPercent).toBe(Math.round((100 * first.hours) / total));
		expect(applyProgress(analysis, {}).planPercent).toBe(0);
		expect(
			applyProgress(analysis, doneMap(steps.map((s) => s.skillId))).planPercent,
		).toBe(100);
	});

	it("raises the finished step's skill in Where you stand", () => {
		const first = steps[0];
		const live = applyProgress(analysis, doneMap([first.skillId]));
		const row = live.rows.find((r) => r.skillId === first.skillId);
		expect(row.current).toBe(first.toLevel);
		expect(row.raised).toBe(true);
		expect(row.gap).toBe(Math.max(0, row.required - first.toLevel));
		const untouched = live.rows.filter((r) => r.skillId !== first.skillId);
		expect(untouched.every((r) => !r.raised)).toBe(true);
	});

	it("reschedules the remaining steps from today", () => {
		const live = applyProgress(analysis, doneMap([steps[0].skillId]));
		expect(live.stepTimes[steps[0].skillId]).toBeUndefined();
		expect(live.stepTimes[steps[1].skillId].startWeek).toBe(1);
		expect(live.projection[0]).toEqual({ week: 0, readiness: live.readiness });
	});

	it("marks a phase complete when all its steps are done", () => {
		const first = analysis.pathway.milestones[0];
		const ids = first.stepOrders.map(
			(n) => steps.find((s) => s.order === n).skillId,
		);
		const live = applyProgress(analysis, doneMap(ids));
		expect(live.milestones[0].done).toBe(true);
		expect(live.milestones[1].done).toBe(false);
	});

	it("handles a missing analysis", () => {
		const live = applyProgress(undefined, {});
		expect(live.readiness).toBe(100);
		expect(live.weeksLeft).toBe(0);
		expect(live.rows).toEqual([]);
	});
});

describe("readinessFor", () => {
	it("weights each skill by importance and caps it at the required level", () => {
		const rows = [
			{ skillId: "a", required: 4, importance: 5 },
			{ skillId: "b", required: 2, importance: 1 },
		];
		// a: 2 of 4 x 5 = 10; b: capped at 2 x 1 = 2; out of 20 + 2.
		expect(readinessFor({ a: 2, b: 5 }, rows)).toBe(54.5);
		expect(readinessFor({}, [])).toBe(100);
	});
});
