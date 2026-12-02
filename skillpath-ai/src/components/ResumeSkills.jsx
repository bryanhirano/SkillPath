import { useCallback, useEffect, useId, useMemo, useState } from "react";
import { useSelector } from "react-redux";
import { Link, useNavigate } from "react-router-dom";
import {
	addSkill,
	dismissPhrase,
	exactSkill,
	LEVEL_LABELS,
	loadSkillProfile,
	resumeLabel,
	saveSkillLevel,
	searchSkills,
} from "../backend/skills.js";
import Loading from "./Loading.jsx";
import { LevelDots, Notice, Stepper } from "./ui.jsx";

/**
 * Step 2: see the skills found in the resume, set a level for each, remove
 * the wrong ones, add missing ones and match phrases the reader didn't know.
 * Every change is saved right away (see backend/skills.js).
 *
 * The skills come from the results saved when the resume was read (the
 * resume itself isn't stored). The "doesn't look like a resume" check runs
 * on the upload page; here an "unsure" result, or a document the learner
 * chose to continue with, is shown as a note above the list.
 */

const categoryName = (categories, id) => categories[id] ?? "Other";

/** Skills laid out by level, so the whole profile is visible at a glance. */
const SkillSnapshot = ({ skills, onJump }) => (
	<section className="snapshot" aria-labelledby="snapshot-title">
		<h2 id="snapshot-title" className="snapshot-title">
			Where your skills sit
		</h2>
		<div className="snapshot-grid">
			{[1, 2, 3, 4, 5].map((level) => {
				const here = skills.filter((s) => s.level === level);
				return (
					<div
						key={level}
						className={`snapshot-col ${here.length ? "has-skills" : ""}`}
					>
						<div className="snapshot-head">
							<span className="snapshot-level">{LEVEL_LABELS[level]}</span>
							<span className="snapshot-count">{here.length}</span>
						</div>
						<ul className="snapshot-list">
							{here.map((s) => (
								<li key={s.skillId}>
									<button
										type="button"
										className="snapshot-chip"
										onClick={() => onJump(s.skillId)}
									>
										{s.name}
									</button>
								</li>
							))}
						</ul>
					</div>
				);
			})}
		</div>
	</section>
);

const SkillRow = ({ uid, skill, categories, onChange, onRemove }) => {
	const [saving, setSaving] = useState(false);
	const [error, setError] = useState("");
	const evidence = skill.evidence ?? [];
	const reasons = skill.levelReasons ?? [];

	const change = async (level) => {
		if (level === skill.level) return;
		setSaving(true);
		setError("");
		const previous = skill;
		onChange({ ...skill, level });
		try {
			onChange(await saveSkillLevel(uid, skill, level));
		} catch (err) {
			onChange(previous);
			setError(`Couldn't save${err?.code ? ` (${err.code})` : ""}. Try again.`);
		} finally {
			setSaving(false);
		}
	};

	const remove = async () => {
		setSaving(true);
		setError("");
		try {
			onRemove(await saveSkillLevel(uid, skill, 0));
		} catch (err) {
			setError(
				`Couldn't remove${err?.code ? ` (${err.code})` : ""}. Try again.`,
			);
			setSaving(false);
		}
	};

	const source = skill.added
		? "added by you"
		: skill.userSet
			? `from your resume, estimated ${LEVEL_LABELS[skill.estimatedLevel]}`
			: "from your resume";

	return (
		<li className="skill-row" id={`skill-${skill.skillId}`}>
			<div className="skill-main">
				<h3 className="skill-name">{skill.name}</h3>
				<p className="skill-meta">
					{categoryName(categories, skill.category)}, {source}
				</p>
			</div>
			<div className="skill-level">
				<LevelDots
					level={skill.level}
					onChange={change}
					disabled={saving}
					name={skill.name}
				/>
				<span className="skill-level-label">{LEVEL_LABELS[skill.level]}</span>
			</div>
			<button
				type="button"
				className="link-button skill-remove"
				onClick={remove}
				disabled={saving}
			>
				Remove
			</button>
			{!skill.added && (evidence.length > 0 || reasons.length > 0) && (
				<details className="skill-details">
					<summary>Where we saw this</summary>
					<div className="skill-details-body">
						{evidence.map((line) => (
							<blockquote key={line}>{line}</blockquote>
						))}
						{reasons.length > 0 && (
							<>
								<p className="small muted">
									How we estimated {LEVEL_LABELS[skill.estimatedLevel]}:
								</p>
								<ol className="small">
									{reasons.map((r) => (
										<li key={r}>{r}</li>
									))}
								</ol>
							</>
						)}
						{skill.userSet && (
							<button
								type="button"
								className="link-button small"
								onClick={() => change(skill.estimatedLevel)}
								disabled={saving}
							>
								Go back to the estimate ({LEVEL_LABELS[skill.estimatedLevel]})
							</button>
						)}
					</div>
				</details>
			)}
			{error && <p className="skill-error">{error}</p>}
		</li>
	);
};

