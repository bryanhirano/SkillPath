/**
 * The time note under each pathway step, e.g.
 * "Plan for about 80 h: about 40 h with Cisco, 30 h with Professor Messer
 * and 10 h on the project."
 *
 * A step's hours come from functions/skillpath/pathway.py, which counts
 * every resource listed: the part of each course that covers the step's
 * levels (`stepHours`) plus the practice project. When the skill's own
 * estimate is longer, the difference is practice on your own. So the note
 * always adds up to the step's hours.
 */

const share = (r) => Math.round(r.stepHours ?? r.hours ?? 0);

/** "A, B and C" */
const joinList = (parts) =>
	parts.length > 2
		? `${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}`
		: parts.join(" and ");

export function stepTimeNote(step) {
	const total = Math.round(step.hours ?? 0);
	const resources = step.resources ?? [];
	const courses = resources.filter((r) => r.format !== "project");
	const project = resources
		.filter((r) => r.format === "project")
		.reduce((sum, r) => sum + share(r), 0);
	const listed = project + courses.reduce((sum, r) => sum + share(r), 0);

	// A pathway saved before the step hours counted every resource: don't
	// show a breakdown that adds up to more than the step. It's rebuilt
	// automatically once the updated functions are deployed.
	if (listed > total + 1) {
		return project
			? `Plan for about ${total} h, including the ${project} h project.`
			: `Plan for about ${total} h.`;
	}

	const parts = courses.map(
		(r, i) => `${i === 0 ? "about " : ""}${share(r)} h with ${r.provider}`,
	);
	const practice = total - listed;
	if (practice > 0) {
		parts.push(
			courses.length
				? `${practice} h practising on your own`
				: `${practice} h of your own study`,
		);
	}
	if (project) parts.push(`${project} h on the project`);
	return parts.length
		? `Plan for about ${total} h: ${joinList(parts)}.`
		: `Plan for about ${total} h.`;
}
