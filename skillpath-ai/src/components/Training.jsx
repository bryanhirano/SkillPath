import { useEffect, useMemo, useState } from "react";
import { useSelector } from "react-redux";
import { Link } from "react-router-dom";
import { applyProgress } from "../backend/progress.js";
import { loadPathway, saveStepDone } from "../backend/skills.js";
import { stepTimeNote } from "../backend/stepTime.js";
import Loading from "./Loading.jsx";
import ReadinessChart from "./ReadinessChart.jsx";
import { LevelBar, Notice } from "./ui.jsx";

/**
 * The pathway: the latest analysis saved by select_target_role. If the
 * learner changed their skills since it was built, loadPathway rebuilds it
 * first, so the plan always matches the Skills page. Steps come from
 * skillpath/pathway.py, grouped into up to three phases. Steps marked done
 * are saved under users/{uid}/progress/{analysisId}, and every number on
 * the page (readiness, weeks left, step weeks, phases, the chart and
 * "Where you stand") is recalculated from them (backend/progress.js).
 */

const FORMAT_LABELS = {
	course: "Course",
	interactive: "Interactive",
	docs: "Docs",
	book: "Book",
	certification: "Certification",
	project: "Hands-on",
};

/** "Mar 2027": the month `weeks` weeks from today. */
const monthYear = (weeks) => {
	const end = new Date(Date.now() + weeks * 7 * 24 * 60 * 60 * 1000);
	return end.toLocaleDateString(undefined, { month: "short", year: "numeric" });
};

/**
 * ", about 6 h", or ", about 13 h of its 40 h for this step" when only part
 * of a longer course covers the step's levels (stepHours, from pathway.py).
 */
const resourceHours = (resource) => {
	const full = Math.round(resource.hours || 0);
	const part = Math.round(resource.stepHours ?? resource.hours ?? 0);
	if (!full) return "";
	return part && part < full
		? `, about ${part} h of its ${full} h for this step`
		: `, about ${full} h`;
};

const Resource = ({ resource }) => {
	const isProject = resource.format === "project" && !resource.url;
	return (
		<li className="resource">
			<div className="resource-main">
				{resource.url ? (
					<a href={resource.url} target="_blank" rel="noopener noreferrer">
						{resource.title}
					</a>
				) : (
					<span className={isProject ? "resource-project" : ""}>
						{resource.title}
					</span>
				)}
				<span className="resource-meta">
					{resource.provider}
					{resourceHours(resource)}
				</span>
			</div>
			<div className="resource-tags">
				<span className="tag">
					{FORMAT_LABELS[resource.format] ?? resource.format}
				</span>
				<span className={`tag ${resource.cost === "free" ? "tag-free" : ""}`}>
					{resource.cost === "free" ? "Free" : resource.cost}
				</span>
			</div>
		</li>
	);
};

/**
 * The summary under the title, written the way functions/skillpath/engine.py
 * writes it, but from the numbers after the finished steps.
 */
const liveSummary = (title, live, hoursPerWeek) => {
	const left = live.rows
		.filter((row) => row.gap > 0)
		.sort(
			(a, b) =>
				b.gap * b.importance - a.gap * a.importance ||
				b.importance - a.importance ||
				a.name.localeCompare(b.name),
		);
	if (!left.length) {
		return `You now meet every core requirement for ${title}. Consider the electives to keep growing.`;
	}
	const top = left
		.slice(0, 3)
		.map((row) => row.name)
		.join(", ");
	const weeks = `${live.weeksLeft} week${live.weeksLeft === 1 ? "" : "s"}`;
	return [
		`You're ${Math.round(live.readiness)}% of the way to ${title}.`,
		`The biggest gaps left are ${top}.`,
		`At ${hoursPerWeek} hours a week, the rest of the pathway takes about ${weeks} (${live.hoursLeft} hours).`,
	].join(" ");
};

/** "Week 3" or "Weeks 3–5", counted from today. */
const weekRange = (time) =>
	time.startWeek === time.endWeek
		? `Week ${time.endWeek}`
		: `Weeks ${time.startWeek}–${time.endWeek}`;