/** Search the catalog by name or alias and add a skill. */
const AddSkill = ({ catalogSkills, exclude, onAdd, onJump }) => {
	const listId = useId();
	const [query, setQuery] = useState("");
	const [open, setOpen] = useState(false);
	const [active, setActive] = useState(0);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState("");
	const matches = useMemo(
		() => searchSkills(catalogSkills, query, exclude),
		[catalogSkills, query, exclude],
	);

	const choose = async (skill) => {
		if (!skill) {
			const known = exactSkill(catalogSkills, query);
			if (known && exclude.has(known.id)) {
				setError(`${known.name} is already in your skills.`);
				onJump(known.id);
			} else if (catalogSkills.length === 0) {
				setError("The skill list didn't load. Refresh the page and try again.");
			} else {
				setError(
					query.trim()
						? `No skill called “${query.trim()}” in our list. Try another name, or pick one from the suggestions.`
						: "Type a skill name first.",
				);
			}
			return;
		}
		setBusy(true);
		setError("");
		try {
			await onAdd(skill);
			setQuery("");
			setOpen(false);
		} catch (err) {
			setError(
				`Couldn't add ${skill.name}${err?.code ? ` (${err.code})` : ""}. Try again.`,
			);
		} finally {
			setBusy(false);
		}
	};

	const onKeyDown = (e) => {
		if (e.key === "ArrowDown") {
			e.preventDefault();
			setOpen(true);
			setActive((i) => Math.min(i + 1, matches.length - 1));
		} else if (e.key === "ArrowUp") {
			e.preventDefault();
			setActive((i) => Math.max(i - 1, 0));
		} else if (e.key === "Enter") {
			e.preventDefault();
			choose(matches[active]);
		} else if (e.key === "Escape") {
			setOpen(false);
		}
	};

	return (
		<section className="add-skill" aria-labelledby="add-skill-title">
			<h2 id="add-skill-title" className="section-title">
				Add a skill
			</h2>
			<div className="add-skill-row">
				<div className="combo">
					<label htmlFor="add-skill-input" className="visually-hidden">
						Skill name
					</label>
					<input
						id="add-skill-input"
						className="input"
						role="combobox"
						aria-expanded={open && matches.length > 0}
						aria-controls={listId}
						aria-activedescendant={
							open && matches[active] ? `${listId}-${active}` : undefined
						}
						aria-autocomplete="list"
						autoComplete="off"
						placeholder="Start typing, for example Docker or Splunk"
						value={query}
						onChange={(e) => {
							setQuery(e.target.value);
							setActive(0);
							setOpen(true);
							setError("");
						}}
						onFocus={() => setOpen(true)}
						onBlur={() => setTimeout(() => setOpen(false), 120)}
						onKeyDown={onKeyDown}
						disabled={busy}
					/>
					{open && matches.length > 0 && (
						<div className="combo-list" id={listId} role="listbox">
							{matches.map((skill, i) => (
								<div
									key={skill.id}
									id={`${listId}-${i}`}
									role="option"
									tabIndex={-1}
									aria-selected={i === active}
									className={`combo-option ${i === active ? "is-active" : ""}`}
									onMouseDown={(e) => {
										e.preventDefault(); // keep focus in the input
										choose(skill);
									}}
								>
									{skill.name}
								</div>
							))}
						</div>
					)}
				</div>
				<button
					type="button"
					className="btn btn-outline"
					onClick={() => choose(matches[active])}
					disabled={busy}
				>
					Add
				</button>
			</div>
			<p className="hint">
				New skills start at Beginner. Set your level after adding.
			</p>
			{error && <p className="skill-error">{error}</p>}
		</section>
	);
};

