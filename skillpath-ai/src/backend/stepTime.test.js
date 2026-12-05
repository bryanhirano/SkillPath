import { describe, expect, it } from "vitest";
import { stepTimeNote } from "./stepTime.js";

const course = (provider, hours, stepHours = hours) => ({
	provider,
	format: "course",
	hours,
	stepHours,
});
const project = (hours) => ({
	provider: "Hands-on",
	format: "project",
	hours,
	stepHours: hours,
});

describe("stepTimeNote", () => {
	it("counts every course and the project", () => {
		// Networking, None to Intermediate: 40 h + 30 h + 10 h = 80 h.
		const step = {
			hours: 80,
			resources: [
				course("Cisco", 40),
				course("Professor Messer", 30),
				project(10),
			],
		};
		expect(stepTimeNote(step)).toBe(
			"Plan for about 80 h: about 40 h with Cisco, 30 h with Professor Messer and 10 h on the project.",
		);
	});

	it("uses the part of a course that covers the step's levels", () => {
		const step = {
			hours: 30,
			resources: [
				course("TryHackMe", 40, 13),
				course("Cisco", 40, 13),
				project(4),
			],
		};
		expect(stepTimeNote(step)).toBe(
			"Plan for about 30 h: about 13 h with TryHackMe, 13 h with Cisco and 4 h on the project.",
		);
	});

	it("adds practice when the skill's estimate is longer", () => {
		const step = {
			hours: 45,
			resources: [course("BCcampus", 25), project(14)],
		};
		expect(stepTimeNote(step)).toBe(
			"Plan for about 45 h: about 25 h with BCcampus, 6 h practising on your own and 14 h on the project.",
		);
		expect(stepTimeNote({ hours: 20, resources: [project(6)] })).toBe(
			"Plan for about 20 h: 14 h of your own study and 6 h on the project.",
		);
	});

	it("doesn't show a breakdown that exceeds an older saved step", () => {
		// Saved before every resource counted: 40 h step, 80 h of resources.
		const step = {
			hours: 40,
			resources: [
				course("Cisco", 40),
				course("Professor Messer", 30),
				project(10),
			],
		};
		expect(stepTimeNote(step)).toBe(
			"Plan for about 40 h, including the 10 h project.",
		);
	});
});