const StepCard = ({ step, time, done, onToggle, busy }) => (
	<li className={`route-step ${done ? "is-done" : ""}`}>
		<span className="route-marker" aria-hidden="true" />
		<article className="step-card">
			<header className="step-head">
				<div>
					<h4 className="step-name">{step.name}</h4>
					<p className="step-levels">
						{step.fromLabel} to <strong>{step.toLabel}</strong>
					</p>
				</div>
				<div className="step-time">
					<strong>{done || !time ? "Done" : weekRange(time)}</strong>
					<span>about {step.hours} hours</span>
				</div>
			</header>
			<p className="step-reason">{step.reason}</p>
			{step.resources?.length > 0 && (
				<ul className="resources">
					{step.resources.map((r) => (
						<Resource key={r.id} resource={r} />
					))}
				</ul>
			)}
			{!done && <p className="step-time-note">{stepTimeNote(step)}</p>}
			<footer className="step-foot">
				<label className="done-toggle">
					<input
						type="checkbox"
						checked={done}
						onChange={onToggle}
						disabled={busy}
					/>
					{done ? "Done" : "Mark as done"}
				</label>
			</footer>
		</article>
	</li>
);

/** Each required skill's level, including what finished steps added. */
const WhereYouStand = ({ rows }) => {
	const raised = rows.some((row) => row.raised);
	return (
		<section className="stand" aria-labelledby="stand-title">
			<h2 id="stand-title">Where you stand</h2>
			<p className="muted">
				Each skill the role needs, on a five-level scale
				{raised ? ", including the steps you've finished." : "."}
			</p>
			<ul className="stand-list">
				{rows.map((row) => {
					const toGo = Math.max(0, row.required - row.current);
					return (
						<li key={row.skillId} className={row.raised ? "is-raised" : ""}>
							<div className="stand-head">
								<span className="stand-name">{row.name}</span>
								<span className="stand-gap">
									{toGo === 0
										? "Meets it"
										: `${toGo} level${toGo === 1 ? "" : "s"} to go`}
								</span>
							</div>
							<LevelBar
								current={row.current}
								required={row.required}
								label={`${row.name}: ${row.currentLabel} now, ${row.requiredLabel} needed`}
							/>
						</li>
					);
				})}
			</ul>
			<div className="legend small">
				<span>
					<i className="legend-have" /> Your level
				</span>
				<span>
					<i className="legend-need" /> Still to learn
				</span>
			</div>
		</section>
	);
};