/** Resume phrases the reader couldn't tie to a skill: match them or leave them out. */
const UnmatchedPhrases = ({
	phrases,
	catalogSkills,
	categories,
	onMatch,
	onLeaveOut,
}) => {
	const grouped = useMemo(() => {
		const groups = {};
		for (const skill of catalogSkills) {
			if (!groups[skill.category]) groups[skill.category] = [];
			groups[skill.category].push(skill);
		}
		return Object.entries(groups).sort((a, b) =>
			categoryName(categories, a[0]).localeCompare(
				categoryName(categories, b[0]),
			),
		);
	}, [catalogSkills, categories]);

	return (
		<section className="unmatched" aria-labelledby="unmatched-title">
			<h2 id="unmatched-title" className="section-title">
				Phrases we couldn't match to a skill
			</h2>
			<p className="muted small">
				Match any that matter to a skill in the list, or leave them out.
			</p>
			<ul>
				{phrases.map((phrase) => (
					<li key={phrase.text} className="unmatched-row">
						<q>{phrase.text}</q>
						<label className="visually-hidden" htmlFor={`match-${phrase.text}`}>
							Match “{phrase.text}” to a skill
						</label>
						<select
							id={`match-${phrase.text}`}
							className="select"
							value=""
							onChange={(e) => {
								const skill = catalogSkills.find(
									(s) => s.id === e.target.value,
								);
								if (skill) onMatch(phrase, skill);
							}}
						>
							<option value="">Match to a skill</option>
							{grouped.map(([category, skills]) => (
								<optgroup
									key={category}
									label={categoryName(categories, category)}
								>
									{skills.map((s) => (
										<option key={s.id} value={s.id}>
											{s.name}
										</option>
									))}
								</optgroup>
							))}
						</select>
						<button
							type="button"
							className="link-button"
							onClick={() => onLeaveOut(phrase)}
						>
							Leave out
						</button>
					</li>
				))}
			</ul>
		</section>
	);
};

