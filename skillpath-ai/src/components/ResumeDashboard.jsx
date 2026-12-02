import { useEffect, useState } from "react";
import { useSelector } from "react-redux";
import { Link, useNavigate } from "react-router-dom";
import { deleteCurrentResume } from "../backend/resumeStorage.js";
import { LEVEL_LABELS, loadPathway, resumeLabel } from "../backend/skills.js";
import Loading from "./Loading.jsx";
import { LevelBar, Notice } from "./ui.jsx";

/**
 * Overview of everything SkillPath knows: the skills and levels (with the
 * learner's own changes), the target role and what the resume mentioned.
 * The resume itself isn't stored, only these results. "Replace resume"
 * deletes them before the upload page.
 */

/** "University of Maryland, expected December 2026" for one education record. */
const educationNote = (d) => {
	const date =
		d.graduation_date &&
		(d.graduation_status === "expected"
			? `expected ${d.graduation_date}`
			: d.graduation_status === "completed"
				? `graduated ${d.graduation_date}`
				: d.graduation_date);
	return [d.institution, date].filter(Boolean).join(", ");
};

const DEGREE_ORDER = [
	"Doctorate",
	"Master's Degree",
	"Bachelor's Degree",
	"Associate Degree",
];

const ResumeDashboard = () => {
	const uid = useSelector((state) => state.authedUser);
	const navigate = useNavigate();
	const [profile, setProfile] = useState(null);
	const [error, setError] = useState("");
	const [reloadCount, setReloadCount] = useState(0); // "Try again" after an error
	const [confirmingDelete, setConfirmingDelete] = useState(false);
	const [deleting, setDeleting] = useState(false);

	// biome-ignore lint/correctness/useExhaustiveDependencies: reloadCount re-runs the load when the user clicks "Try again".
	useEffect(() => {
		if (!uid) return;
		let cancelled = false;
		setProfile(null);
		setError("");
		// The pathway is rebuilt if the skills changed, so the target role card
		// shows current readiness.
		loadPathway(uid)
			.then(({ profile: data, analysis }) => {
				if (!cancelled) setProfile({ ...data, latest: analysis });
			})
			.catch((err) => {
				if (!cancelled)
					setError(err?.message || "Your dashboard couldn't be loaded.");
			});
		return () => {
			cancelled = true;
		};
	}, [uid, reloadCount]);

	const replaceResume = async () => {
		setDeleting(true);
		setError("");
		try {
			await deleteCurrentResume(uid);
			navigate("/resume", { state: { replaced: true } });
		} catch (err) {
			setError(
				`Your resume couldn't be deleted${err?.code ? ` (${err.code})` : ""}. Try again.`,
			);
			setDeleting(false);
		}
	};

	if (error && !profile) {
		return (
			<div className="page">
				<h1>Dashboard</h1>
				<Notice kind="error">{error}</Notice>
				<button
					type="button"
					className="btn btn-outline"
					onClick={() => setReloadCount((n) => n + 1)}
				>
					Try again
				</button>
			</div>
		);
	}
	if (!profile) {
		return (
			<Loading
				title="Building your dashboard…"
				detail="Loading your skills and your target role."
			/>
		);
	}

	const { dashboard, active: skills } = profile;
	const analysis = dashboard?.analysis ?? {};
	const source = dashboard?.source; // { fileName, characterCount }
	const advanced = skills.filter((s) => s.level >= 4).length;
	const degree = DEGREE_ORDER.find((d) => analysis.education?.includes(d));
	const latest = profile.latest;
	const gaps = latest?.gaps ?? [];

	if (!profile.hasResume && skills.length === 0) {
		return (
			<div className="page page-narrow empty-state">
				<h1>Welcome to SkillPath</h1>
				<p className="lead">
					Start with your resume. We'll find your skills, you check the levels,
					and then you choose the role you want to reach.
				</p>
				<div className="actions">
					<Link className="btn btn-primary" to="/resume">
						Add your resume
					</Link>
					<Link to="/skills">Add skills by hand</Link>
				</div>
			</div>
		);
	}

	return (
		<div className="page">
			<header className="dash-head">
				<div>
					<h1>Dashboard</h1>
					<p className="muted">
						{source
							? `From ${resumeLabel(source.fileName)}, ${source.characterCount?.toLocaleString()} characters. The resume itself isn't stored.`
							: "No resume yet. Your skills were added by hand."}
					</p>
				</div>
				<div className="dash-actions">
					<button
						type="button"
						className="btn btn-outline btn-small"
						onClick={() =>
							profile.hasResume
								? setConfirmingDelete(true)
								: navigate("/resume")
						}
						disabled={deleting || confirmingDelete}
					>
						{profile.hasResume ? "Replace resume" : "Add your resume"}
					</button>
				</div>
			</header>

			{confirmingDelete && (
				<div className="notice notice-error confirm">
					<span>
						Replacing deletes the skills found in your current resume and the
						levels you set for them. You'll then add a new one.
					</span>
					<span className="confirm-actions">
						<button
							type="button"
							className="link-button"
							onClick={() => setConfirmingDelete(false)}
							disabled={deleting}
						>
							Cancel
						</button>
						<button
							type="button"
							className="btn btn-primary btn-small"
							onClick={replaceResume}
							disabled={deleting}
						>
							{deleting ? "Deleting…" : "Delete and continue"}
						</button>
					</span>
				</div>
			)}
			{error && <Notice kind="error">{error}</Notice>}

			<dl className="stats stats-wide">
				<div>
					<dt>skills</dt>
					<dd>{skills.length}</dd>
				</div>
				<div>
					<dt>advanced or expert</dt>
					<dd>{advanced}</dd>
				</div>
				<div>
					<dt>years of experience</dt>
					<dd>{analysis.yearsExperience ?? "–"}</dd>
				</div>
				<div>
					<dt>highest education</dt>
					<dd className="stat-text">{degree ?? "–"}</dd>
				</div>
			</dl>

			<div className="dash-grid">
				<section className="panel" aria-labelledby="dash-skills">
					<div className="panel-head">
						<h2 id="dash-skills">Your skills</h2>
						<Link to="/skills">Edit your skills</Link>
					</div>
					{skills.length === 0 ? (
						<p className="empty">No skills yet.</p>
					) : (
						<ul className="dash-skills">
							{skills.map((s) => (
								<li key={s.skillId}>
									<div className="dash-skill-head">
										<span>{s.name}</span>
										<span className="muted small">
											{LEVEL_LABELS[s.level]}
											{s.added
												? ", added by you"
												: s.userSet
													? ", set by you"
													: ""}
										</span>
									</div>
									<LevelBar current={s.level} />
									{s.evidence?.length > 0 && (
										<details className="skill-details">
											<summary>Where we saw this</summary>
											<div className="skill-details-body">
												{s.evidence.map((line) => (
													<blockquote key={line}>{line}</blockquote>
												))}
											</div>
										</details>
									)}
								</li>
							))}
						</ul>
					)}
				</section>

				<div className="dash-side">
					<section className="panel" aria-labelledby="dash-target">
						<div className="panel-head">
							<h2 id="dash-target">Target role</h2>
							<Link to="/goal">{latest ? "Change" : "Choose one"}</Link>
						</div>
						{latest ? (
							<>
								<p className="target-title">{latest.target?.title}</p>
								<p className="target-ready">
									<strong>{Math.round(latest.readiness ?? 0)}%</strong> ready
								</p>
								<div
									className="meter"
									role="progressbar"
									aria-label="Readiness for the role"
									aria-valuenow={Math.round(latest.readiness ?? 0)}
									aria-valuemin={0}
									aria-valuemax={100}
								>
									<span style={{ width: `${latest.readiness ?? 0}%` }} />
								</div>
								{gaps.length > 0 && (
									<ul className="gap-list">
										{gaps.slice(0, 4).map((g) => (
											<li key={g.skillId}>
												<span>{g.name}</span>
												<span className="muted small">
													{g.currentLabel} to {g.requiredLabel}
												</span>
											</li>
										))}
									</ul>
								)}
								<Link className="btn btn-primary btn-small" to="/training">
									Open your pathway
								</Link>
							</>
						) : (
							<p className="muted">
								You haven't chosen a role yet.{" "}
								<Link to="/goal">Choose your goal</Link> to see how your skills
								compare.
							</p>
						)}
					</section>

					{profile.hasResume && (
						<section className="panel" aria-labelledby="dash-mentions">
							<h2 id="dash-mentions">Mentioned in your resume</h2>
							<h3 className="mini-title">Education</h3>
							{analysis.educationDetails?.length ? (
								<ul className="education-list">
									{analysis.educationDetails.map((d) => (
										<li
											key={`${d.degree_level}-${d.degree}-${d.field}-${d.institution}`}
										>
											<span>
												{[d.degree, d.field && `in ${d.field}`]
													.filter(Boolean)
													.join(" ")}
											</span>
											{(d.institution || d.graduation_date) && (
												<span className="muted small">{educationNote(d)}</span>
											)}
										</li>
									))}
								</ul>
							) : (
								<p className="muted">
									{analysis.education?.length
										? analysis.education.join(", ")
										: "No degrees found."}
								</p>
							)}
							<h3 className="mini-title">Job titles</h3>
							<p className="muted">
								{analysis.possibleOccupations?.length
									? analysis.possibleOccupations.join(", ")
									: "None of our listed roles."}
							</p>
						</section>
					)}
				</div>
			</div>
		</div>
	);
};

export default ResumeDashboard;
