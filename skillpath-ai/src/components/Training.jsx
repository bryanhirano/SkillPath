import { useEffect, useMemo, useState } from "react";
import { useSelector } from "react-redux";
import { Link } from "react-router-dom";
import { loadPathway, saveStepDone } from "../backend/skills.js";
import Loading from "./Loading.jsx";
import ReadinessChart from "./ReadinessChart.jsx";
import { LevelBar, Notice } from "./ui.jsx";

/**
 * The pathway: the latest analysis saved by select_target_role. If the
 * learner changed their skills since it was built, loadPathway rebuilds it
 * first, so the plan always matches the Skills page. Steps come from
 * skillpath/pathway.py, grouped into up to three phases. Steps marked done
 * are saved under users/{uid}/progress/{analysisId}.
 */

const FORMAT_LABELS = {
	course: "Course",
	interactive: "Interactive",
	docs: "Docs",
	book: "Book",
	certification: "Certification",
	project: "Hands-on",
};

const monthYear = (iso, weeks) => {
	const start = iso ? new Date(iso) : new Date();
	if (Number.isNaN(start.getTime())) return null;
	const end = new Date(start.getTime() + weeks * 7 * 24 * 60 * 60 * 1000);
	return end.toLocaleDateString(undefined, { month: "short", year: "numeric" });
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
					{resource.hours ? `, about ${Math.round(resource.hours)} h` : ""}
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

const StepCard = ({ step, done, onToggle, busy }) => (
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
					<strong>
						{step.startWeek === step.endWeek
							? `Week ${step.endWeek}`
							: `Weeks ${step.startWeek}–${step.endWeek}`}
					</strong>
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

const WhereYouStand = ({ analysis }) => {
	const rows = [...(analysis.gaps ?? []), ...(analysis.strengths ?? [])];
	return (
		<section className="stand" aria-labelledby="stand-title">
			<h2 id="stand-title">Where you stand</h2>
			<p className="muted">Each skill the role needs, on a five-level scale.</p>
			<ul className="stand-list">
				{rows.map((row) => {
					const toGo = Math.max(0, row.required - row.current);
					return (
						<li key={row.skillId}>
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
	const doneCount = steps.filter((s) => progress[s.skillId]).length;
	const finish = monthYear(analysis.generatedAt, pathway.totalWeeks);
	const byOrder = Object.fromEntries(steps.map((s) => [s.order, s]));
	const phases = pathway.milestones?.length
		? pathway.milestones
		: [
				{
					title: "Your steps",
					week: pathway.totalWeeks,
					readiness: 100,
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
					<p className="path-summary">{analysis.summary}</p>
					{target.onetCode && (
						<p className="muted small">
							Role requirements based on O*NET {target.onetCode},{" "}
							{target.onetTitle}.{" "}
							<Link to="/goal">Change your goal or study time</Link>
						</p>
					)}
					<dl className="stats">
						<div>
							<dt>ready for the role</dt>
							<dd>
								{Math.round(analysis.readiness ?? 0)}
								<small>%</small>
							</dd>
						</div>
						<div>
							<dt>
								to competency at {pathway.hoursPerWeek} h/week
								{finish ? `, around ${finish}` : ""}
							</dt>
							<dd>
								{pathway.totalWeeks}
								<small> weeks</small>
							</dd>
						</div>
						<div>
							<dt>steps done</dt>
							<dd>
								{doneCount}
								<small> of {steps.length}</small>
							</dd>
						</div>
					</dl>
				</div>
				{pathway.projection?.length > 1 && (
					<figure className="chart-card">
						<figcaption>
							<h2 className="chart-title">Projected readiness</h2>
							<p className="muted small">
								How close you get to the role as you finish each step.
							</p>
						</figcaption>
						<ReadinessChart
							projection={pathway.projection}
							milestones={pathway.milestones}
							totalWeeks={pathway.totalWeeks}
						/>
					</figure>
				)}
			</section>

			{data.rebuilt && (
				<Notice>Updated to match the latest changes to your skills.</Notice>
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
										Through week {phase.week}, reaching{" "}
										{Math.round(phase.readiness)}% readiness
									</p>
									<ol className="route-steps">
										{(phase.stepOrders ?? [])
											.map((n) => byOrder[n])
											.filter(Boolean)
											.map((step) => (
												<StepCard
													key={step.skillId}
													step={step}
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
						<WhereYouStand analysis={analysis} />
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