const Training = () => {
	const uid = useSelector((state) => state.authedUser);
	const [data, setData] = useState(null);
	const [error, setError] = useState("");
	const [progress, setProgress] = useState({});
	const [busyStep, setBusyStep] = useState(null);
	const [rebuilding, setRebuilding] = useState(false);

	useEffect(() => {
		if (!uid) return;
		let cancelled = false;
		loadPathway(uid, { onRebuild: () => !cancelled && setRebuilding(true) })
			.then((result) => {
				if (cancelled) return;
				setData(result);
				setProgress(result.progress);
				setRebuilding(false);
			})
			.catch((err) => {
				if (!cancelled)
					setError(err?.message || "Your pathway couldn't be loaded.");
			});
		return () => {
			cancelled = true;
		};
	}, [uid]);

	const analysis = data?.analysis;
	const pathway = analysis?.pathway;
	const steps = useMemo(() => pathway?.steps ?? [], [pathway]);
	// Readiness, weeks left, phases and levels with the finished steps applied.
	const live = useMemo(
		() => applyProgress(analysis, progress),
		[analysis, progress],
	);

	const toggle = async (step) => {
		const done = !progress[step.skillId];
		setBusyStep(step.skillId);
		setProgress((p) => ({
			...p,
			[step.skillId]: done ? Date.now() : undefined,
		}));
		try {
			await saveStepDone(uid, data.analysisId, step.skillId, done);
		} catch {
			setProgress((p) => ({
				...p,
				[step.skillId]: done ? undefined : Date.now(),
			}));
			setError("That change wasn't saved. Try again.");
		} finally {
			setBusyStep(null);
		}
	};

	if (error && !data) {
		return (
			<div className="page">
				<Notice kind="error">{error}</Notice>
			</div>
		);
	}
	if (!data) {
		return rebuilding ? (
			<Loading
				title="Updating your pathway…"
				detail="Your skills changed, so we're rebuilding the plan to match them."
			/>
		) : (
			<Loading title="Loading your pathway…" />
		);
	}

	if (!analysis || !pathway) {
		return (
			<div className="page page-narrow empty-state">
				<h1>No pathway yet</h1>
				<p className="lead">
					Choose the role you want and how much time you have, and we'll lay out
					what to learn and in what order.
				</p>
				<Link className="btn btn-primary" to="/goal">
					Choose your goal
				</Link>
			</div>
		);
	}

	const target = analysis.target ?? {};
	const allDone = steps.length > 0 && live.stepsDone === steps.length;
	const finish = live.weeksLeft ? monthYear(live.weeksLeft) : null;
	const gained = Math.round(live.readiness) - Math.round(live.startReadiness);
	const byOrder = Object.fromEntries(steps.map((s) => [s.order, s]));
	const phases = live.milestones.length
		? live.milestones
		: [
				{
					title: "Your steps",
					done: allDone,
					week: live.weeksLeft,
					readiness: live.projection.at(-1)?.readiness ?? live.readiness,
					stepOrders: steps.map((s) => s.order),
				},
			];

	return (
		<div className="page">
			<section className="path-hero">
				<div className="path-intro">
					{analysis.currentRole && (
						<p className="path-from">From {analysis.currentRole}</p>
					)}
					<h1>Your path to {target.title}</h1>
					<p className="path-summary">
						{live.stepsDone
							? liveSummary(target.title, live, pathway.hoursPerWeek)
							: analysis.summary}
					</p>
					{target.onetCode && (
						<p className="muted small">
							Role requirements based on O*NET {target.onetCode},{" "}
							{target.onetTitle}.{" "}
							<Link to="/goal">Change your goal or study time</Link>
						</p>
					)}
					<dl className="stats">
						<div>
							<dt>
								ready for the role
								{gained > 0 ? `, up ${gained} points from finished steps` : ""}
							</dt>
							<dd>
								{Math.round(live.readiness)}
								<small>%</small>
							</dd>
						</div>
						<div>
							<dt>
								{allDone
									? "left: every step is done"
									: `left at ${pathway.hoursPerWeek} h/week${finish ? `, around ${finish}` : ""}`}
							</dt>
							<dd>
								{live.weeksLeft}
								<small> week{live.weeksLeft === 1 ? "" : "s"}</small>
							</dd>
						</div>
						<div>
							<dt>
								of your plan done ({live.stepsDone} of {steps.length} steps)
							</dt>
							<dd>
								{live.planPercent}
								<small>%</small>
							</dd>
						</div>
					</dl>
					{steps.length > 0 && (
						<p className="muted small stats-note">
							Readiness weighs each skill by how much the role needs it, so it
							can rise faster or slower than your plan.
						</p>
					)}
				</div>
				{live.projection.length > 1 && (
					<figure className="chart-card">
						<figcaption>
							<h2 className="chart-title">Projected readiness</h2>
							<p className="muted small">
								How close you get to the role as you finish each remaining step.
							</p>
						</figcaption>
						<ReadinessChart
							projection={live.projection}
							milestones={live.milestones.filter((m) => !m.done)}
							totalWeeks={live.weeksLeft}
						/>
					</figure>
				)}
			</section>

			{data.rebuilt && (
				<Notice>
					{data.rebuiltFor === "catalog"
						? "Updated with new learning resources. Steps you marked done are kept."
						: "Updated to match the latest changes to your skills."}
				</Notice>
			)}
			{data.rebuildError && (
				<Notice kind="error">
					This pathway doesn't include your latest skill changes yet:{" "}
					{data.rebuildError} Reload the page to try again.
				</Notice>
			)}
			{error && <Notice kind="error">{error}</Notice>}

			{steps.length === 0 ? (
				<Notice>
					You already meet every requirement for {target.title}. No training
					needed.
				</Notice>
			) : (
				<div className="path-body">
					<section className="pathway" aria-labelledby="pathway-title">
						<div className="pathway-head">
							<h2 id="pathway-title">Your pathway</h2>
							<p className="muted small">
								Ordered so each step builds on the one before it.
							</p>
						</div>
						<ol className="route">
							{phases.map((phase) => (
								<li key={phase.title} className="route-phase">
									<span className="route-node" aria-hidden="true" />
									<h3 className="phase-title">{phase.title}</h3>
									<p className="muted phase-meta">
										{phase.done
											? "Phase complete"
											: `Through week ${phase.week}, reaching ${Math.round(phase.readiness)}% readiness`}
									</p>
									<ol className="route-steps">
										{(phase.stepOrders ?? [])
											.map((n) => byOrder[n])
											.filter(Boolean)
											.map((step) => (
												<StepCard
													key={step.skillId}
													step={step}
													time={live.stepTimes[step.skillId]}
													done={Boolean(progress[step.skillId])}
													busy={busyStep === step.skillId}
													onToggle={() => toggle(step)}
												/>
											))}
									</ol>
								</li>
							))}
						</ol>
					</section>
					<aside className="path-side">
						<WhereYouStand rows={live.rows} />
						{analysis.electives?.length > 0 && (
							<section className="electives" aria-labelledby="electives-title">
								<h2 id="electives-title">Also worth exploring</h2>
								<ul>
									{analysis.electives.map((e) => (
										<li key={e.skillId}>
											<strong>{e.name}</strong>
											<span className="muted small">{e.why}</span>
										</li>
									))}
								</ul>
							</section>
						)}
					</aside>
				</div>
			)}
		</div>
	);
};

export default Training;