const ResumeSkills = () => {
	const uid = useSelector((state) => state.authedUser);
	const navigate = useNavigate();
	const [profile, setProfile] = useState(null);
	const [skills, setSkills] = useState([]);
	const [removed, setRemoved] = useState([]);
	const [phrases, setPhrases] = useState([]);
	const [error, setError] = useState("");
	const [notice, setNotice] = useState("");

	useEffect(() => {
		if (!uid) return;
		let cancelled = false;
		setError("");
		loadSkillProfile(uid)
			.then((data) => {
				if (cancelled) return;
				setProfile(data);
				setSkills(data.active);
				setRemoved(data.removed);
				setPhrases(data.unmapped);
			})
			.catch((err) => {
				if (!cancelled)
					setError(err?.message || "Your skills couldn't be loaded.");
			});
		return () => {
			cancelled = true;
		};
	}, [uid]);

	const replaceSkill = useCallback((next) => {
		setSkills((all) => all.map((s) => (s.skillId === next.skillId ? next : s)));
	}, []);

	const removeSkill = useCallback((gone) => {
		setSkills((all) => all.filter((s) => s.skillId !== gone.skillId));
		if (!gone.added) setRemoved((all) => [...all, gone]);
	}, []);

	const restore = async (skill) => {
		const level = skill.estimatedLevel ?? 2;
		try {
			const back = await saveSkillLevel(uid, skill, level);
			setRemoved((all) => all.filter((s) => s.skillId !== skill.skillId));
			setSkills((all) => [...all, back]);
		} catch {
			setNotice(`Couldn't restore ${skill.name}. Try again.`);
		}
	};

	const add = async (catalogSkill) => {
		const wasRemoved = removed.find((s) => s.skillId === catalogSkill.id);
		if (wasRemoved) {
			await restore(wasRemoved);
		} else {
			const skill = await addSkill(uid, catalogSkill);
			setSkills((all) => [...all, skill]);
		}
		setNotice(`Added ${catalogSkill.name}. Set your level below.`);
		setTimeout(() => jumpTo(catalogSkill.id), 50);
	};

	const matchPhrase = async (phrase, catalogSkill) => {
		try {
			if (!skills.some((s) => s.skillId === catalogSkill.id))
				await add(catalogSkill);
			await dismissPhrase(uid, phrase.text);
			setPhrases((all) => all.filter((p) => p.text !== phrase.text));
		} catch {
			setNotice(`Couldn't match “${phrase.text}”. Try again.`);
		}
	};

	const leaveOut = async (phrase) => {
		setPhrases((all) => all.filter((p) => p.text !== phrase.text));
		try {
			await dismissPhrase(uid, phrase.text);
		} catch {
			setPhrases((all) => [...all, phrase]);
			setNotice(`Couldn't leave out “${phrase.text}”. Try again.`);
		}
	};

	const jumpTo = (skillId) => {
		const row = document.getElementById(`skill-${skillId}`);
		row?.scrollIntoView({ behavior: "smooth", block: "center" });
		row?.classList.add("is-flash");
		setTimeout(() => row?.classList.remove("is-flash"), 1200);
	};

	const exclude = useMemo(
		() => new Set(skills.map((s) => s.skillId)),
		[skills],
	);

	if (error) {
		return (
			<div className="page page-narrow">
				<Stepper current={1} />
				<h1>Check your skills</h1>
				<Notice kind="error">{error}</Notice>
				<Link to="/resume">Go back to your resume</Link>
			</div>
		);
	}

	if (!profile) {
		return (
			<Loading
				title="Loading your skills…"
				detail="Getting the skills found in your resume."
			/>
		);
	}

	const { catalog } = profile;
	const check = profile.dashboard?.resumeCheck;

	return (
		<div className="page page-narrow">
			<Stepper current={1} />
			<h1>Check your skills</h1>
			<p className="lead">
				{profile.hasResume ? (
					<>
						We found {skills.length} skill{skills.length === 1 ? "" : "s"} in{" "}
						{resumeLabel(profile.fileName)}. The levels are estimates from how
						you describe your work, so adjust them to match you. Changes save as
						you go, and your pathway updates to match.
					</>
				) : (
					<>
						Add the skills you have and set your level in each, or{" "}
						<Link to="/resume">add your resume</Link> to find them for you.
					</>
				)}
			</p>

			{check?.accepted && (
				<Notice>
					You chose to continue with a document that didn't look like a resume,
					so check these skills carefully.{" "}
					<Link to="/resume">Upload a different file</Link>
				</Notice>
			)}
			{check?.verdict === "unsure" && (
				<Notice>
					This may not be a full resume. {check.reasons.join(" ")} Add anything
					that's missing below, or{" "}
					<Link to="/resume">upload a different file</Link>.
				</Notice>
			)}

			{skills.length > 0 && <SkillSnapshot skills={skills} onJump={jumpTo} />}

			{notice && <Notice>{notice}</Notice>}

			{/* Rows keep their place while levels change; new skills go at the bottom. */}
			{skills.length > 0 ? (
				<ul className="skill-list">
					{skills.map((skill) => (
						<SkillRow
							key={skill.skillId}
							uid={uid}
							skill={skill}
							categories={catalog.categories}
							onChange={replaceSkill}
							onRemove={removeSkill}
						/>
					))}
				</ul>
			) : (
				<p className="empty">No skills yet. Add your first one below.</p>
			)}

			{removed.length > 0 && (
				<p className="removed small">
					Removed:{" "}
					{removed.map((s, i) => (
						<span key={s.skillId}>
							{i > 0 && ", "}
							{s.name} (
							<button
								type="button"
								className="link-button"
								onClick={() => restore(s)}
							>
								restore
							</button>
							)
						</span>
					))}
				</p>
			)}

			<AddSkill
				catalogSkills={catalog.skills}
				exclude={exclude}
				onAdd={add}
				onJump={jumpTo}
			/>

			{phrases.length > 0 && (
				<UnmatchedPhrases
					phrases={phrases}
					catalogSkills={catalog.skills}
					categories={catalog.categories}
					onMatch={matchPhrase}
					onLeaveOut={leaveOut}
				/>
			)}

			<div className="actions">
				<button
					type="button"
					className="btn btn-primary"
					onClick={() => navigate("/goal")}
				>
					Continue to your goal
				</button>
				<Link to="/resume">Use a different resume</Link>
			</div>
		</div>
	);
};

export default ResumeSkills;
